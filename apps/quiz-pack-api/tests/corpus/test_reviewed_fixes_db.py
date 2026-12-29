# ruff: noqa: F811
"""Reviewed fixes against a real Postgres (#238 — question QA gates, #259 — short options).

WHY: this rewrites questions that are live in the App Store. A player must only
ever get the new text under an approval of exactly that text; whatever does not
pass (gate, stale review, another tool's hold) must leave the question as it was,
so a bad fix never takes a good question out of the game.

Needs TEST_DATABASE_URL (CI has Postgres); skipped otherwise.
"""

from __future__ import annotations

import json
import uuid

import pytest
import pytest_asyncio
from app.corpus import reviewed_fixes as rf
from app.corpus.qa_gates import GATE_VERSION, QaGates
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.corpus.test_hold_overlong_261 import (
    SHORT,
    _alembic_head,  # noqa: F401  (autouse module fixture: self-migrating gate)
    _question,
    engine,  # noqa: F401  (fixture)
)
from tests.corpus.test_qa_gates_238 import (
    WIKI,
    FixedLanguage,
    MemBudget,
    ReplyVerifier,
    _ok_fetch,
    _reply,
)

OLD_E, NEW_E = "Because.", "She wrote it in one evening."


@pytest_asyncio.fixture
async def seeded(engine: AsyncEngine):
    ids: list[uuid.UUID] = []
    yield ids
    async with engine.begin() as c:
        await c.execute(text("DELETE FROM questions WHERE id = ANY(:i)"), {"i": ids})


async def _seed(engine, seeded, **kw) -> uuid.UUID:
    async with engine.begin() as c:
        qid = await _question(c, SHORT, **kw)
        await c.execute(text("UPDATE questions SET source_url = :u WHERE id = :id"),
                        {"u": WIKI, "id": qid})
    seeded.append(qid)
    return qid


async def _row(engine, qid) -> dict:
    async with engine.connect() as c:
        return dict((await c.execute(text(
            "SELECT question, explanation, possible_answers, correct_answer, review_status, "
            "reviewed_by, approval_revoked, approval_fingerprint, provenance, "
            "embedding IS NOT NULL AS has_vector, "
            "question_approval_fingerprint(coalesce(reviewed_by, ''), question, possible_answers, "
            "correct_answer, headline_answer, explanation) AS fp_now FROM questions WHERE id = :id"),
            {"id": qid})).mappings().one())


def _fix(qid, field="explanation", old=OLD_E, new=NEW_E) -> dict:
    return {"id": str(qid), "field": field, "old": old, "new": new}


async def _run(engine, fixes, *, verifier=None, language=None, execute=True, embed=None):
    gates = QaGates(MemBudget(), fetch=_ok_fetch, verifier=verifier or ReplyVerifier(_reply()),
                    language_gate=language or FixedLanguage())
    return await rf.apply_reviewed_fixes(
        engine, fixes, actor="tester", reason="language_fix", execute=execute, gates=gates,
        embed=embed)


@pytest.mark.parametrize("status", ["pending_review", "approved"])
async def test_passing_fix_plays_under_an_approval_of_the_new_text(engine, seeded, status) -> None:
    qid = await _seed(engine, seeded, status=status)

    [item] = await _run(engine, [_fix(qid)], embed=lambda t: [[0.1] * 1536 for _ in t])

    row = await _row(engine, qid)
    assert item["state"] == rf.APPLIED
    assert row["explanation"] == NEW_E
    assert (row["review_status"], row["reviewed_by"]) == ("approved", GATE_VERSION)
    assert row["approval_fingerprint"] == row["fp_now"]
    assert row["approval_revoked"] is None  # a live row is not left marked as revoked
    assert row["has_vector"]
    audit = row["provenance"]["extra"][rf.AUDIT_KEY]
    assert (audit["old"], audit["new"]) == ({"explanation": OLD_E}, {"explanation": NEW_E})


async def test_accepting_one_more_answer_keeps_a_live_question_playing(engine, seeded) -> None:
    """The accepted answers are not visible text, so the row is never demoted; the fix must still be written."""
    qid = await _seed(engine, seeded, status="approved")
    async with engine.connect() as c:
        old = (await c.execute(text("SELECT alternative_answers FROM questions WHERE id = :id"), {"id": qid})).scalar_one()
    new = [*(old or []), "One more"]

    [item] = await _run(engine, [_fix(qid, "alternative_answers", old, new)])

    async with engine.connect() as c:
        stored = (await c.execute(text("SELECT alternative_answers FROM questions WHERE id = :id"), {"id": qid})).scalar_one()
    assert (item["state"], stored) == (rf.APPLIED, new)
    assert (await _row(engine, qid))["review_status"] == "approved"


async def test_options_and_their_answer_change_together(engine, seeded) -> None:
    qid = await _seed(engine, seeded)
    old, new = {"a": "Kate Bush", "b": "x" * 50}, {"a": "Kate Bush", "b": "Björk"}
    async with engine.begin() as c:
        await c.execute(text(
            "UPDATE questions SET type = 'text_multichoice', possible_answers = CAST(:o AS jsonb), "
            "review_status = 'approved' WHERE id = :id"), {"o": json.dumps(old), "id": qid})
        await c.execute(text("UPDATE questions SET review_status = 'approved', "
                             "approval_revoked = NULL WHERE id = :id"), {"id": qid})

    [item] = await _run(engine, [_fix(qid, "possible_answers", old, new)])

    row = await _row(engine, qid)
    assert item["state"] == rf.APPLIED
    assert (row["possible_answers"], row["correct_answer"]) == (new, "Kate Bush")
    assert row["approval_fingerprint"] == row["fp_now"]


async def test_fix_that_fails_a_gate_leaves_a_live_question_playing(engine, seeded) -> None:
    qid = await _seed(engine, seeded, language="sk")
    before = await _row(engine, qid)

    [item] = await _run(engine, [_fix(qid)], language=FixedLanguage("fail", ["grammar"]))

    assert item["state"] == rf.GATE_HOLD
    assert await _row(engine, qid) == before


async def test_dry_run_calls_no_gate_and_writes_nothing(engine, seeded) -> None:
    qid = await _seed(engine, seeded)
    before, verifier = await _row(engine, qid), ReplyVerifier(_reply())

    [item] = await _run(engine, [_fix(qid)], verifier=verifier, execute=False)

    assert (item["state"], verifier.calls) == (rf.READY, 0)
    assert await _row(engine, qid) == before


async def test_text_edited_since_the_review_is_not_overwritten(engine, seeded) -> None:
    qid = await _seed(engine, seeded)

    [item] = await _run(engine, [_fix(qid, old="What the reviewer saw.")])

    assert item["state"] == rf.CHANGED
    assert (await _row(engine, qid))["explanation"] == OLD_E


async def test_row_under_a_named_hold_belongs_to_another_tool(engine, seeded) -> None:
    qid = await _seed(engine, seeded, status="pending_review", revoked={"kind": "overlong_hold"})
    before = await _row(engine, qid)

    [item] = await _run(engine, [_fix(qid)])

    assert item["state"] == rf.NOT_ELIGIBLE
    assert await _row(engine, qid) == before


async def test_failed_embedding_call_writes_nothing(engine, seeded) -> None:
    qid = await _seed(engine, seeded)
    before = await _row(engine, qid)

    def broken(texts):
        raise RuntimeError("no key")

    [item] = await _run(engine, [_fix(qid)], embed=broken)

    assert item["state"] == rf.EMBED_FAILED
    assert await _row(engine, qid) == before


@pytest.mark.parametrize("fixes", [
    [{"id": "x", "field": "review_status", "old": "a", "new": "b"}],
    [{"id": "x", "field": "question", "old": "a", "new": "b"}] * 2,
])
def test_unsafe_fix_lists_are_refused(fixes) -> None:
    with pytest.raises(ValueError):
        rf.group_fixes(fixes)
