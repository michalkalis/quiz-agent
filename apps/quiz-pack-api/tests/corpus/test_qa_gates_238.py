"""gates-v2 runner (#238 — question QA gates, F6: importer path to approved).

WHY: `approved` serves to every player, App Store included. Prod shipped
approved questions with false explanations, forum sources and broken Slovak
because nothing read those fields before approval. These tests pin that each
gate on its own keeps a bad row out, that the monthly fact-check budget
(founder 2026-12-04: 10 USD) can only ever hold a row back, never let it
through unchecked, and that the decision rests on the approved model only.

Every model, page fetch and spend counter is faked: zero network, zero cost.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

import pytest
from app.corpus import qa_gates as gates
from app.generation.language_gate import FAIL, PASS, UNCHECKED, LanguageVerdict, combine
from app.verification.fact_verifier import FactVerifier
from app.verification.source_fetch import FetchedSource
from quiz_shared.models.question import Question

from tests.verification import test_qa_gates_238_regression as reg

WIKI = "https://en.wikipedia.org/wiki/Jupiter"
CLOCK = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)


def _q(qid: str = "q1", language: str = "en", source_url: str = WIKI, **kw) -> Question:
    return Question.model_validate(
        {
            "id": qid,
            "question": "Which planet spins fastest?",
            "correct_answer": "Jupiter",
            "explanation": "Jupiter turns once in under ten hours.",
            "topic": "Space",
            "category": "science-nature",
            "difficulty": "medium",
            "language": language,
            "source_url": source_url,
            **kw,
        }
    )


def _reply(status: str = "supported", confidence: float = 0.95, **extra) -> str:
    claims = [
        {
            "field": "explanation",
            "claim": "Jupiter turns in under 10 h",
            "kind": "checkable",
            "status": status,
        }
    ]
    return "verdict follows\n" + json.dumps(
        {"claims": claims, "answer_correct": True, "confidence": confidence, **extra}
    )


class ReplyVerifier(FactVerifier):
    """Answers with canned replies; counts calls (= paid calls in prod)."""

    def __init__(self, *replies: str | None, cost: float = 4.0) -> None:
        super().__init__(gates.PINNED_FACTCHECK_MODEL)
        self.replies = list(replies)
        self.cost = cost
        self.calls = 0

    def _available(self) -> bool:
        return True

    async def _call(self, prompt, max_output_tokens=0):
        self.calls += 1
        return self.replies.pop(0), self.cost


class MemBudget:
    """In-memory stand-in for FactCheckBudget with the same contract."""

    def __init__(self, cap_cents: float = 1000.0, estimate_cents: float = 10.0) -> None:
        self.cap_cents, self.estimate_cents = cap_cents, estimate_cents
        self.rows: dict[int, float] = {}

    async def reserve(self, question_id: str, model: str) -> int | None:
        assert model == gates.PINNED_FACTCHECK_MODEL
        if sum(self.rows.values()) + self.estimate_cents > self.cap_cents:
            return None
        rid = len(self.rows) + 1
        self.rows[rid] = self.estimate_cents
        return rid

    async def settle(self, reservation_id: int, cost_cents: float) -> None:
        self.rows[reservation_id] = cost_cents


class FixedLanguage:
    def __init__(self, status: str = PASS, findings: list[str] | None = None) -> None:
        self.status, self.findings = status, findings or []
        self.seen: list[str] = []

    async def check(self, rows):
        self.seen += [r["id"] for r in rows]
        return [LanguageVerdict(self.status, self.findings) for _ in rows]


async def _ok_fetch(url: str) -> FetchedSource:
    return FetchedSource(url, "ok", text="Jupiter rotates in 9 h 55 min.")


async def _dead_fetch(url: str) -> FetchedSource:
    return FetchedSource(url, "unavailable", reason="http_404")


def _gates(verifier=None, budget=None, language=None, fetch=_ok_fetch) -> gates.QaGates:
    return gates.QaGates(
        budget or MemBudget(),
        fetch=fetch,
        verifier=verifier or ReplyVerifier(_reply()),
        language_gate=language or FixedLanguage(),
        clock=lambda: CLOCK,
    )


async def test_clean_row_passes_and_keeps_its_evidence() -> None:
    budget = MemBudget()
    g = _gates(ReplyVerifier(_reply(), cost=3.5), budget)
    q = _q()
    out = (await g.check([q]))["q1"]
    assert out.passed and out.checked_at == CLOCK
    record = q.generation_metadata.extra[gates.GATES_KEY]
    assert record["verdict"] == "pass" and record["version"] == "machine:gates-v2"
    assert record["fact_check"]["model"] == "gpt-5.6-luna"
    assert record["source_quality"]["verdict"] == "preferred"
    # The reservation is settled to the measured cost, not left at the estimate.
    assert budget.rows == {1: 3.5} and g.cost_cents == 3.5


async def test_banned_source_holds_without_any_paid_call() -> None:
    verifier = ReplyVerifier(_reply())
    budget = MemBudget()
    out = (
        await _gates(verifier, budget).check(
            [_q(source_url="https://www.reddit.com/r/x")]
        )
    )["q1"]
    assert not out.passed and out.reasons[0].startswith("source_banned:")
    assert verifier.calls == 0 and budget.rows == {}


@pytest.mark.parametrize("status", [FAIL, UNCHECKED])
async def test_sk_language_fail_or_unchecked_holds(status: str) -> None:
    """F4: a grammar error in the explanation is read aloud to players; and a
    language gate that could not answer is not a pass."""
    verifier = ReplyVerifier(_reply())
    lang = FixedLanguage(status, ["explanation: grammar “vyhadzujú dobrým dôvodom”"])
    out = (await _gates(verifier, language=lang).check([_q(language="sk")]))["q1"]
    assert not out.passed and out.reasons == [f"language_{status}"]
    assert verifier.calls == 0


async def test_english_row_does_not_need_the_sk_cs_language_gate() -> None:
    lang = FixedLanguage(FAIL, ["x"])
    out = (await _gates(language=lang).check([_q(language="en")]))["q1"]
    assert out.passed and lang.seen == []


@pytest.mark.parametrize(
    ("replies", "reason"),
    [
        ((_reply("contradicted"),), "factcheck_fail"),
        ((_reply(confidence=0.85),), "factcheck_hold"),  # below the 0.9 bar
        (("no json", "still no json"), "factcheck_unchecked"),
        ((None,), "factcheck_unchecked"),  # API error
    ],
)
async def test_fact_check_anything_but_pass_holds(replies, reason) -> None:
    q = _q()
    out = (await _gates(ReplyVerifier(*replies)).check([q]))["q1"]
    assert not out.passed and out.reasons == [reason]
    assert q.generation_metadata.extra[gates.GATES_KEY]["reasons"] == [reason]


async def test_confidence_bar_is_not_lowered_by_the_env(monkeypatch) -> None:
    """QA_CONFIDENCE_BAR tunes the eval script; approval stays at 0.9."""
    monkeypatch.setattr("app.verification.whole_question_check.CONFIDENCE_BAR", 0.5)
    out = (await _gates(ReplyVerifier(_reply(confidence=0.86))).check([_q()]))["q1"]
    assert not out.passed


async def test_dead_source_passes_only_by_the_documented_rule() -> None:
    """Step-3 rule: unavailable source + every claim supported at the bar +
    a proposed replacement → pass (proposal kept for the founder). No
    replacement, or a replacement of a banned kind → hold."""
    good = _reply(replacement_source_url="https://www.britannica.com/place/Jupiter")
    banned = _reply(replacement_source_url="https://www.reddit.com/r/space")
    q = _q()
    assert (await _gates(ReplyVerifier(good), fetch=_dead_fetch).check([q]))[
        "q1"
    ].passed
    fc = q.generation_metadata.extra[gates.GATES_KEY]["fact_check"]
    assert fc["replacement_source_url"].startswith("https://www.britannica.com")
    held = (await _gates(ReplyVerifier(_reply()), fetch=_dead_fetch).check([_q()]))[
        "q1"
    ]
    assert held.reasons == ["factcheck_hold"]
    held = (await _gates(ReplyVerifier(banned), fetch=_dead_fetch).check([_q()]))["q1"]
    assert held.reasons == ["factcheck_hold:replacement_source_banned"]


async def test_budget_reached_leaves_rows_unchecked_and_logs_once(caplog) -> None:
    """Founder 2026-12-04: at most the monthly cap. Over it the check is not
    called at all, the row is `unchecked` (never approved) and the run says so
    loudly, once, not once per question."""
    verifier = ReplyVerifier(_reply(), _reply(), cost=10.0)
    budget = MemBudget(cap_cents=15, estimate_cents=10)  # room for one call
    g = _gates(verifier, budget)
    with caplog.at_level(logging.ERROR, logger="app.corpus.qa_gates"):
        out = await g.check([_q("a"), _q("b"), _q("c")])
    assert out["a"].passed
    for qid in ("b", "c"):
        assert not out[qid].passed
        assert out[qid].reasons == [f"factcheck_unchecked:{gates.BUDGET_REACHED}"]
    assert verifier.calls == 1 and g.budget_reached == 2
    assert sum("BUDGET REACHED" in r.message for r in caplog.records) == 1


async def test_spend_counter_down_means_no_call_and_no_approval() -> None:
    class Broken(MemBudget):
        async def reserve(self, question_id, model):
            raise RuntimeError("table missing")

    verifier = ReplyVerifier(_reply())
    out = (await _gates(verifier, Broken()).check([_q()]))["q1"]
    assert not out.passed and verifier.calls == 0


async def test_crash_mid_check_keeps_the_estimate_counted() -> None:
    async def boom(url):
        raise RuntimeError("network")

    budget = MemBudget()
    out = (await _gates(budget=budget, fetch=boom).check([_q()]))["q1"]
    assert out.reasons == ["factcheck_unchecked:error"]
    assert budget.rows == {1: budget.estimate_cents}


@pytest.mark.parametrize("reply", [None, "no json at all"])
async def test_failed_or_unreadable_call_is_settled_to_the_estimate_not_zero(
    reply,
) -> None:
    """OpenAI may bill a call that timed out or came back without usage; the
    cap must never under-count it as 0 (cost 0 is what the verifier returns)."""
    budget = MemBudget()
    gate = _gates(ReplyVerifier(reply, reply, cost=0.0), budget)
    out = (await gate.check([_q()]))["q1"]
    assert not out.passed
    assert budget.rows == {1: budget.estimate_cents}
    assert gate.cost_cents == budget.estimate_cents


async def test_passing_call_with_missing_usage_is_still_counted_at_the_estimate() -> (
    None
):
    budget = MemBudget()
    out = (await _gates(ReplyVerifier(_reply(), cost=0.0), budget).check([_q()]))["q1"]
    assert out.passed and budget.rows == {1: budget.estimate_cents}


async def test_measured_cost_above_the_estimate_is_kept() -> None:
    budget = MemBudget()
    await _gates(ReplyVerifier(_reply(), cost=25.0), budget).check([_q()])
    assert budget.rows == {1: 25.0}


async def test_language_gate_runs_in_batches_of_ten_and_a_failed_batch_only_hits_its_rows() -> (
    None
):
    """The eval validated batches of 10; one bad batch must not make all
    sk/cs rows unchecked."""

    class Flaky:
        def __init__(self) -> None:
            self.sizes: list[int] = []

        async def check(self, rows):
            self.sizes.append(len(rows))
            if len(self.sizes) == 2:
                raise RuntimeError("model down")
            return [LanguageVerdict(PASS) for _ in rows]

    flaky = Flaky()
    qs = [_q(f"q{i}", language="sk") for i in range(23)]
    outs = await _gates(ReplyVerifier(*[_reply()] * 13), language=flaky).check(qs)
    assert flaky.sizes == [10, 10, 3]
    held = {k for k, o in outs.items() if o.reasons == ["language_unchecked"]}
    assert held == {f"q{i}" for i in range(10, 20)}
    assert all(outs[f"q{i}"].passed for i in [*range(10), 20, 21, 22])


@pytest.mark.parametrize("url", ["http://[::1", "https://[bad/page"])
async def test_unparsable_source_url_holds_the_row_and_the_batch_continues(url) -> None:
    """urlsplit raises ValueError on these; one bad URL must not abort the import."""
    verifier = ReplyVerifier(_reply())
    outs = await _gates(verifier).check([_q("bad", source_url=url), _q("good")])
    assert outs["bad"].reasons == ["source_banned:no_host"]
    assert outs["good"].passed and verifier.calls == 1


async def test_unparsable_replacement_source_holds() -> None:
    reply = _reply(replacement_source_url="http://[::1")
    out = (await _gates(ReplyVerifier(reply), fetch=_dead_fetch).check([_q()]))["q1"]
    assert not out.passed


def test_language_gate_model_is_pinned_against_the_naturalness_role(
    monkeypatch,
) -> None:
    """The verdict decides approval: LLM_ROLE_NATURALNESS must not swap the
    evaluated model. The gateway (session = free) is not pinned."""
    from quiz_shared.llm import factory

    monkeypatch.setattr(factory, "NATURALNESS", "some-other-model")
    gate = gates.PinnedLanguageGate()
    assert gate.model == "claude-opus-5-5" == gates.PINNED_LANGUAGE_MODEL
    assert gates.QaGates(MemBudget())._language_gate.model == "claude-opus-5-5"


def test_fact_check_model_is_pinned_and_never_takes_the_session_route(
    monkeypatch,
) -> None:
    """#238 root cause: session runs mapped gpt-5-mini to session:sonnet
    (5/7 vs 7/7 recall). The gate's verifier ignores both the role override
    and the session gateway."""
    from quiz_shared.llm import factory

    monkeypatch.setattr(factory, "resolve_model", lambda m: "session:sonnet")
    assert (
        FactVerifier("gpt-5-mini")._session_model() == "session:sonnet"
    )  # the old hole
    pinned = gates.PinnedFactVerifier()
    assert pinned._model == "gpt-5.6-luna"
    assert pinned._session_model() is None


# --- The regression set through the wired gates --------------------------------
#
# The step 1-4 regression set (tests/fixtures/qa_gates_238) proves each gate
# catches its cases in isolation. Here every case some gate catches offline
# goes through the real QaGates (real pass rules, real source-quality list,
# real language `combine`), with the model replies replayed from the eval: none
# of them may come out approved. Approval-hash-only cases are F5's (database).

_PIPELINE_GATES = ("source_quality", "fact_check", "confidence", "language")


def _caught_offline(case: dict) -> bool:
    q = case["question"]
    return any(reg.BUILT_GATES[g](q) for g in _PIPELINE_GATES if g in case["gates"])


_CAUGHT = [
    c
    for c in reg.CASES
    if c["kind"] != "control"
    and c["case"] not in reg.STEP3_MISSED_CASES
    and _caught_offline(c)
]


class ReplayLanguage:
    async def check(self, rows):
        return [combine(r, reg.MODEL_FINDINGS.get(r["id"][:8])) for r in rows]


def test_pipeline_regression_set_is_not_empty() -> None:
    assert len(_CAUGHT) >= 30  # 18 defects + 32 holds, minus misses / F5-only


@pytest.mark.parametrize("case", _CAUGHT, ids=lambda c: f"{c['kind']}-{c['case']}")
async def test_caught_regression_case_never_reaches_approved(case: dict) -> None:
    raw = case["question"]
    rec = reg.REPLAY.get(raw["id"])
    reply = None if rec is None else "replayed\n" + json.dumps(rec["data"])
    status, _, reason = (rec["source_status"] if rec else "ok").partition(":")

    async def fetch(url):
        return FetchedSource(url, status, reason=reason, text="(replayed source)")

    # The fixtures keep only what players see; fill the catalogue fields.
    q = Question.model_validate(
        {"topic": "t", "category": "general", "difficulty": "medium", **raw}
    )
    g = gates.QaGates(
        MemBudget(),
        fetch=fetch,
        verifier=ReplyVerifier(reply),
        language_gate=ReplayLanguage(),
        clock=lambda: CLOCK,
    )
    out = (await g.check([q]))[q.id]
    assert not out.passed, f"{case['case']}: {case['finding']}"
