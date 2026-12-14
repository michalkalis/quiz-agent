# ruff: noqa: F811
"""Shortening apply against a real Postgres (#261 — plain, direct questions).

WHY: `shorten_questions.py apply --execute` rewrites about 3,600 live question
texts. Until now only fakes covered the write. These tests run the REAL hold
function, the REAL gates (only the model verdicts, the page fetch and the
embedding call are canned) and the REAL write path and trigger, and assert what
a player and a later reader of the database would see: the new text plays only
through an approval bound to exactly that text; a failed check leaves the old
text held and restorable; a text edited meanwhile is never overwritten; a re-run
changes nothing; translations of a shortened English text are handled exactly
as documented; the search vectors follow the text.

Rows are committed (the tool opens its own transactions) and deleted at the end.
Needs TEST_DATABASE_URL (CI has Postgres); skipped otherwise.
"""

from __future__ import annotations

import json
import uuid
from argparse import Namespace
from types import SimpleNamespace

import pytest
import pytest_asyncio
from app.corpus import overlong_hold as oh
from app.corpus import shorten as sh
from app.corpus import shorten_apply as sa
from app.corpus.qa_gates import GATE_VERSION, QaGates
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.corpus.test_hold_overlong_261 import (
    LONG,
    SHORT,
    _alembic_head,  # noqa: F401  (autouse module fixture: self-migrating gate)
    _hold,
    _question,
    _tr_servable,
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

NEW = "Which British singer recorded Running Up That Hill?"
OLD_VEC, NEW_VEC, NEW_QA_VEC = [0.5] * 1536, [0.1] * 1536, [0.2] * 1536


def _gates(verifier, budget=None, **kw) -> QaGates:
    return QaGates(budget or MemBudget(), fetch=_ok_fetch, verifier=verifier,
                   language_gate=FixedLanguage(), **kw)


class FakeEmbedder:
    """Stands in for the paid embeddings call: records the texts, costs nothing."""

    def __init__(self, fail: bool = False) -> None:
        self.calls: list[list[str]] = []
        self.fail = fail

    def __call__(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(texts)
        if self.fail:
            raise RuntimeError("embeddings API down")
        n = len(texts) // 2
        return [NEW_VEC] * n + [NEW_QA_VEC] * n


@pytest_asyncio.fixture
async def seeded(engine: AsyncEngine):
    """Committed rows of one test; removed afterwards."""
    ids: list[uuid.UUID] = []
    yield ids
    async with engine.begin() as c:
        await c.execute(text("DELETE FROM question_translations WHERE question_id = ANY(:i)"),
                        {"i": ids})
        await c.execute(text("DELETE FROM questions WHERE id = ANY(:i)"), {"i": ids})


async def _seed_held(engine, seeded, *, langs=(), stem=LONG, language="en") -> uuid.UUID:
    """An approved long question, taken out of the App Store by the real hold."""
    async with engine.begin() as c:
        qid = await _question(c, stem, langs=langs, language=language)
        seeded.append(qid)
        await c.execute(text(
            "UPDATE questions SET source_url = :u, embedding = CAST(:v AS vector), "
            "embedding_qa = CAST(:v AS vector), embedding_model = 'old-model' WHERE id = :id"),
            {"u": WIKI, "v": str(OLD_VEC), "id": qid})
        await _hold(c, {qid})
    return qid


async def _plan_item(engine, qid, new=NEW, kind="question", lang="en") -> dict:
    """The work-list item the real `plan` produces, marked as verified."""
    async with engine.connect() as c:
        items = await sh.plan_texts(c)
    item = next(i for i in items if i["id"] == str(qid) or i["key"].endswith(str(qid)))
    assert item["kind"] == kind and item["lang"] == lang
    item.update(state=sh.VERIFIED, rewrite={"question": new, "explanation": "Because.",
                                            "form": "direct", "correct_answer": "Kate Bush"})
    return item


async def _row(engine, qid) -> dict:
    async with engine.connect() as c:
        return dict((await c.execute(text(
            "SELECT question, review_status, reviewed_by, approval_revoked, approved_languages, "
            "approval_fingerprint, provenance, embedding_model, embedding_qa_model, "
            "(embedding::real[])[1] AS e0, (embedding_qa::real[])[1] AS q0, "
            "question_approval_fingerprint(coalesce(reviewed_by, ''), question, "
            "possible_answers, correct_answer, headline_answer, explanation) AS fp_now "
            "FROM questions WHERE id = :id"), {"id": qid})).mappings().one())


# ---- (a) a passing rewrite ------------------------------------------------------------


async def test_passing_rewrite_replaces_the_text_under_a_new_bound_approval(engine, seeded) -> None:
    """The point of the whole tool: after apply the App Store plays the SHORT text,
    the approval is the gate's verdict on exactly that text (a stale approval of
    the old text would let unchecked words play), the hold is gone, and a reader
    can see who changed what and when."""
    qid = await _seed_held(engine, seeded, langs=("sk",))
    async with engine.begin() as c:
        await _translation(c, qid, "sk", SHORT)
    before = await _row(engine, qid)
    assert before["review_status"] == "pending_review"
    assert before["approval_revoked"]["kind"] == oh.HOLD_KIND
    item = await _plan_item(engine, qid)
    gates, embedder = _gates(ReplyVerifier(_reply())), FakeEmbedder()

    stats = await sa.apply_questions(engine, [item], actor="tester", execute=True,
                                     gates=gates, embed=embedder)

    row = await _row(engine, qid)
    assert item["apply"] == sa.APPLIED and stats["checked"] == 1
    assert row["question"] == NEW
    assert row["review_status"] == "approved" and row["reviewed_by"] == GATE_VERSION
    assert row["approval_revoked"] is None  # back to the record before the hold
    assert row["approval_fingerprint"] == row["fp_now"] != before["approval_fingerprint"]
    audit = row["provenance"]["extra"][sa.AUDIT_KEY]
    assert (audit["old_question"], audit["new_question"], audit["actor"]) == (LONG, NEW, "tester")
    assert audit["at"]
    # The approved sk translation was made from the old English text: stale now
    # (see case e), so the derived language index is re-derived without it.
    assert row["approved_languages"] == []
    json.dumps(item)  # the work list stays plain JSON (no vectors in it)


# ---- (b) a failing gate -----------------------------------------------------------------


async def test_failed_gate_leaves_old_text_held_and_release_still_restores_it(engine, seeded) -> None:
    """A rewrite the fact-check rejects must change nothing: the old text stays
    out of the App Store and the founder's undo (`--release`) still works for it."""
    qid = await _seed_held(engine, seeded)
    before = await _row(engine, qid)
    item = await _plan_item(engine, qid)
    gates = _gates(ReplyVerifier(_reply("contradicted")))
    embedder = FakeEmbedder()

    await sa.apply_questions(engine, [item], actor="tester", execute=True,
                             gates=gates, embed=embedder)

    row = await _row(engine, qid)
    assert item["apply"] == sa.GATE_HOLD and "factcheck_fail" in item["gate_reason"]
    assert row["question"] == LONG and row["review_status"] == "pending_review"
    assert row["approval_revoked"] == before["approval_revoked"]
    assert row["e0"] == 0.5 and embedder.calls == []  # no paid embedding for a rejected text
    async with engine.begin() as c:
        done = await oh.release(c, execute=True)
    assert (await _row(engine, qid))["review_status"] == "approved"
    assert str(qid) in done.released["question"]


# ---- (c) text edited between plan and apply -----------------------------------------------


async def test_text_edited_after_the_plan_is_skipped_and_reported(engine, seeded) -> None:
    """A verdict binds only the text it read: if someone edited the row after the
    plan, apply must not overwrite their edit with the model's rewrite."""
    qid = await _seed_held(engine, seeded)
    item = await _plan_item(engine, qid)
    async with engine.begin() as c:
        await c.execute(text("UPDATE questions SET question = :q WHERE id = :id"),
                        {"q": LONG + " Edited.", "id": qid})
    gates = _gates(ReplyVerifier(_reply()))

    await sa.apply_questions(engine, [item], actor="tester", execute=True,
                             gates=gates, embed=FakeEmbedder())

    row = await _row(engine, qid)
    assert item["apply"] == sa.CHANGED
    assert row["question"] == LONG + " Edited." and row["review_status"] == "pending_review"


# ---- (d) re-run ---------------------------------------------------------------------------


async def test_rerun_is_a_no_op(engine, seeded) -> None:
    """The work list is resumed many times: an applied text must never be gated,
    embedded or written a second time (no paid calls, no second audit entry)."""
    qid = await _seed_held(engine, seeded)
    item = await _plan_item(engine, qid)
    await sa.apply_questions(engine, [item], actor="tester", execute=True,
                             gates=_gates(ReplyVerifier(_reply())), embed=FakeEmbedder())
    after_first = await _row(engine, qid)

    assert sa.select_for_apply([item]) == []  # what the CLI would hand to apply
    gates, embedder = _gates(ReplyVerifier()), FakeEmbedder()
    await sa.apply_questions(engine, [item], actor="other", execute=True,
                             gates=gates, embed=embedder)  # even if forced through
    assert await _row(engine, qid) == after_first
    assert embedder.calls == []


# ---- (e) translations of a shortened English parent -----------------------------------------


async def test_translations_of_a_shortened_parent_go_stale_and_wait_for_retranslation(
    engine, seeded
) -> None:
    """What the tool does to an sk translation of a shortened English parent:
    an approved one is staled by the trigger (it was made from the old English
    and must not play next to the new text) and leaves the language index; a
    held one stays held (pending), so neither can reach a player until the later
    re-translation step. The tool never rewrites them itself (`AFTER_PARENT`)."""
    qid = await _seed_held(engine, seeded, langs=("sk", "cs"))
    async with engine.begin() as c:
        approved = await _translation(c, qid, "sk", SHORT)
        held = await _translation(c, qid, "cs", LONG)
        await _hold(c, {qid})  # also holds the long cs translation
    item = await _plan_item(engine, qid)

    await sa.apply_questions(engine, [item], actor="tester", execute=True,
                             gates=_gates(ReplyVerifier(_reply())), embed=FakeEmbedder())
    assert item["apply"] == sa.APPLIED

    async with engine.connect() as c:
        rows = {r["id"]: r for r in (await c.execute(text(
            "SELECT id, status, verification ? :k AS held FROM question_translations "
            "WHERE question_id = :q"), {"k": oh.HOLD_KEY, "q": qid})).mappings().all()}
    assert rows[approved]["status"] == "stale"
    assert rows[held]["status"] == "pending" and rows[held]["held"]
    assert (await _row(engine, qid))["approved_languages"] == []
    async with engine.connect() as c:
        assert not await _tr_servable(c, qid, "sk")
        assert not await _tr_servable(c, qid, "cs")


async def _seed_long_translation(engine, seeded):
    """Short English parent (stays approved), long held sk translation."""
    async with engine.begin() as c:
        qid = await _question(c, SHORT, langs=("sk",))
        seeded.append(qid)
        tid = await _translation(c, qid, "sk", LONG)
        await _hold(c, {qid})
    return qid, tid


async def _translation_item(engine, qid, tid, new="Ktora speváčka naspievala túto pieseň?") -> dict:
    async with engine.connect() as c:
        items = await sh.plan_texts(c, kinds=("translation",))
    item = next(i for i in items if i["id"] == str(tid))
    item.update(state=sh.VERIFIED, rewrite={"question": new, "explanation": "Pretože.",
                                            "form": "direct", "correct_answer": "Kate Bush"})
    return item


async def _tr(engine, tid) -> dict:
    async with engine.connect() as c:
        return dict((await c.execute(text(
            "SELECT t.question, t.status, t.verification, q.approved_languages "
            "FROM question_translations t JOIN questions q ON q.id = t.question_id "
            "WHERE t.id = :id"), {"id": tid})).mappings().one())


def _verdict(status: str, engine_holder: dict):
    """Stand-in for the #168 translation gate (the model call): sets the verdict
    exactly as `_write_verdict` does, for the rows the tool asks about."""
    calls = []

    async def verify(engine, lang, *, limit, question_ids):
        calls.append((lang, limit, question_ids))
        async with engine.begin() as c:
            await c.execute(text(
                "UPDATE question_translations SET status = :s, verification = "
                "jsonb_build_object('judge', 'canned') WHERE question_id = ANY(CAST(:q AS uuid[])) "
                "AND language = :l"), {"s": status, "q": question_ids, "l": lang})
            if status == "approved":
                await c.execute(text(
                    "UPDATE questions SET approved_languages = "
                    "array_append(array_remove(approved_languages, :l), :l) "
                    "WHERE id = ANY(CAST(:q AS uuid[]))"), {"l": lang, "q": question_ids})
    engine_holder["calls"] = calls
    return verify


async def test_translation_write_passes_through_the_translation_gate(engine, seeded) -> None:
    """A shortened sk text is written as pending (so it cannot play unchecked),
    judged by the translation gate on exactly that row, and only a gate approval
    puts it back in the language index; the audit survives the gate rewriting
    `verification` wholesale."""
    qid, tid = await _seed_long_translation(engine, seeded)
    item = await _translation_item(engine, qid, tid)
    seen: dict = {}
    await sa.apply_translations(engine, [item], actor="tester", execute=True,
                                verify=_verdict("approved", seen))
    row = await _tr(engine, tid)
    assert item["apply"] == sa.APPLIED
    assert seen["calls"] == [("sk", 1, [str(qid)])]
    assert row["question"].startswith("Ktora") and row["status"] == "approved"
    assert oh.HOLD_KEY not in row["verification"]
    assert row["verification"][sa.AUDIT_KEY]["old_question"] == LONG
    assert row["approved_languages"] == ["sk"]


async def test_translation_rejected_by_the_gate_keeps_its_hold(engine, seeded) -> None:
    """If the translation gate does not approve the shortened text, the row must
    not play and must keep its hold record, so a person can still find it and the
    hold's undo logic still sees it as held."""
    qid, tid = await _seed_long_translation(engine, seeded)
    item = await _translation_item(engine, qid, tid)
    await sa.apply_translations(engine, [item], actor="tester", execute=True,
                                verify=_verdict("rejected", {}))
    row = await _tr(engine, tid)
    assert item["apply"] == f"{sa.GATE_HOLD}:rejected"
    assert row["status"] == "rejected" and oh.HOLD_KEY in row["verification"]
    assert row["approved_languages"] == []


async def test_translation_edited_after_the_plan_is_skipped(engine, seeded) -> None:
    """Same guard as for questions: never overwrite a translation edited since the plan."""
    qid, tid = await _seed_long_translation(engine, seeded)
    item = await _translation_item(engine, qid, tid)
    async with engine.begin() as c:
        await c.execute(text("UPDATE question_translations SET question = 'Zmenené?' "
                             "WHERE id = :id"), {"id": tid})
    seen: dict = {}
    await sa.apply_translations(engine, [item], actor="tester", execute=True,
                                verify=_verdict("approved", seen))
    assert item["apply"] == sa.CHANGED and (await _tr(engine, tid))["question"] == "Zmenené?"
    assert seen["calls"] == []  # the translation gate was never asked


async def test_translation_dry_run_writes_nothing(engine, seeded) -> None:
    qid, tid = await _seed_long_translation(engine, seeded)
    item = await _translation_item(engine, qid, tid)
    await sa.apply_translations(engine, [item], actor="tester", execute=False)
    assert item["apply"] == sa.WOULD_GATE and (await _tr(engine, tid))["question"] == LONG


# ---- search vectors -------------------------------------------------------------------------


async def test_search_vectors_follow_the_new_text(engine, seeded) -> None:
    """Both vectors describe the text (serve-time ranking and duplicate detection):
    after a rewrite they must be the new text's, computed from the new question
    (and, for the dedup vector, its answer)."""
    qid = await _seed_held(engine, seeded)
    item = await _plan_item(engine, qid)
    embedder = FakeEmbedder()
    await sa.apply_questions(engine, [item], actor="tester", execute=True,
                             gates=_gates(ReplyVerifier(_reply())), embed=embedder)
    row = await _row(engine, qid)
    assert embedder.calls == [[NEW, f"Question: {NEW}\nAnswer: Kate Bush"]]
    assert (row["e0"], row["q0"]) == (pytest.approx(0.1), pytest.approx(0.2))
    assert row["embedding_model"] == row["embedding_qa_model"] == "text-embedding-3-small"


async def test_failed_embedding_writes_nothing_and_is_retried(engine, seeded) -> None:
    """A row must never play with a vector of text it no longer has: when the
    embedding call fails the text stays as it was (held), and a resume tries again."""
    qid = await _seed_held(engine, seeded)
    item = await _plan_item(engine, qid)
    await sa.apply_questions(engine, [item], actor="tester", execute=True,
                             gates=_gates(ReplyVerifier(_reply())), embed=FakeEmbedder(fail=True))
    row = await _row(engine, qid)
    assert item["apply"] == sa.EMBED_FAILED and sa.needs_apply(item)
    assert row["question"] == LONG and row["review_status"] == "pending_review"
    await sa.apply_questions(engine, [item], actor="tester", execute=True,
                             gates=_gates(ReplyVerifier(_reply())), embed=FakeEmbedder())
    assert item["apply"] == sa.APPLIED and (await _row(engine, qid))["question"] == NEW


# ---- paid sample and the monthly cap -----------------------------------------------------------


async def test_paid_cap_reached_keeps_the_subscription_verdict_and_says_so(
    engine, seeded, capsys, monkeypatch
) -> None:
    """Founder 2026-12-09: Opus on the subscription decides, the paid model only
    samples. When the 10 USD monthly cap is used up the sample is skipped, the text
    is still approved on the Opus verdict, and the run's summary tells the founder
    the cap was hit (otherwise a skipped sample would be invisible)."""
    import scripts.shorten_questions as cli

    qid = await _seed_held(engine, seeded)
    item = await _plan_item(engine, qid)
    gates = _gates(ReplyVerifier(), MemBudget(cap_cents=0), subscription_factcheck=True,
                   paid_sample=1.0, subscription_verifier=ReplyVerifier(_reply(), cost=0.0))
    real = sa.apply_questions

    async def apply_with_fixtures(*a, **kw):
        kw.pop("embed"), kw.pop("gate_options")  # the CLI's own (real key / real gates)
        return await real(engine, *a[1:], **kw, gates=gates, embed=FakeEmbedder())

    monkeypatch.setattr(cli.sa, "apply_questions", apply_with_fixtures)
    monkeypatch.setattr(cli, "_engine", lambda url: SimpleNamespace(dispose=_noop))
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setattr(cli.sa, "openai_embedder", lambda: FakeEmbedder())
    wl = cli.Path(__file__).parent / f"_wl_{qid}.json"
    cli.save_worklist(wl, {"meta": {}, "items": [item]})
    try:
        rc = await cli.cmd_apply(Namespace(
            execute=True, applied_by="tester", worklist=str(wl), limit=None, database_url="x",
            factcheck="subscription", paid_sample=0.05, languages=None))
        applied = cli.load_worklist(wl)["items"][0]["apply"]  # the saved work list
    finally:
        wl.unlink(missing_ok=True)
    out = capsys.readouterr().out
    assert rc == 0 and applied == sa.APPLIED
    assert (await _row(engine, qid))["review_status"] == "approved"
    assert "MONTHLY PAID FACT-CHECK CAP REACHED" in out and "subscription (Opus)" in out
    assert gates.spot_checks["skipped"] == 1


async def _noop() -> None:
    return None


def test_paid_sample_of_five_percent_is_accepted(monkeypatch) -> None:
    """The first real batch uses 0.05: it must pass validation and reach the gates."""
    import scripts.shorten_questions as cli

    monkeypatch.setattr("scripts.import_questions_json.ensure_subscription_login", lambda: None)
    args = Namespace(factcheck="subscription", paid_sample=0.05)
    cli.check_factcheck_args(None, args)
    assert cli._gate_options(args) == {"subscription_factcheck": True, "paid_sample": 0.05}
    QaGates(MemBudget(), **cli._gate_options(args))  # the gates accept it too
