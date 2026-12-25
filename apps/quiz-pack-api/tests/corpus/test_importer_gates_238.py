"""Importer: gates-v2 is the importer's only path to `approved` (#238 — question QA gates, F6).

WHY: three of the 18 prod defects were imported with `--review-status
approved`, which stamped every row approved without reading it. Founder
2026-12-04 switched the new gates on for new questions. These tests pin, on the
real import function: nothing becomes `approved` without a gates-v2 pass (the
forced flag included), every hold lands in `pending_review` with its reason,
each approved row gets its own `reviewed_at`, and rows already in the corpus
are neither re-checked nor rewritten.

DB, embeddings and the gates are faked (no network, no cost).
"""

from __future__ import annotations

import app.corpus.importer as lib
import pytest
from app.scoring.machine_approval import GATE_VERSION

from tests.corpus import test_importer as base
from tests.corpus.test_importer import StubGates, _clean, _FakeEngine, _id

fake_db = base.fake_db  # recorder engine + StubGates as the default gates


@pytest.fixture
def captured(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(lib, "OpenAI", lambda: object())
    monkeypatch.setattr(
        lib,
        "_embed_batch",
        lambda client, texts: [[0.1] * lib.EMBEDDING_DIM for _ in texts],
    )
    rows: list[dict] = []
    real = lib._row_to_insert_dict
    monkeypatch.setattr(
        lib, "_row_to_insert_dict", lambda row: rows.append(real(row)) or rows[-1]
    )
    return rows


async def _run(
    rows, status=lib.AUTO_REVIEW_STATUS, gates=None, engine=None, execute=True
):
    return await lib.import_questions(
        lib.parse_questions(rows, status),
        database_url_or_engine=engine,
        review_status=status,
        execute=execute,
        qa_gates=gates,
    )


async def test_forced_approved_cannot_bypass_a_failing_gate(
    fake_db: _FakeEngine, captured: list[dict]
) -> None:
    """The old bypass, replayed: forced `approved` on a row the fact-check
    holds must land pending with the gate's reason, not approved."""
    gates = StubGates(hold={_id("q1"): "factcheck_fail"})
    result = await _run(
        [_clean("q1", reviewed_by="michal")], "approved", gates, fake_db
    )

    assert result.statuses[_id("q1")] == "pending_review"
    assert result.pending_reasons[_id("q1")] == "gates_v2=factcheck_fail"
    row = captured[0]
    assert row["review_status"] == "pending_review" and row["reviewed_by"] is None
    # The founder's rating survives as a request beside the row.
    assert row["provenance"]["extra"]["approval_request"]["requested_by"] == "michal"


async def test_forced_approved_row_passing_the_gates_is_machine_approved(
    fake_db: _FakeEngine, captured: list[dict]
) -> None:
    """A hand-curated row (no pipeline record) can still be approved, but only
    by the gates, and it says so in `reviewed_by`."""
    row = _clean("q1", reviewed_by="michal")
    del row["generation_metadata"]
    gates = StubGates()
    result = await _run([row], "approved", gates, fake_db)

    assert gates.seen == [_id("q1")]
    assert result.statuses[_id("q1")] == "approved"
    assert captured[0]["reviewed_by"] == GATE_VERSION


async def test_forced_approved_never_reaches_gates_with_a_deterministic_finding(
    fake_db: _FakeEngine, captured: list[dict]
) -> None:
    row = _clean("q1")
    row["generation_metadata"]["extra"]["craft_flag"] = "stem_leak(jupiter)"
    gates = StubGates()
    result = await _run([row], "approved", gates, fake_db)

    assert gates.seen == []
    assert result.statuses[_id("q1")] == "pending_review"
    assert result.pending_reasons[_id("q1")] == "craft_flag=stem_leak(jupiter)"


@pytest.mark.parametrize(
    "reason",
    [
        "source_banned:forum",
        "language_fail",
        "language_unchecked",
        "factcheck_fail",
        "factcheck_hold",
        "factcheck_unchecked:monthly budget reached",
    ],
)
async def test_each_gate_hold_lands_pending_with_its_reason(
    fake_db: _FakeEngine, captured: list[dict], reason: str
) -> None:
    gates = StubGates(hold={_id("bad"): reason})
    result = await _run(
        [_clean("bad", language="sk"), _clean("good")], gates=gates, engine=fake_db
    )

    assert result.statuses == {_id("bad"): "pending_review", _id("good"): "approved"}
    assert result.pending_reasons == {_id("bad"): f"gates_v2={reason}"}
    assert result.block_reasons == {f"gates_v2={reason}": 1}
    assert (result.approved, result.pending, result.gates_checked) == (1, 1, 2)
    assert {r["review_status"] for r in captured} == {"approved", "pending_review"}


async def test_reviewed_at_is_per_row_not_one_per_import(
    fake_db: _FakeEngine, captured: list[dict]
) -> None:
    """Audit gap from the root-cause doc: one timestamp per import run hid
    when each row was actually checked."""
    await _run([_clean("a"), _clean("b")], gates=StubGates(), engine=fake_db)
    stamps = {r["reviewed_at"] for r in captured}
    assert len(stamps) == 2 and None not in stamps


async def test_rows_already_in_the_corpus_are_not_rechecked_or_written(
    fake_db: _FakeEngine, captured: list[dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Existing approved questions are not touched (founder: the re-check of
    the pool is a separate, approved-budget step)."""

    async def _one_exists(session, ids):
        return {_id("old")}

    monkeypatch.setattr(lib, "_existing_ids", _one_exists)
    gates = StubGates()
    result = await _run([_clean("old"), _clean("new")], gates=gates, engine=fake_db)

    assert gates.seen == [_id("new")]
    assert [str(r["id"]) for r in captured] == [_id("new")]
    assert result.already_present == 1


async def test_dry_run_runs_no_gate_and_approves_nothing(fake_db: _FakeEngine) -> None:
    gates = StubGates()
    result = await _run([_clean("a")], gates=gates, engine=fake_db, execute=False)
    assert gates.seen == [] and result.approved == 0
    assert result.pending_reasons == {_id("a"): lib.GATES_NOT_RUN}


async def test_quarantine_status_runs_no_gate(
    fake_db: _FakeEngine, captured: list[dict]
) -> None:
    gates = StubGates()
    result = await _run([_clean("a")], "pending_review", gates, fake_db)
    assert gates.seen == [] and result.statuses[_id("a")] == "pending_review"


async def test_embedding_failure_means_no_paid_gate_call(
    fake_db: _FakeEngine, captured: list[dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Paid fact-checks must not be spent on a run that then dies on the
    embedding: everything that can fail cheaply runs before the gates."""

    def boom(client, texts):
        raise RuntimeError("embedding API down")

    monkeypatch.setattr(lib, "_embed_batch", boom)
    gates = StubGates()
    with pytest.raises(RuntimeError, match="embedding API down"):
        await _run([_clean("q1")], gates=gates, engine=fake_db)
    assert gates.seen == []
    assert captured == []


async def test_subscription_options_reach_the_default_gates_and_the_summary(
    fake_db: _FakeEngine, captured: list[dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Founder 2026-12-09: `--factcheck subscription` must actually switch the
    approver of a stock import; options lost on the way would silently run the
    paid gate on every row. The spot-check counts reach the printed summary."""
    built: list[StubGates] = []

    def factory(*args, **kwargs):
        built.append(StubGates(*args, **kwargs))
        built[-1].spot_checks = {"run": 1, "agreed": 1, "disagreed": 0, "skipped": 0}
        return built[-1]

    monkeypatch.setattr(lib, "QaGates", factory)
    options = {"subscription_factcheck": True, "paid_sample": 0.1}
    result = await lib.import_questions(
        lib.parse_questions([_clean("a")], lib.AUTO_REVIEW_STATUS),
        database_url_or_engine=fake_db,
        execute=True,
        gate_options=options,
    )
    # The importer adds its own default (explanation repair, on) next to them.
    assert built[0].options == {"repair_explanations": True, **options}
    assert result.spot_checks["agreed"] == 1 and result.approved == 1


def test_cli_subscription_mode_refuses_without_a_subscription_login(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With API-key auth `claude -p` would bill the API: the free approver
    would silently cost money. The script must not start at all."""
    import scripts.import_questions_json as cli

    def no_subscription() -> None:
        raise RuntimeError("API-key auth refused")

    monkeypatch.setattr(cli, "ensure_subscription_login", no_subscription)
    monkeypatch.setattr(cli, "_run", lambda args: pytest.fail("must not start"))
    argv = ["x", "--json-path", "b.json", "--factcheck", "subscription"]
    monkeypatch.setattr("sys.argv", argv)
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2


async def test_importer_lets_the_gates_repair_and_saves_the_repaired_text(
    fake_db: _FakeEngine, captured: list[dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Founder 2026-12-20: a disputed sentence in the explanation is repaired
    instead of pulling the question. A repair changes the row's text, so it is
    only worth anything if the importer (a) asks the gates for it by default,
    (b) stops asking when the off-switch is set and (c) writes the text the
    gates approved, not the one it read from the batch."""

    class RepairingGates(StubGates):
        async def check(self, questions):
            for q in questions:
                q.explanation = "Jupiter turns once in under ten hours."
            self.repairs = {"tried": 1, "repaired": 1}
            return await super().check(questions)

    built: list[StubGates] = []
    monkeypatch.setattr(
        lib, "QaGates", lambda *a, **kw: built.append(RepairingGates(*a, **kw)) or built[-1]
    )
    row = _clean("a", explanation="Jupiter turns in under ten hours, the fastest ever.")
    result = await lib.import_questions(
        lib.parse_questions([row], lib.AUTO_REVIEW_STATUS),
        database_url_or_engine=fake_db,
        execute=True,
    )
    assert built[0].options == {"repair_explanations": True}
    assert result.explanation_repairs == {"tried": 1, "repaired": 1}
    assert captured[0]["review_status"] == "approved"
    assert captured[0]["explanation"] == "Jupiter turns once in under ten hours."

    monkeypatch.setenv("EXPLANATION_REPAIR", "0")
    await lib.import_questions(
        lib.parse_questions([_clean("b")], lib.AUTO_REVIEW_STATUS),
        database_url_or_engine=fake_db,
        execute=True,
    )
    assert built[1].options == {"repair_explanations": False}
