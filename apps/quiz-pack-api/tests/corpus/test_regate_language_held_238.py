"""Fix and re-gate language-held rows (#238 — question QA gates).

WHY: a row held only for `language_fail` stays pending for ever. The path is a
reviewed wording fix + gates-v2 on the NEW text. It must never touch rows held
for another reason (a fact-check hold needs a fact-check answer, not new
wording), never change a field the writer may not edit, never approve text the
gates did not read, and never write on a dry run.

DB reads/writes and the gates are faked (no network, no cost).
"""

from __future__ import annotations

import pytest
from app.corpus import regate
from app.corpus import regate_language as rl
from app.corpus.qa_gates import GATES_KEY

from tests.corpus.test_importer import _id
from tests.corpus.test_regate_unchecked_pending_238 import (
    ENGINE,
    StoringGates,
    _record,
    _row,
    _values,
)

LANG = _record("language_fail", fact=None, language="fail")


def _fix(name: str, field: str = "question", new: str = "A better worded question?"):
    return {"id": _id(name), "field": field, "new": new}


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch):
    state = {"rows": [], "writes": [], "stale": set()}

    async def load(engine, ids):
        return [r for r in state["rows"] if str(r.id) in ids]

    async def write(engine, q, fields, read_fingerprint):
        state["writes"].append((q, list(fields), regate._update_stmt(q, read_fingerprint)))
        return q.id not in state["stale"]

    monkeypatch.setattr(rl, "_load_rows", load)
    monkeypatch.setattr(rl, "_write_fixed", write)
    return state


async def test_fixed_row_that_now_passes_is_approved_with_the_new_text(db) -> None:
    """The point of the path: the corrected wording, not the old, goes live."""
    db["rows"] = [_row("a", LANG, language="sk")]
    result = await rl.regate_language_held(
        ENGINE, [_fix("a")], execute=True, gates=StoringGates()
    )

    q, fields, stmt = db["writes"][0]
    assert q.question == "A better worded question?" and fields == ["question"]
    assert (result.checked, result.approved) == (1, 1)
    assert _values(stmt)["review_status"] == "approved"


async def test_fix_that_still_fails_stays_pending_with_new_text_and_record(db) -> None:
    """A bad fix must not approve; the reviewer sees the new text and the new reason."""
    db["rows"] = [_row("a", LANG, language="sk")]
    gates = StoringGates(hold={_id("a"): "language_fail"})
    result = await rl.regate_language_held(ENGINE, [_fix("a")], execute=True, gates=gates)

    q, _, stmt = db["writes"][0]
    values = _values(stmt)
    assert q.question == "A better worded question?"
    assert "review_status" not in values
    assert values["provenance"]["extra"][GATES_KEY]["reasons"] == ["language_fail"]
    assert result.approved == 0 and result.pending_reasons == {"gates_v2=language_fail": 1}


async def test_row_held_for_a_factcheck_reason_is_not_touched(db) -> None:
    """New wording cannot answer a fact-check hold: rejected, no gate call."""
    db["rows"] = [
        _row("f", _record("factcheck_fail", fact="fail")),
        _row("mixed", _record("language_fail", "factcheck_fail", fact="fail", language="fail")),
    ]
    gates = StoringGates()
    result = await rl.regate_language_held(
        ENGINE, [_fix("f"), _fix("mixed")], execute=True, gates=gates
    )

    assert db["writes"] == [] and gates.seen == []
    assert [why for _, why in result.rejected] == ["not_language_held"] * 2


async def test_fix_of_a_non_editable_field_or_unknown_id_is_rejected(db) -> None:
    """Only the text writer's fields may change; ids and status never do."""
    db["rows"] = [_row("a", LANG, language="sk")]
    fixes = [_fix("a", field="review_status", new="approved"), _fix("ghost")]
    gates = StoringGates()
    result = await rl.regate_language_held(ENGINE, fixes, execute=True, gates=gates)

    assert db["writes"] == [] and gates.seen == []
    assert sorted(why for _, why in result.rejected) == [
        "field_not_editable:review_status",
        "unknown_or_not_pending",
    ]


async def test_row_changed_after_the_read_is_not_written(db) -> None:
    """#238 F5: never approve a verdict over text someone edited meanwhile."""
    db["rows"], db["stale"] = [_row("a", LANG, language="sk")], {_id("a")}
    result = await rl.regate_language_held(
        ENGINE, [_fix("a")], execute=True, gates=StoringGates()
    )

    assert result.approved == 0
    assert result.pending_reasons == {regate.CHANGED_SINCE_READ: 1}


async def test_dry_run_writes_nothing_and_calls_no_gate(db) -> None:
    """The default mode must be free and harmless on the prod database."""
    db["rows"] = [_row("a", LANG, language="sk")]
    gates = StoringGates()
    result = await rl.regate_language_held(ENGINE, [_fix("a")], execute=False, gates=gates)

    assert result.changes == {_id("a"): ["question"]}
    assert gates.seen == [] and db["writes"] == []


def test_is_language_held_needs_every_reason_to_be_a_language_one(db) -> None:
    """One non-language reason means wording alone cannot release the row."""
    from app.corpus.regate import row_to_question

    only = row_to_question(_row("a", _record("language_fail", "language_fail:x", fact=None)))
    mixed = row_to_question(_row("b", _record("language_fail", "factcheck_fail", fact=None)))
    assert rl.is_language_held(only) and not rl.is_language_held(mixed)


async def test_false_alarm_row_is_rechecked_unchanged_and_approved(db) -> None:
    """A language hold an editor judged a false alarm needs no wording change:
    the new verdict alone releases it, and its text must stay identical."""
    row = _row("a", LANG, language="sk")
    before = row.question
    db["rows"] = [row]
    result = await rl.regate_language_held(
        ENGINE, [], no_change=[{"id": _id("a"), "reason": "fine"}],
        execute=True, gates=StoringGates(),
    )

    q, fields, stmt = db["writes"][0]
    assert fields == [] and q.question == before
    assert (result.unchanged_checked, result.unchanged_approved) == (1, 1)
    assert _values(stmt)["review_status"] == "approved"
