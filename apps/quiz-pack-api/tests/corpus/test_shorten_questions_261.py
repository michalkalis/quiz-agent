"""Shorten existing questions and send them back through the checks (#261 — plain, direct questions).

WHY: the founder wants every long question rewritten (longest and held ones
first), but a shortened question must still ask the SAME fact with the SAME
single answer, in the same language, and it may only play in the App Store
version again after the #238 gates approved exactly its new text. These tests
guard the places where a rewrite could silently change a question: what gets
selected, what the deterministic post-checks let through, what a
`cannot_shorten` does, and that the write goes only through the safe path and
only after a gate pass. Model, gates and database are faked (no network, no cost).
"""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from app.corpus import shorten as sh
from app.corpus import shorten_apply as sa
from app.corpus.overlong_hold import HOLD_KIND
from app.corpus.shorten_llm import Shortener
from app.corpus.text_edit import VISIBLE_FIELDS
from scripts.shorten_questions import load_worklist, save_worklist
from sqlalchemy.dialects import postgresql

from tests.corpus.test_regate_unchecked_pending_238 import ENGINE, StoringGates, _row

LONG_EN = (
    "Stranger Things' fourth season sent Running Up That Hill, a 1985 song, back to the "
    "top of the world charts in 2022. Which British singer originally recorded it?"
)


def _item(question=LONG_EN, answer="Kate Bush", lang="en", **kw) -> dict:
    item = {
        "key": f"question:{kw.get('id', 'x')}", "kind": "question", "id": "x",
        "question_id": "x", "lang": lang, "type": "text", "question": question,
        "correct_answer": answer, "alternative_answers": [], "possible_answers": None,
        "explanation": "The song was a hit in 1985.", "source_excerpt": "",
        "held": False, "words": len(question.split()), "state": sh.PLANNED,
    }
    item.update(kw)
    return item


def _rewrite(question, answer="Kate Bush", explanation="The song was a hit in 1985."):
    return {"question": question, "explanation": explanation, "correct_answer": answer}


# ---- selection ----------------------------------------------------------------


def test_held_texts_come_first_then_the_longest_and_quota_caps_per_language() -> None:
    """Founder: longest first, and the held texts (out of the App Store version
    today) before the ones still playing."""
    items = [
        _item(id="a", words=40, held=False, key="question:a"),
        _item(id="b", words=31, held=True, key="question:b"),
        _item(id="c", words=45, held=True, key="question:c"),
        _item(id="d", words=35, held=True, key="question:d", lang="sk"),
    ]
    picked = sh.order_and_pick(items)
    assert [i["key"] for i in picked] == ["question:c", "question:d", "question:b", "question:a"]
    assert [i["key"] for i in sh.order_and_pick(items, {"en": 1})] == ["question:c"]


class _Conn:
    def __init__(self, questions, translations) -> None:
        self._rows = {"questions q WHERE": questions, "question_translations t": translations}

    async def execute(self, stmt, params=None):
        sql = str(stmt)
        rows = next(v for k, v in self._rows.items() if k in sql)
        return SimpleNamespace(mappings=lambda: SimpleNamespace(all=lambda: rows))


def _db_row(id_, question, lang="en", **kw) -> dict:
    row = {"id": id_, "question_id": id_, "lang": lang, "category": "music", "type": "text",
           "question": question, "possible_answers": None, "correct_answer": "X",
           "alternative_answers": [], "headline_answer": None, "explanation": "E.",
           "source_url": "https://en.wikipedia.org/wiki/X", "source_excerpt": "",
           "status": "approved", "held": False}
    row.update(kw)
    return row


async def test_plan_keeps_only_rule_breakers_and_defers_translations_of_long_parents() -> None:
    """A short text has nothing to fix; a translation of a long English parent
    must wait for the parent (its new text stales the translation anyway)."""
    conn = _Conn(
        [_db_row("long", LONG_EN), _db_row("short", "Who recorded Running Up That Hill?")],
        [_db_row("t1", "Kto " + " ".join(["slovo"] * 25) + "?", lang="sk",
                 src_question=LONG_EN, src_explanation=""),
         _db_row("t2", "Kto " + " ".join(["slovo"] * 25) + "?", lang="sk",
                 src_question="Who sang it?", src_explanation="")],
    )
    items = await sh.plan_texts(conn)
    states = {i["id"]: i["state"] for i in items}
    assert states == {"long": sh.PLANNED, "t1": sh.AFTER_PARENT, "t2": sh.PLANNED}


def test_selection_sql_excludes_kids_family_and_pack_rows() -> None:
    """Kids/family questions keep their own shape (founder 2026-12-13) and pack
    rows belong to their buyer: the SELECT itself must never reach them."""
    for sql in (str(sh._QUESTIONS_SQL), str(sh._TRANSLATIONS_SQL)):
        assert "q.age_band IS NULL" in sql
        assert "NOT LIKE 'family-%'" in sql
        assert "q.pack_id IS NULL" in sql


# ---- deterministic post-checks --------------------------------------------------


def test_clean_rewrite_passes_and_moved_fact_in_explanation_is_allowed() -> None:
    reasons = sh.post_check_reasons(_item(), _rewrite(
        "Which singer recorded Running Up That Hill?",
        explanation="Stranger Things brought the 1985 song back to the top of the charts in 2022.",
    ))
    assert reasons == []


def test_rewrite_that_changes_the_answer_is_rejected() -> None:
    """The answer is fixed; a model that 'fixes' it changes the question's fact."""
    reasons = sh.post_check_reasons(
        _item(), _rewrite("Which singer recorded Running Up That Hill?", answer="Madonna"))
    assert "answer_changed" in reasons


def test_rewrite_that_puts_the_answer_in_the_question_is_rejected() -> None:
    reasons = sh.post_check_reasons(
        _item(), _rewrite("Did Kate Bush record Running Up That Hill?"))
    assert "answer_in_question" in reasons


def test_rewrite_that_adds_a_new_number_or_name_is_rejected() -> None:
    """A shortened question may only drop facts, never invent one."""
    reasons = sh.post_check_reasons(
        _item(), _rewrite("Which singer recorded Running Up That Hill in London in 1984?"))
    assert any(r.startswith("new_fact_in_question") and "1984" in r and "london" in r
               for r in reasons)


def test_rewrite_that_still_breaks_the_rule_is_rejected() -> None:
    long_one = "Which " + " ".join(["very"] * 20) + " singer recorded Running Up That Hill?"
    reasons = sh.post_check_reasons(_item(), _rewrite(long_one))
    assert any(r.startswith("rule:long_stem") for r in reasons)


def test_inflected_slovak_name_is_not_a_new_fact_but_english_output_is_caught() -> None:
    """sk/cs inflect names (Praha -> v Prahe): that is the same name. A reply in
    English for a Slovak question is a different language and must not pass."""
    old = ("Najstarší orloj na svete, ktorý stále funguje, je od roku 1410 na radnici "
           "v meste Praha a každú hodinu sa na ňom ukazujú apoštoli. Ako sa volá?")
    item = _item(question=old, answer="Pražský orloj", lang="sk", explanation="")
    ok = sh.post_check_reasons(item, _rewrite(
        "Ako sa volá najstarší fungujúci orloj v Prahe?", answer="Pražský orloj", explanation=""))
    assert ok == []
    english = sh.post_check_reasons(item, _rewrite(
        "What is the oldest working clock in Prague called?", answer="Pražský orloj",
        explanation=""))
    assert "diacritics_lost" in english


# ---- model calls: cannot_shorten, verification, resumability ------------------------


class _Chat:
    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    async def ainvoke(self, messages):
        self.prompts.append(messages[0].content)
        return SimpleNamespace(content=json.dumps(self.replies.pop(0)), usage_metadata={})


async def test_cannot_shorten_keeps_no_rewrite_and_is_never_applied() -> None:
    """A story-dependent question stays as it is, held for a person."""
    item = _item()
    chat = _Chat({"items": [{"index": 1, "status": "cannot_shorten", "reason": "story"}]})
    await Shortener(chat=chat).rewrite_batch([item])
    assert item["state"] == sh.CANNOT and "rewrite" not in item
    assert len(chat.prompts) == 1  # no verification call for it
    assert sa.select_for_apply([item]) == []


async def test_verification_fail_blocks_apply_and_pass_allows_it() -> None:
    """Every rewrite needs an independent pass on every check before any write."""
    good, bad = _item(id="g", key="question:g"), _item(id="b", key="question:b")
    new = {"status": "ok", "question": "Which singer recorded Running Up That Hill?",
           "explanation": "The song was a hit in 1985.", "correct_answer": "Kate Bush"}
    checks = dict.fromkeys(
        ("same_fact", "same_single_answer", "unambiguous", "no_giveaway", "no_new_fact",
         "natural"), True)
    chat = _Chat(
        {"items": [{"index": 1, **new}, {"index": 2, **new}]},
        {"items": [{"index": 1, **checks, "verdict": "pass"},
                   {"index": 2, **checks, "unambiguous": False, "verdict": "pass"}]},
    )
    await Shortener(chat=chat).rewrite_batch([good, bad])
    assert "Kate Bush" in chat.prompts[1] and "Which singer recorded" in chat.prompts[1]
    assert (good["state"], bad["state"]) == (sh.VERIFIED, sh.VERIFY_FAILED)
    assert sa.select_for_apply([good, bad]) == [good]


async def test_unparsable_reply_leaves_items_retryable(tmp_path) -> None:
    """Resumable: a broken batch is retried next run, finished items are not redone."""
    item, done = _item(), _item(id="d", key="question:d", state=sh.VERIFIED)

    class Broken(_Chat):
        async def ainvoke(self, messages):
            return SimpleNamespace(content="not json", usage_metadata={})

    await Shortener(chat=Broken()).rewrite_batch([item])
    assert item["state"] == sh.ERROR and item["state"] in sh.REWRITABLE
    path = tmp_path / "w.json"
    save_worklist(path, {"meta": {}, "items": [item, done]})
    again = [i for i in load_worklist(path)["items"] if i["state"] in sh.REWRITABLE]
    assert [i["key"] for i in again] == [item["key"]]


def test_resume_reruns_only_unchecked_gate_holds() -> None:
    """A real gate verdict is final for that text; only a check that could not
    run (budget, error) is tried again, and an applied text never twice."""
    base = {"state": sh.VERIFIED}
    assert sa.needs_apply({**base})
    assert sa.needs_apply({**base, "apply": sa.GATE_HOLD,
                           "gate_reason": "gates_v2=factcheck_unchecked:error"})
    assert not sa.needs_apply({**base, "apply": sa.GATE_HOLD,
                               "gate_reason": "gates_v2=factcheck_fail"})
    assert not sa.needs_apply({**base, "apply": sa.APPLIED})


# ---- apply ----------------------------------------------------------------------


def _verified_from(row, new="Which planet spins fastest?") -> dict:
    visible = {n: getattr(row, n) for n in VISIBLE_FIELDS}
    return {
        "key": f"question:{row.id}", "kind": "question", "id": str(row.id),
        "question_id": str(row.id), "lang": "en", "question": row.question,
        "explanation": row.explanation, "state": sh.VERIFIED,
        "read_fingerprint": sh.read_fingerprint(visible),
        "rewrite": {"question": new, "explanation": row.explanation or "", "form": "direct"},
    }


@pytest.fixture
def apply_db(monkeypatch: pytest.MonkeyPatch):
    state = {"rows": {}, "writes": []}

    async def load(engine, ids):
        return {i: state["rows"][i] for i in ids if i in state["rows"]}

    async def write(engine, item, q, actor):
        state["writes"].append((item["id"], q))
        return True

    monkeypatch.setattr(sa, "_load_question_rows", load)
    monkeypatch.setattr(sa, "_write_approved", write)
    return state


def _held(name: str):
    row = _row(name, None, status="pending_review")
    row.approval_revoked = {"kind": HOLD_KIND, "previous_approval_revoked": None}
    return row


async def test_gate_pass_writes_the_new_text_as_approved(apply_db) -> None:
    row = _held("a")
    apply_db["rows"][str(row.id)] = row
    item = _verified_from(row)
    gates = StoringGates()
    await sa.apply_questions(ENGINE, [item], actor="t", execute=True, gates=gates)
    ((_wid, q),) = apply_db["writes"]
    assert gates.seen == [str(row.id)] and item["apply"] == sa.APPLIED
    assert q.question == "Which planet spins fastest?" and q.review_status == "approved"
    assert q.generation_metadata.extra[sa.AUDIT_KEY]["old_question"] == row.question


async def test_gate_fail_writes_nothing_and_the_row_stays_held(apply_db) -> None:
    """A failed check must never approve, and the old text stays (release works)."""
    row = _held("a")
    apply_db["rows"][str(row.id)] = row
    item = _verified_from(row)
    gates = StoringGates(hold={str(row.id): "factcheck_fail"})
    await sa.apply_questions(ENGINE, [item], actor="t", execute=True, gates=gates)
    assert apply_db["writes"] == [] and item["apply"] == sa.GATE_HOLD


async def test_text_changed_since_plan_is_not_gated_or_written(apply_db) -> None:
    """#238 F5: a verdict only binds the exact text it read."""
    row = _held("a")
    item = _verified_from(row)
    row.question = "Edited by someone else meanwhile?"
    apply_db["rows"][str(row.id)] = row
    gates = StoringGates()
    await sa.apply_questions(ENGINE, [item], actor="t", execute=True, gates=gates)
    assert gates.seen == [] and apply_db["writes"] == [] and item["apply"] == sa.CHANGED


async def test_dry_run_calls_no_gate(apply_db) -> None:
    row = _held("a")
    apply_db["rows"][str(row.id)] = row
    item = _verified_from(row)
    gates = StoringGates()
    await sa.apply_questions(ENGINE, [item], actor="t", execute=False, gates=gates)
    assert gates.seen == [] and item["apply"] == sa.WOULD_GATE


async def test_write_goes_through_the_safe_path_and_clears_the_hold(monkeypatch) -> None:
    """The text change must go through `write_question_text` (trigger reason,
    staled translations); the hold record goes back to the record before the
    hold only in the same transaction as the approval."""
    row = _held("a")
    row.approval_revoked["previous_approval_revoked"] = {"reason": "older revoke"}
    item = _verified_from(row)
    now = SimpleNamespace(review_status=row.review_status, approval_revoked=row.approval_revoked,
                          _mapping={n: getattr(row, n) for n in VISIBLE_FIELDS})
    stmts, edits = [], []

    class Conn:
        async def execute(self, stmt, params=None):
            stmts.append(stmt)
            return SimpleNamespace(one_or_none=lambda: now, rowcount=1)

    class Engine:
        @asynccontextmanager
        async def begin(self):
            yield Conn()

    async def safe_write(conn, qid, **kw):
        edits.append((str(qid), kw))

    monkeypatch.setattr(sa, "write_question_text", safe_write)
    from app.db import row_to_question

    q = row_to_question(row)
    q.question, q.review_status, q.reviewed_by = item["rewrite"]["question"], "approved", "g"
    assert await sa._write_approved(Engine(), item, q, "tester")
    ((_qid, kw),) = edits
    assert kw["text_fields"] == {"question": "Which planet spins fastest?"}
    assert kw["actor"] == "tester" and "#261" in kw["reason"]
    params = stmts[-1].compile(dialect=postgresql.dialect()).params
    assert params["review_status"] == "approved"
    assert params["approval_revoked"] == {"reason": "older revoke"}


async def test_retry_sends_the_rejection_reason_and_stops_after_two_attempts() -> None:
    """A rejected rewrite gets exactly one more try, told why it failed; it
    never loops on the subscription."""
    item = _item(state=sh.VERIFY_FAILED, attempts=1, reason="unambiguous: lungs fit too",
                 rewrite=_rewrite("Which organ grew bigger?"))
    assert not sh.wants_rewrite(item) and sh.wants_rewrite(item, retry_failed=True)
    chat = _Chat({"items": [{"index": 1, "status": "cannot_shorten", "reason": "needs story"}]})
    await Shortener(chat=chat).rewrite_batch([item])
    assert "lungs fit too" in chat.prompts[0] and "Which organ grew bigger?" in chat.prompts[0]
    item["state"] = sh.VERIFY_FAILED
    assert item["attempts"] == 2 and not sh.wants_rewrite(item, retry_failed=True)
