# ruff: noqa: F811
"""Repair of pulled questions against a real Postgres (#238 — question QA gates).

WHY: the 2026-12 fact-check took 746 approved questions out of play, most of
them for one disputed claim in the explanation. Founder 2026-12-20/22: repair
them instead of losing them. This tool rewrites live question text and puts
questions back into the App Store, so the tests run the REAL gates (only the
model verdicts and the page fetch are canned), the REAL write path and trigger
and assert what a player would get: a question returns only with the repaired
explanation under an approval bound to exactly that text; a repair that does
not pass, a row with a fault in the question, a row on another hold and a row
edited meanwhile are all left exactly as they were.

Needs TEST_DATABASE_URL (CI has Postgres); skipped otherwise.
"""

from __future__ import annotations

import json
import uuid

import pytest_asyncio
from app.corpus import repair_pulled as rp
from app.corpus.qa_gates import GATE_VERSION, QaGates
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.corpus.test_hold_overlong_261 import (
    SHORT,
    _alembic_head,  # noqa: F401  (autouse module fixture: self-migrating gate)
    _question,
    _translation,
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

ORIGINAL = (
    "Kate Bush wrote it in one evening. It has topped every chart on earth since 1985."
)
REPAIRED = "Kate Bush wrote it in one evening."
CLAIM = "explanation claim unsupported: The song topped every chart on earth since 1985"
PREMISE = "false premise in the question contradicted: The song is from 1985"


class FakeRepairer:
    model = "fake-opus"

    def __init__(self, rewrite: str | None = REPAIRED) -> None:
        self._rewrite, self.asked = rewrite, []

    async def rewrite(self, row, findings):
        self.asked.append((row["explanation"], list(findings)))
        return self._rewrite


def _gates(verifier) -> QaGates:
    return QaGates(
        MemBudget(), fetch=_ok_fetch, verifier=verifier, language_gate=FixedLanguage()
    )


def _fail_reply() -> str:
    claim = {
        "field": "explanation",
        "claim": "x",
        "kind": "checkable",
        "status": "unsupported",
    }
    return json.dumps({"claims": [claim], "answer_correct": True, "confidence": 0.95})


@pytest_asyncio.fixture
async def seeded(engine: AsyncEngine):
    ids: list[uuid.UUID] = []
    yield ids
    async with engine.begin() as c:
        await c.execute(
            text("DELETE FROM question_translations WHERE question_id = ANY(:i)"),
            {"i": ids},
        )
        await c.execute(text("DELETE FROM questions WHERE id = ANY(:i)"), {"i": ids})


async def _seed_pulled(
    engine, seeded, *, findings=(CLAIM,), language="en", langs=(), revoked=None
) -> uuid.UUID:
    """A question as the December fact-check left it: pending, with its verdict."""
    record = {"verdict": "fail", "findings": list(findings), "model": "session:opus"}
    async with engine.begin() as c:
        qid = await _question(
            c,
            SHORT,
            status="pending_review",
            language=language,
            langs=langs,
            revoked=revoked,
        )
        seeded.append(qid)
        await c.execute(
            text(
                "UPDATE questions SET source_url = :u, explanation = :e, "
                "provenance = CAST(:p AS jsonb) WHERE id = :id"
            ),
            {
                "u": WIKI,
                "e": ORIGINAL,
                "id": qid,
                "p": json.dumps({"extra": {rp.SUBSCRIPTION_KEY: record}}),
            },
        )
    return qid


async def _row(engine, qid) -> dict:
    async with engine.connect() as c:
        return dict(
            (
                await c.execute(
                    text(
                        "SELECT explanation, review_status, reviewed_by, reviewed_at, approval_fingerprint, "
                        "provenance, question_approval_fingerprint(coalesce(reviewed_by, ''), question, "
                        "possible_answers, correct_answer, headline_answer, explanation) AS fp_now "
                        "FROM questions WHERE id = :id"
                    ),
                    {"id": qid},
                )
            )
            .mappings()
            .one()
        )


async def _run(
    engine, qid, verifier, repairer=None, execute=True
) -> tuple[dict, FakeRepairer]:
    repairer = repairer or FakeRepairer()
    items = await rp.repair_pulled(
        engine,
        execute=execute,
        actor="tester",
        ids=[str(qid)],
        gates=_gates(verifier),
        repairer=repairer,
    )
    return (items[0] if items else {}), repairer


async def test_repaired_question_returns_under_an_approval_of_the_new_text(
    engine, seeded
) -> None:
    qid = await _seed_pulled(engine, seeded)
    verifier = ReplyVerifier(_reply())

    item, repairer = await _run(engine, qid, verifier)

    row = await _row(engine, qid)
    assert item["state"] == rp.APPLIED
    assert repairer.asked == [(ORIGINAL, [CLAIM])]
    assert row["explanation"] == REPAIRED  # what the player now hears
    assert row["review_status"] == "approved" and row["reviewed_by"] == GATE_VERSION
    assert row["reviewed_at"] is not None
    # The approval is the gate's verdict on exactly the repaired text.
    assert row["approval_fingerprint"] == row["fp_now"]
    assert verifier.calls == 1
    extra = row["provenance"]["extra"]
    assert extra["gates_v2"]["verdict"] == "pass"
    audit = extra[rp.AUDIT_KEY]
    assert (audit["original"], audit["findings"], audit["actor"]) == (
        ORIGINAL,
        [CLAIM],
        "tester",
    )
    # The verdict that pulled it stays readable.
    assert extra[rp.SUBSCRIPTION_KEY]["verdict"] == "fail"


async def test_repair_that_fails_the_fact_check_leaves_the_row_pulled_and_unchanged(
    engine, seeded
) -> None:
    qid = await _seed_pulled(engine, seeded)
    before = await _row(engine, qid)

    item, _ = await _run(engine, qid, ReplyVerifier(_fail_reply()))

    assert item["state"] == rp.GATE_HOLD and item["reason"] == "gates_v2=factcheck_fail"
    assert await _row(engine, qid) == before


async def test_no_usable_rewrite_spends_no_check_and_changes_nothing(
    engine, seeded
) -> None:
    qid = await _seed_pulled(engine, seeded)
    before = await _row(engine, qid)
    verifier = ReplyVerifier()

    item, _ = await _run(engine, qid, verifier, FakeRepairer(rewrite=None))

    assert item["state"] == rp.NO_REWRITE and verifier.calls == 0
    assert await _row(engine, qid) == before


async def test_fault_in_the_question_or_another_hold_is_never_selected(
    engine, seeded
) -> None:
    # Founder: an error in the question or the answer keeps the question out.
    # A row on another hold (too long, not fun) is out for a reason this
    # repair does not address and must not come back through it.
    wrong_question = await _seed_pulled(engine, seeded, findings=(PREMISE, CLAIM))
    other_hold = await _seed_pulled(
        engine, seeded, revoked={"kind": "fun_hold", "reason": "dull"}
    )
    ukrainian = await _seed_pulled(engine, seeded, language="uk")
    for qid in (wrong_question, other_hold, ukrainian):
        before = await _row(engine, qid)
        verifier = ReplyVerifier(_reply())
        item, repairer = await _run(engine, qid, verifier)
        assert item == {} and repairer.asked == [] and verifier.calls == 0
        assert await _row(engine, qid) == before


async def test_text_edited_after_the_read_is_not_overwritten(engine, seeded) -> None:
    qid = await _seed_pulled(engine, seeded)

    class EditingRepairer(FakeRepairer):
        async def rewrite(self, row, findings):
            async with engine.begin() as c:  # someone edits the row mid-run
                await c.execute(
                    text(
                        "UPDATE questions SET explanation = 'Edited by hand.' "
                        "WHERE id = :id"
                    ),
                    {"id": qid},
                )
            return await super().rewrite(row, findings)

    item, _ = await _run(engine, qid, ReplyVerifier(_reply()), EditingRepairer())

    row = await _row(engine, qid)
    assert item["state"] == rp.CHANGED
    assert (
        row["explanation"] == "Edited by hand."
        and row["review_status"] == "pending_review"
    )


async def test_dry_run_lists_the_row_and_touches_nothing(engine, seeded) -> None:
    qid = await _seed_pulled(engine, seeded)
    before = await _row(engine, qid)
    verifier = ReplyVerifier()

    item, repairer = await _run(engine, qid, verifier, execute=False)

    assert item["id"] == str(qid) and "state" not in item
    assert repairer.asked == [] and verifier.calls == 0
    assert await _row(engine, qid) == before


async def test_translations_of_a_repaired_english_parent_go_stale(
    engine, seeded
) -> None:
    # The sk translation carries the old explanation with the disputed claim:
    # it must not play next to the repaired English text.
    qid = await _seed_pulled(engine, seeded, langs=("sk",))
    async with engine.begin() as c:
        tid = await _translation(c, qid, "sk", SHORT)

    item, _ = await _run(engine, qid, ReplyVerifier(_reply()))

    assert item["state"] == rp.APPLIED
    async with engine.connect() as c:
        status = await c.scalar(
            text("SELECT status FROM question_translations WHERE id = :i"), {"i": tid}
        )
    assert status == "stale"
