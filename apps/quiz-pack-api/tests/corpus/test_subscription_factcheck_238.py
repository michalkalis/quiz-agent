"""Subscription fact-check for stock imports (#238 — question QA gates).

WHY: founder 2026-12-09 lets Opus on the Claude subscription approve manual
stock imports (it caught 7 of 7 confirmed findings in the 2026-12-07 eval,
Sonnet 5 of 7), with the paid gpt-5-mini check on a random sample only. He
does not want fact trust weakened, so these tests pin that Opus holds exactly
like the paid gate would, a paid disagreement still holds the row, the paid
budget is only touched by sampled rows, and the default (production) path is
unchanged.

Every model, page fetch and spend counter is faked: zero network, zero cost.
"""

from __future__ import annotations

import pytest
from app.corpus import qa_gates as gates
from app.corpus import subscription_factcheck as sub

from tests.corpus.test_qa_gates_238 import (
    CLOCK,
    FixedLanguage,
    MemBudget,
    ReplyVerifier,
    _ok_fetch,
    _q,
    _reply,
)


def _gates(opus, paid, budget, paid_sample: float, **kw) -> gates.QaGates:
    return gates.QaGates(
        budget,
        fetch=_ok_fetch,
        verifier=paid,
        language_gate=FixedLanguage(),
        clock=lambda: CLOCK,
        subscription_factcheck=True,
        paid_sample=paid_sample,
        subscription_verifier=opus,
        **kw,
    )


def _record(q) -> dict:
    return q.generation_metadata.extra[gates.GATES_KEY]


async def test_opus_pass_approves_without_touching_the_paid_budget() -> None:
    """The point of the decision: an unsampled row costs nothing and spends
    none of the 10 USD monthly cap."""
    opus, paid, budget = ReplyVerifier(_reply(), cost=0.0), ReplyVerifier(), MemBudget()
    g = _gates(opus, paid, budget, paid_sample=0.0)
    q = _q()
    assert (await g.check([q]))["q1"].passed
    fc = _record(q)["fact_check"]
    assert fc["model"] == "session:opus" and fc["cost_cents"] == 0.0
    assert "spot_check" not in _record(q)
    assert (
        opus.calls == 1 and paid.calls == 0 and budget.rows == {} and g.cost_cents == 0
    )


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        (_reply("contradicted"), "factcheck_fail"),
        (_reply(confidence=0.85), "factcheck_hold"),  # same 0.9 bar as the paid gate
        (None, "factcheck_unchecked"),  # session call failed: never a pass
    ],
)
async def test_opus_anything_but_pass_holds_and_never_calls_paid(reply, reason) -> None:
    """Opus is the approver: its hold is final for the import (no paid second
    opinion can rescue a row), and the row costs nothing."""
    opus, paid, budget = (
        ReplyVerifier(reply, reply),
        ReplyVerifier(_reply()),
        MemBudget(),
    )
    g = _gates(opus, paid, budget, paid_sample=1.0)
    out = (await g.check([_q()]))["q1"]
    assert not out.passed and out.reasons == [reason]
    assert paid.calls == 0 and budget.rows == {}


@pytest.mark.parametrize(
    "paid_reply", [_reply("contradicted"), _reply(confidence=0.85)]
)
async def test_sampled_paid_disagreement_holds_with_its_own_reason(paid_reply) -> None:
    """A real paid answer that disagrees with Opus is exactly the signal the
    sample exists for: the row waits for a human, findable by one grep."""
    budget = MemBudget()
    g = _gates(
        ReplyVerifier(_reply()), ReplyVerifier(paid_reply, cost=4.0), budget, 1.0
    )
    q = _q()
    out = (await g.check([q]))["q1"]
    assert not out.passed and out.reasons == ["factcheck_spot_check_fail"]
    record = _record(q)
    assert record["fact_check"]["verdict"] == "pass"  # Opus's own verdict is kept
    spot = record["spot_check"]
    assert spot["model"] == "gpt-5.6-luna" and spot["verdict"] in ("fail", "hold")
    assert spot["cost_cents"] == 4.0 and budget.rows == {1: 4.0}
    assert g.spot_checks == {"run": 1, "agreed": 0, "disagreed": 1, "skipped": 0}


async def test_sampled_paid_agreement_approves_and_counts() -> None:
    g = _gates(ReplyVerifier(_reply()), ReplyVerifier(_reply()), MemBudget(), 1.0)
    q = _q()
    assert (await g.check([q]))["q1"].passed
    assert _record(q)["spot_check"]["verdict"] == "pass"
    assert g.spot_checks == {"run": 1, "agreed": 1, "disagreed": 0, "skipped": 0}


class _CounterDown(MemBudget):
    async def reserve(self, question_id, model):
        raise RuntimeError("table missing")


@pytest.mark.parametrize(
    ("budget", "paid_reply", "skipped"),
    [
        (MemBudget(cap_cents=0), _reply(), gates.BUDGET_REACHED),
        (_CounterDown(), _reply(), "spend counter unavailable"),
        (MemBudget(), None, "fact-check call failed"),
    ],
)
async def test_spot_check_that_cannot_run_keeps_the_opus_pass(
    budget, paid_reply, skipped
) -> None:
    """The founder made Opus the approver; the paid model is a sample, not a
    gate. A full monthly cap or a broken counter must not stall stock imports,
    but the record says the sample was skipped and why."""
    paid = ReplyVerifier(paid_reply, paid_reply, cost=0.0)
    g = _gates(ReplyVerifier(_reply()), paid, budget, 1.0)
    q = _q()
    assert (await g.check([q]))["q1"].passed
    spot = _record(q)["spot_check"]
    assert spot["verdict"] == "unchecked" and skipped in spot["skipped"]
    assert g.spot_checks == {"run": 0, "agreed": 0, "disagreed": 0, "skipped": 1}


async def test_unsampled_rows_never_call_the_paid_model() -> None:
    ids = [f"q{i}" for i in range(20)]
    sampled = {i for i in ids if sub.in_paid_sample(i, 0.5)}
    assert 0 < len(sampled) < len(ids)
    paid = ReplyVerifier(*[_reply()] * len(sampled))
    g = _gates(ReplyVerifier(*[_reply()] * len(ids)), paid, MemBudget(), 0.5)
    qs = [_q(i) for i in ids]
    await g.check(qs)
    assert paid.calls == len(sampled)
    assert {q.id for q in qs if "spot_check" in _record(q)} == sampled


def test_sampling_is_stable_per_id_and_close_to_the_rate() -> None:
    """A rerun of the same import must sample the same rows (sha256, not the
    per-process salted hash()), and a higher rate only adds rows."""
    ids = [f"q{i}" for i in range(20)]
    assert [i for i in ids if sub.in_paid_sample(i, 0.5)] == [
        f"q{i}" for i in (0, 3, 4, 5, 6, 7, 9, 13, 14, 15, 17, 18, 19)
    ]
    many = [f"id-{i}" for i in range(1000)]
    low = {i for i in many if sub.in_paid_sample(i, 0.1)}
    assert 60 <= len(low) <= 140
    assert low <= {i for i in many if sub.in_paid_sample(i, 0.2)}
    assert not any(sub.in_paid_sample(i, 0.0) for i in many)
    assert all(sub.in_paid_sample(i, 1.0) for i in many)


async def test_default_mode_uses_only_the_paid_gate() -> None:
    """The production worker passes no options: nothing may change for it."""
    opus, paid = ReplyVerifier(_reply()), ReplyVerifier(_reply(), cost=3.0)
    g = gates.QaGates(
        MemBudget(),
        fetch=_ok_fetch,
        verifier=paid,
        language_gate=FixedLanguage(),
        subscription_verifier=opus,
    )
    q = _q()
    assert (await g.check([q]))["q1"].passed
    assert opus.calls == 0 and paid.calls == 1
    assert _record(q)["fact_check"]["model"] == "gpt-5.6-luna"
    assert "spot_check" not in _record(q)


def test_subscription_model_is_pinned_to_opus(monkeypatch) -> None:
    """Sonnet missed 2 of 7 confirmed findings: no role, map or gateway may
    swap the approver, and it never routes to a paid API."""
    from quiz_shared.llm import factory

    monkeypatch.setattr(factory, "resolve_model", lambda m: "session:sonnet")
    verifier = gates.QaGates(
        MemBudget(), subscription_factcheck=True
    )._subscription._verifier
    assert isinstance(verifier, sub.PinnedSubscriptionVerifier)
    assert verifier._session_model() == "session:opus"


@pytest.mark.parametrize("rate", [-0.1, 1.5])
def test_paid_sample_outside_zero_to_one_is_refused(rate) -> None:
    with pytest.raises(ValueError):
        gates.QaGates(MemBudget(), subscription_factcheck=True, paid_sample=rate)
