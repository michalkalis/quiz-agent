"""Re-gate pending rows whose fact-check never ran (#238 — question QA gates).

WHY: on 2026-12-09 an import put 47 questions in `pending_review` with
`factcheck_unchecked` (OpenAI out of credit). The importer skips existing ids,
so they would never get their check. The re-gate must touch ONLY those rows
(never undo a real fail/hold, a language hold, a banned source or an approved
row), approve a pass exactly like the importer does, keep a hold pending with
the new reason, and never approve a row whose text changed since the gates
read it (#238 F5: an approval is a verdict on one exact text).

DB reads/writes and the gates are faked (no network, no cost).
"""

from __future__ import annotations

import app.corpus.importer as lib
import pytest
from app.corpus import regate
from app.corpus.qa_gates import GATES_KEY, _store
from app.corpus.text_edit import VISIBLE_FIELDS, approval_fingerprint
from app.db import question_to_row
from app.scoring.machine_approval import GATE_VERSION
from sqlalchemy.dialects import postgresql

from tests.corpus.test_importer import StubGates, _clean, _id

ENGINE = object()  # never touched: reads and writes are faked below


def _record(*reasons: str, fact: str | None = "unchecked", language: str | None = None):
    record = {"version": GATE_VERSION, "verdict": "hold", "reasons": list(reasons)}
    if fact is not None:
        record["fact_check"] = {"verdict": fact, "hold_reasons": []}
    if language is not None:
        record["language"] = {"status": language}
    return record


def _row(name: str, record: dict | None, status: str = "pending_review", **kw):
    raw = _clean(name, **kw)
    if record is not None:
        raw["generation_metadata"]["extra"][GATES_KEY] = record
    q = lib.parse_questions([raw], status)[0]
    q.review_status = status
    return question_to_row(q)


class StoringGates(StubGates):
    """StubGates that also stores its record on the row, like `QaGates`."""

    async def check(self, questions):
        outcomes = await super().check(questions)
        for q in questions:
            o = outcomes[q.id]
            _store(q, {"verdict": "pass" if o.passed else "hold", "reasons": o.reasons})
        return outcomes


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch):
    state = {"rows": [], "writes": [], "stale": set()}

    async def load(engine, ids, tag, language, include_ungated=False):
        return state["rows"]

    async def write(engine, q, read_fingerprint):
        state["writes"].append(regate._update_stmt(q, read_fingerprint))
        return q.id not in state["stale"]

    monkeypatch.setattr(regate, "_load_rows", load)
    monkeypatch.setattr(regate, "_write_row", write)
    return state


def _values(stmt) -> dict:
    """SET values of an UPDATE (WHERE binds carry a `_1` suffix)."""
    params = stmt.compile(dialect=postgresql.dialect()).params
    return {k: v for k, v in params.items() if not k.endswith("_1")}


async def test_only_rows_whose_fact_check_never_ran_are_selected(db) -> None:
    """A real verdict (fail, language hold, banned source) or an approved row
    must never get a second chance at approval through this script."""
    db["rows"] = [
        _row("budget", _record("factcheck_unchecked:monthly budget reached")),
        _row("nocredit", _record("factcheck_unchecked"), language="sk"),
        _row("fail", _record("factcheck_fail", fact="fail")),
        _row("langheld", _record("language_fail", fact=None, language="fail"), language="sk"),
        _row("banned", _record("source_banned:forum", fact=None)),
        _row("approved", _record("factcheck_unchecked"), status="approved"),
        _row("norecord", None),
    ]
    gates = StoringGates()
    result = await regate.regate_unchecked_pending(ENGINE, execute=False, gates=gates)

    assert [q.id for q in result.selected] == [_id("budget"), _id("nocredit")]


async def test_ungated_pending_rows_need_the_opt_in_flag(db) -> None:
    """55 early-pilot rows have no gates record; today's behaviour (not selected)
    must stay the default so nobody re-gates them by accident."""
    db["rows"] = [_row("old", None)]
    result = await regate.regate_unchecked_pending(ENGINE, execute=False, gates=StoringGates())
    assert result.selected == []

    result = await regate.regate_unchecked_pending(
        ENGINE, execute=False, gates=StoringGates(), include_ungated=True
    )
    assert [q.id for q in result.selected] == [_id("old")]
    assert result.ungated_selected == 1


async def test_flag_never_takes_a_row_a_person_reviewed(db) -> None:
    """A human decision (`reviewed_by` a person) must not be overwritten by a
    machine gate; empty and `machine:*` stamps are fair game."""
    human = _row("human", None)
    human.reviewed_by = "michal"
    machine = _row("machine", None)
    machine.reviewed_by = "machine:gates-v2"
    db["rows"] = [human, machine, _row("empty", None)]
    result = await regate.regate_unchecked_pending(
        ENGINE, execute=False, gates=StoringGates(), include_ungated=True
    )
    assert [q.id for q in result.selected] == [_id("machine"), _id("empty")]


async def test_flag_keeps_rows_with_a_real_fact_check_verdict_out(db) -> None:
    """A real pass/fail verdict is a finished check; the flag only widens to
    rows without any record."""
    db["rows"] = [
        _row("fail", _record("factcheck_fail", fact="fail")),
        _row("pass", _record("x", fact="pass")),
    ]
    result = await regate.regate_unchecked_pending(
        ENGINE, execute=False, gates=StoringGates(), include_ungated=True
    )
    assert result.selected == []


async def test_dry_run_writes_nothing_and_calls_no_gate(db) -> None:
    """The default mode must be free and harmless on the prod database."""
    db["rows"] = [_row("a", _record("factcheck_unchecked"))]
    gates = StoringGates()
    result = await regate.regate_unchecked_pending(ENGINE, execute=False, gates=gates)

    assert len(result.selected) == 1
    assert gates.seen == [] and db["writes"] == []


async def test_passing_row_is_approved_with_the_importers_stamps(db) -> None:
    """A re-gated row must be indistinguishable from one the importer approved:
    same status, same `reviewed_by`, its own check time as `reviewed_at`."""
    db["rows"] = [_row("a", _record("factcheck_unchecked"))]
    result = await regate.regate_unchecked_pending(
        ENGINE, execute=True, gates=StoringGates()
    )

    # The same row through the importer's own approval step.
    imported = lib.parse_questions([_clean("a")], lib.AUTO_REVIEW_STATUS)
    await lib._run_gates(
        imported,
        lib.ImportResult(pending_reasons={_id("a"): lib.GATES_NOT_RUN},
                         block_reasons={lib.GATES_NOT_RUN: 1}),
        StoringGates(),
        ENGINE,
    )
    expected = question_to_row(imported[0])

    written = _values(db["writes"][0])
    assert (result.checked, result.approved, result.pending_reasons) == (1, 1, {})
    assert written["review_status"] == "approved"
    assert written["reviewed_by"] == expected.reviewed_by == GATE_VERSION
    assert written["reviewed_at"] == expected.reviewed_at is not None
    assert written["provenance"]["extra"][GATES_KEY]["verdict"] == "pass"


async def test_failing_row_stays_pending_with_the_new_reason_stored(db) -> None:
    """A real verdict replaces "never checked": the row stays out of the App
    Store and the reader sees why, not the old budget note."""
    db["rows"] = [_row("bad", _record("factcheck_unchecked"))]
    gates = StoringGates(hold={_id("bad"): "factcheck_fail"})
    result = await regate.regate_unchecked_pending(ENGINE, execute=True, gates=gates)

    written = _values(db["writes"][0])
    assert "review_status" not in written and "reviewed_by" not in written
    assert written["provenance"]["extra"][GATES_KEY]["reasons"] == ["factcheck_fail"]
    assert result.approved == 0
    assert result.pending_reasons == {"gates_v2=factcheck_fail": 1}


async def test_write_requires_still_pending_and_the_text_the_gates_read(db) -> None:
    """#238 F5: approving a row whose text was edited after the read would bind
    the approval to text no gate saw. Such a row is reported, not approved."""
    row = _row("a", _record("factcheck_unchecked"))
    db["rows"], db["stale"] = [row], {_id("a")}
    result = await regate.regate_unchecked_pending(
        ENGINE, execute=True, gates=StoringGates()
    )

    assert result.approved == 0
    assert result.pending_reasons == {regate.CHANGED_SINCE_READ: 1}
    sql = str(db["writes"][0].compile(dialect=postgresql.dialect()))
    assert "questions.review_status = %(review_status_1)s" in sql
    assert "question_approval_fingerprint(" in sql
    params = db["writes"][0].compile(dialect=postgresql.dialect()).params
    read = {name: getattr(row, name) for name in VISIBLE_FIELDS}
    assert approval_fingerprint("", read) in params.values()
    assert params["review_status_1"] == "pending_review"


async def test_rows_written_before_a_later_chunk_crashes_are_kept(db) -> None:
    """A crash mid-run must not lose checks already paid for: each chunk is
    written before the next chunk spends a gate call."""
    db["rows"] = [_row(f"r{i}", _record("factcheck_unchecked")) for i in range(11)]

    class CrashOnSecondChunk(StoringGates):
        async def check(self, questions):
            if self.seen:
                raise RuntimeError("killed")
            return await super().check(questions)

    with pytest.raises(RuntimeError, match="killed"):
        await regate.regate_unchecked_pending(
            ENGINE, execute=True, gates=CrashOnSecondChunk()
        )
    assert len(db["writes"]) == 10


def test_cli_subscription_mode_refuses_without_a_subscription_login(monkeypatch) -> None:
    """Same refusal as the importer: with API-key auth `claude -p` would bill
    the API, so the free approver would silently cost money."""
    import scripts.import_questions_json as importer_cli
    import scripts.regate_unchecked_pending as cli

    def no_subscription() -> None:
        raise RuntimeError("API-key auth refused")

    monkeypatch.setattr(importer_cli, "ensure_subscription_login", no_subscription)
    monkeypatch.setattr(cli, "_run", lambda args: pytest.fail("must not start"))
    monkeypatch.setattr("sys.argv", ["x", "--factcheck", "subscription", "--execute"])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2
