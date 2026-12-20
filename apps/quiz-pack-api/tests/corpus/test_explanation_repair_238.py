"""Explanation repair in gates-v2 (#238 — question QA gates).

WHY: the 2026-12 fact-check pulled 746 of 4,207 approved questions, 550 of
them for one claim in the explanation while the question and the answer were
right. Founder 2026-12-20: remove or rewrite the disputed sentence and check
again instead of losing the question. These tests pin the two sides of that:
a good question survives with a shorter, checked explanation, and the repair
can never be a way around the gate (a wrong answer or premise is still held,
a repaired text is approved only after the same checks read it, a failed
repair leaves the row exactly as it was, and callers that do not save the
row's text never get a repair).

Every model, page fetch and spend counter is faked: zero network, zero cost.
"""

from __future__ import annotations

import json

import pytest
from app.corpus import explanation_repair as repair
from app.corpus import qa_gates as gates
from app.generation.language_gate import FAIL

from tests.corpus.test_qa_gates_238 import (
    CLOCK,
    FixedLanguage,
    MemBudget,
    ReplyVerifier,
    _ok_fetch,
    _q,
    _reply,
)

ORIGINAL = "Jupiter turns once in under ten hours. It has spun this fast for exactly 4 billion years."
REPAIRED = "Jupiter turns once in under ten hours."
DISPUTED = "Jupiter has spun this fast for exactly 4 billion years"


def _fail(*fields: str, **extra) -> str:
    """A fact-check reply with one unsupported claim per named field."""
    claims = [
        {"field": f, "claim": DISPUTED, "kind": "checkable", "status": "unsupported"}
        for f in fields
    ]
    return json.dumps(
        {"claims": claims, "answer_correct": True, "confidence": 0.95, **extra}
    )


class FakeRepairer:
    """Returns a canned rewrite; records what it was asked to repair."""

    model = "fake-opus"

    def __init__(self, rewrite: str | None = REPAIRED) -> None:
        self._rewrite = rewrite
        self.asked: list[tuple[str, list[str]]] = []

    async def rewrite(self, row, findings):
        self.asked.append((row["explanation"], list(findings)))
        return self._rewrite


def _gates(
    verifier, repairer=None, language=None, budget=None, on=True
) -> gates.QaGates:
    return gates.QaGates(
        budget or MemBudget(),
        fetch=_ok_fetch,
        verifier=verifier,
        language_gate=language or FixedLanguage(),
        clock=lambda: CLOCK,
        repair_explanations=on,
        repairer=repairer,
    )


def _record(q) -> dict:
    return q.generation_metadata.extra[gates.GATES_KEY]


async def test_explanation_only_fail_is_repaired_rechecked_and_approved() -> None:
    verifier = ReplyVerifier(_fail("explanation"), _reply())
    repairer = FakeRepairer()
    g = _gates(verifier, repairer)
    q = _q(explanation=ORIGINAL)

    out = (await g.check([q]))["q1"]

    assert out.passed
    assert q.explanation == REPAIRED  # the text that gets saved and played
    # The approval rests on a fact-check that read the repaired text.
    assert verifier.calls == 2
    record = _record(q)
    assert record["verdict"] == "pass" and record["fact_check"]["verdict"] == "pass"
    # Nothing is lost: what was there, why it went, and the first verdict.
    note = record["explanation_repair"]
    assert note["status"] == "repaired" and note["original"] == ORIGINAL
    assert note["findings"] == [f"explanation claim unsupported: {DISPUTED}"]
    assert note["first_fact_check"]["verdict"] == "fail"
    assert repairer.asked == [(ORIGINAL, note["findings"])]
    assert g.repairs == {"tried": 1, "repaired": 1}


@pytest.mark.parametrize(
    "reply",
    [
        _fail("question"),  # false premise in the question
        _fail("explanation", "question"),  # explanation AND question
        _fail("answer"),
        _fail("options"),
        _fail("explanation", answer_correct=False),  # the answer itself is wrong
        _fail("explanation", explanation_vs_excerpt="contradicts"),
    ],
    ids=["question", "both", "answer", "options", "wrong_answer", "excerpt"],
)
async def test_a_fail_outside_the_explanation_is_never_repaired(reply: str) -> None:
    # The founder's line: an error in the question or the answer pulls the
    # question as before. A repair there would approve a wrong question.
    verifier = ReplyVerifier(reply)
    repairer = FakeRepairer()
    g = _gates(verifier, repairer)
    q = _q(explanation=ORIGINAL)

    out = (await g.check([q]))["q1"]

    assert not out.passed and out.reasons == ["factcheck_fail"]
    assert repairer.asked == [] and verifier.calls == 1
    assert q.explanation == ORIGINAL
    assert "explanation_repair" not in _record(q)


async def test_repair_that_fails_the_recheck_holds_the_row_with_its_original_text() -> (
    None
):
    # One attempt only: no loop of rewrites until something slips through.
    verifier = ReplyVerifier(_fail("explanation"), _fail("explanation"))
    repairer = FakeRepairer()
    g = _gates(verifier, repairer)
    q = _q(explanation=ORIGINAL)

    out = (await g.check([q]))["q1"]

    assert not out.passed and out.reasons == ["factcheck_fail"]
    assert q.explanation == ORIGINAL
    assert verifier.calls == 2 and len(repairer.asked) == 1
    record = _record(q)
    # The stored verdict still describes the text the row carries.
    assert record["fact_check"]["verdict"] == "fail"
    note = record["explanation_repair"]
    assert note["status"] == "recheck_failed" and note["attempt"] == REPAIRED
    assert note["recheck_reason"] == "factcheck_fail"
    assert g.repairs == {"tried": 1, "repaired": 0}


async def test_no_usable_rewrite_holds_without_a_second_paid_check() -> None:
    verifier = ReplyVerifier(_fail("explanation"))
    g = _gates(verifier, FakeRepairer(rewrite=None))
    q = _q(explanation=ORIGINAL)

    out = (await g.check([q]))["q1"]

    assert not out.passed and q.explanation == ORIGINAL
    assert verifier.calls == 1
    assert _record(q)["explanation_repair"]["status"] == "no_rewrite"


async def test_repaired_slovak_text_must_pass_the_language_gate_again() -> None:
    # A rewrite is new player-facing Slovak: the language gate read the old
    # sentence, so it has to read the new one before the row can be approved.
    class SecondCallFails(FixedLanguage):
        async def check(self, rows):
            verdicts = await super().check(rows)
            if len(self.seen) > 1:
                self.status = FAIL
                verdicts = await super().check(rows)
            return verdicts

    language = SecondCallFails()
    verifier = ReplyVerifier(_fail("explanation"), _reply())
    g = _gates(verifier, FakeRepairer(), language)
    q = _q(language="sk", explanation=ORIGINAL)

    out = (await g.check([q]))["q1"]

    assert not out.passed and q.explanation == ORIGINAL
    assert verifier.calls == 1  # no fact-check spent on text the language gate refused
    note = _record(q)["explanation_repair"]
    assert (
        note["status"] == "recheck_failed" and note["recheck_reason"] == "language_fail"
    )


async def test_recheck_outside_the_monthly_budget_holds_instead_of_approving() -> None:
    # Founder 2026-12-04: the budget may only ever hold a row back. Room for
    # the first check but not for the second must not approve the repair.
    budget = MemBudget(cap_cents=15.0, estimate_cents=10.0)
    verifier = ReplyVerifier(_fail("explanation"), _reply(), cost=10.0)
    g = _gates(verifier, FakeRepairer(), budget=budget)
    q = _q(explanation=ORIGINAL)

    out = (await g.check([q]))["q1"]

    assert not out.passed and q.explanation == ORIGINAL
    assert verifier.calls == 1


async def test_repair_is_off_unless_the_caller_asks_for_it() -> None:
    # The re-gate scripts approve the exact text they read from the database
    # and do not save a changed one; a silent repair there would approve a
    # text that nobody stored.
    verifier = ReplyVerifier(_fail("explanation"))
    g = _gates(verifier, on=False)
    q = _q(explanation=ORIGINAL)

    out = (await g.check([q]))["q1"]

    assert not out.passed and q.explanation == ORIGINAL
    assert verifier.calls == 1 and "explanation_repair" not in _record(q)


async def test_ukrainian_rows_are_not_repaired() -> None:
    # A Ukrainian explanation is read by the Ukrainian wording checks in the
    # importer, before the gates. Nothing here can read a rewritten one, so
    # it must not be approved through a repair.
    verifier = ReplyVerifier(_fail("explanation"))
    repairer = FakeRepairer()
    g = _gates(verifier, repairer)
    q = _q(language="uk", explanation=ORIGINAL)

    out = (await g.check([q]))["q1"]

    assert not out.passed and q.explanation == ORIGINAL
    assert repairer.asked == [] and verifier.calls == 1


async def test_repair_that_breaks_an_approval_guard_is_not_approved(
    monkeypatch,
) -> None:
    # The approval guards read the explanation as well (a record claim whose
    # year was the disputed part is left undated). They passed on the old
    # text; the repaired text must pass them again before any paid re-check.
    seen: list[str] = []

    def guard(q, *args, **kwargs):
        seen.append(q.explanation)
        return "undated_record(fastest)"

    monkeypatch.setattr(repair, "machine_approval_block_reason", guard)
    verifier = ReplyVerifier(_fail("explanation"), _reply())
    g = _gates(verifier, FakeRepairer())
    q = _q(explanation=ORIGINAL)

    out = (await g.check([q]))["q1"]

    assert seen == [REPAIRED]
    assert not out.passed and q.explanation == ORIGINAL
    assert verifier.calls == 1
    note = _record(q)["explanation_repair"]
    assert note["recheck_reason"] == "undated_record(fastest)"


# --- the rewrite itself -------------------------------------------------------


def _json(text: str) -> str:
    return "thinking...\n" + json.dumps({"explanation": text})


@pytest.mark.parametrize(
    "reply,expected",
    [
        (_json(REPAIRED), REPAIRED),
        (_json(""), None),  # nothing but the answer was left
        (_json(ORIGINAL), None),  # unchanged: the disputed claim is still there
        # Longer than the original: something was added, not removed.
        (_json(ORIGINAL + " It is also the largest planet."), None),
        ("no json here", None),
        ('{"explanation": 5}', None),
    ],
    ids=["shorter", "empty", "unchanged", "longer", "garbage", "not_text"],
)
def test_a_rewrite_may_only_remove(reply: str, expected: str | None) -> None:
    assert repair.parse(reply, ORIGINAL) == expected


def test_prompt_names_the_disputed_claims_and_forbids_new_facts() -> None:
    row = {
        "question": "Which planet spins fastest?",
        "correct_answer": "Jupiter",
        "language": "sk",
        "explanation": ORIGINAL,
    }
    prompt = repair.ExplanationRepairer.build_prompt(
        row, [f"explanation claim unsupported: {DISPUTED}"]
    )
    assert f"- {DISPUTED}" in prompt and ORIGINAL in prompt
    assert "LANGUAGE: sk" in prompt
    assert "Only remove" in prompt


async def test_repairer_without_a_model_route_gives_no_rewrite(monkeypatch) -> None:
    # No route (no login, no key) must hold the row, never raise into the import.
    monkeypatch.setattr(repair.llm_factory, "chat_available", lambda model: False)
    got = await repair.ExplanationRepairer().rewrite(
        {"explanation": ORIGINAL}, [f"explanation claim unsupported: {DISPUTED}"]
    )
    assert got is None
