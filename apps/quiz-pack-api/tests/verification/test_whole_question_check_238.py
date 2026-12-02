"""#238 — question QA gates, step 3: whole-question fact-check rules.

The model only labels claims; the pass rules live in code so they cannot
drift with a prompt. Each test pins one rule from the plan (F1/F3) with the
real defect that motivated it:

- a false premise in the stem fails even when the answer is right (Star Wars);
- a checkable claim that no source carries fails (explanations read aloud);
- framing/colour only fails when contradicted (main FActScore false-alarm
  source: claims the page simply does not mention);
- an explanation that contradicts its own excerpt fails (elephant 40,000 vs 150,000);
- below the confidence bar holds instead of passing (P3: "ok" at 0.7 passed);
- an unavailable source is not a failure, and a model-proposed replacement
  never approves itself;
- a failed call holds (fail-closed), never passes.
"""

from __future__ import annotations

import json

import pytest
from app.verification import whole_question_check as wq
from app.verification.fact_verifier import FactVerifier
from app.verification.source_fetch import FetchedSource

OK_SRC = FetchedSource("https://en.wikipedia.org/wiki/X", "ok", text="Elephants have about 150,000 muscle units in the trunk.")
GONE_SRC = FetchedSource("https://example.org/x", "unavailable", reason="http_403")
QUESTION = {
    "question": "How many muscle units are in an elephant's trunk?",
    "correct_answer": "About 150,000",
    "explanation": "The trunk has about 40,000 muscle units.",
    "source_url": OK_SRC.url,
    "source_excerpt": "Elephants have about 150,000 muscle units in the trunk.",
    "language": "en",
}


def _claim(field="explanation", kind="checkable", status="supported"):
    return {"field": field, "claim": f"{field} {status}", "kind": kind, "status": status}


def _data(claims, conf=0.95, consistency="consistent", answer_ok=True, replacement=None):
    return {"claims": claims, "confidence": conf, "explanation_vs_excerpt": consistency,
            "answer_correct": answer_ok, "replacement_source_url": replacement}


def test_false_premise_fails_even_with_right_answer():
    data = _data([_claim("question", status="contradicted"), _claim("answer")])
    res = wq.apply_rules(data, OK_SRC)
    assert res.verdict == wq.FAIL
    assert "false premise" in res.findings[0]


@pytest.mark.parametrize("status", ["unsupported", "contradicted"])
def test_checkable_claim_must_be_supported(status):
    assert wq.apply_rules(_data([_claim(status=status)]), OK_SRC).verdict == wq.FAIL


def test_framing_fails_only_when_contradicted():
    assert wq.apply_rules(_data([_claim(kind="framing", status="unsupported")]), OK_SRC).verdict == wq.PASS
    assert wq.apply_rules(_data([_claim(kind="framing", status="contradicted")]), OK_SRC).verdict == wq.FAIL


def test_explanation_contradicting_own_excerpt_fails():
    res = wq.apply_rules(_data([_claim()], consistency="contradicts"), OK_SRC)
    assert res.verdict == wq.FAIL and "source_excerpt" in res.findings[0]


def test_wrong_answer_fails():
    assert wq.apply_rules(_data([_claim()], answer_ok=False), OK_SRC).verdict == wq.FAIL


def test_below_confidence_bar_holds_not_passes():
    res = wq.apply_rules(_data([_claim()], conf=0.7), OK_SRC, bar=0.9)
    assert res.verdict == wq.HOLD and "below bar" in res.hold_reasons[0]
    assert wq.apply_rules(_data([_claim()], conf=0.9), OK_SRC, bar=0.9).verdict == wq.PASS


def test_unavailable_source_holds_with_replacement_for_founder():
    res = wq.apply_rules(_data([_claim()], replacement="https://www.britannica.com/x"), GONE_SRC)
    assert res.verdict == wq.HOLD  # never a self-approved pass
    assert res.replacement_source_url == "https://www.britannica.com/x"
    assert "founder" in res.hold_reasons[0]
    assert "no verifiable source" in wq.apply_rules(_data([_claim()]), GONE_SRC).hold_reasons[0]


def test_unavailable_source_with_false_claim_still_fails():
    assert wq.apply_rules(_data([_claim(status="contradicted")]), GONE_SRC).verdict == wq.FAIL


class _FakeVerifier(FactVerifier):
    def __init__(self, reply):
        super().__init__(model="gpt-5-mini")
        self._client = object()
        self.reply, self.prompts = reply, []

    async def _call(self, prompt, max_output_tokens=0):
        self.prompts.append(prompt)
        return self.reply, 2.5


async def test_prompt_carries_every_player_field_and_source_text():
    reply = "reasoning...\n" + json.dumps(_data([_claim()], consistency="contradicts"))
    v = _FakeVerifier(reply)
    res = await wq.check_whole_question(QUESTION, OK_SRC, v)
    prompt = v.prompts[0]
    for text in (QUESTION["question"], QUESTION["correct_answer"], QUESTION["explanation"], OK_SRC.text):
        assert text in prompt
    assert res.verdict == wq.FAIL and res.cost_cents == 2.5 and res.excerpt_found is True


@pytest.mark.parametrize("reply", [None, "no json here"])
async def test_failed_call_holds_fail_closed(reply):
    res = await wq.check_whole_question(QUESTION, OK_SRC, _FakeVerifier(reply))
    assert res.verdict == wq.HOLD and not res.claims


def test_long_source_keeps_relevant_paragraphs():
    text = "\n".join(["filler paragraph about nothing"] * 2000 + ["elephant trunk muscle units 150,000"])
    kept = wq._relevant_text(text, QUESTION, limit=500)
    assert "150,000" in kept and len(kept) <= 500


def test_options_rendered_for_mcq():
    assert wq._options_text({"a": "X", "b": "Y"}) == "a) X; b) Y"
    assert "open answer" in wq._options_text(None)

