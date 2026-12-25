"""#238 — question QA gates, step 4: the sk/cs language gate over all fields.

Why it matters: prod approved sk/cs questions whose explanation or answer had
grammar errors, because the #211 check read the stem only. The gate must read
every field a player hears, never let an unanswered model call pass, and the
deterministic hygiene must catch what needs no model.
"""

from __future__ import annotations

import asyncio
import json

import pytest
from app.generation import language_gate, text_hygiene
from app.generation.language_gate import FAIL, PASS, UNCHECKED, LanguageGate, combine


def _row(**kw) -> dict:
    row = {
        "language": "sk",
        "question": "Ktorá rieka preteká Bratislavou?",
        "correct_answer": "Dunaj",
        "possible_answers": None,
        "explanation": "Dunaj tečie cez štyri hlavné mestá.",
    }
    return {**row, **kw}


class _Fake:
    def __init__(self, text):
        self.text, self.prompts = text, []

    async def ainvoke(self, prompt):
        self.prompts.append(prompt)
        if isinstance(self.text, Exception):
            raise self.text
        return self.text


@pytest.fixture
def gate(monkeypatch):
    monkeypatch.setattr(language_gate.llm_factory, "chat_available", lambda m: True)
    monkeypatch.setattr(language_gate.llm_factory, "message_text", lambda r: r)

    def make(text):
        g = LanguageGate()
        g._client = _Fake(text)
        return g

    return make


def test_model_is_the_configured_naturalness_model():
    """No model swap without the founder: the gate runs exactly NATURALNESS."""
    assert LanguageGate().model == language_gate.llm_factory.NATURALNESS


def test_prompt_shows_every_player_visible_field(gate):
    """The #211 hole was a stem-only prompt; options and explanation must be in it."""
    g = gate('{"checks": [{"index": 1, "ok": true, "problems": []}]}')
    row = _row(possible_answers={"a": "Dunaj", "b": "Váh"}, correct_answer="a")
    asyncio.run(g.check([row]))
    prompt = g._client.prompts[0]
    for text in ("Ktorá rieka", "answer: Dunaj", "option b: Váh", "štyri hlavné mestá"):
        assert text in prompt


def test_explanation_error_fails_the_question(gate):
    reply = {
        "checks": [
            {
                "index": 1,
                "ok": False,
                "problems": [
                    {
                        "field": "explanation",
                        "kind": "grammar",
                        "quote": "dobrým dôvodom",
                    }
                ],
            }
        ]
    }
    [verdict] = asyncio.run(gate(json.dumps(reply)).check([_row()]))
    assert verdict.status == FAIL and "dobrým dôvodom" in verdict.findings[0]


@pytest.mark.parametrize(
    "reply",
    [
        RuntimeError("down"),
        "not json",
        '{"checks": []}',
        '{"checks": [{"index": 1, "ok": false, "problems": []}]}',
    ],
)
def test_no_usable_model_verdict_is_unchecked_never_pass(gate, reply):
    """An approval rule must hold a row the model did not judge."""
    [verdict] = asyncio.run(gate(reply).check([_row()]))
    assert verdict.status == UNCHECKED and not verdict.passed


def test_clean_reply_passes_and_english_rows_cost_no_call(gate):
    g = gate('{"checks": [{"index": 1, "ok": true, "problems": []}]}')
    verdicts = asyncio.run(g.check([_row(language="en"), _row()]))
    assert [v.status for v in verdicts] == [PASS, PASS]
    assert "[en]" not in g._client.prompts[0]


def test_hygiene_fails_even_when_model_says_ok():
    """prod 300aafa6: a leftover fragment the model may miss is caught by rule."""
    row = _row(explanation="Auto nemusí do centra. ďalej MHD")
    verdict = combine(row, [])
    assert verdict.status == FAIL and "ďalej MHD" in verdict.findings[0]


@pytest.mark.parametrize(
    "question,answer,flagged",
    [
        ("Zemiaky zmenia chuť. Aké budú?", "sladkými", True),  # prod d4d813af
        ("Preteká cez viac miest. Cez koľko?", "štyrmi", True),  # prod 35b0ccf3
        ("Ako sa bociany dorozumievajú?", "klepotaním zobákom", False),
        ("S kým sa stretol?", "s priateľmi", False),
        ("Akými farbami kreslil?", "modrými", False),
    ],
)
def test_answer_case_must_fit_the_question(question, answer, flagged):
    found = text_hygiene.case_agreement_findings(
        _row(question=question, correct_answer=answer)
    )
    assert bool(found) is flagged


@pytest.mark.parametrize(
    "text,flagged",
    [
        ("Dunaj tečie cez štyri mestá.", False),
        ("Volá sa „Dunaj“.", False),
        ("Dunaj tečie cez štyri mestá", True),
        ("Dunaj  tečie cez mestá.", True),
        ("Dunaj tečie , cez mestá.", True),
    ],
)
def test_spacing_and_unfinished_sentences(text, flagged):
    assert bool(text_hygiene.hygiene_findings(_row(explanation=text))) is flagged


def test_hygiene_skips_other_languages():
    assert (
        text_hygiene.hygiene_findings(_row(language="en", explanation="no stop")) == []
    )


def test_translation_must_keep_numbers_years_and_units():
    english = _row(
        language="en",
        question="In 1815 the volcano cooled Earth by 0.5 °C. Why?",
        explanation="It erupted in the 1810s and threw 150 km3 of ash.",
    )
    good = _row(
        question="V roku 1815 sopka ochladila Zem o 0,5 °C. Prečo?",
        explanation="Vybuchla v 10. rokoch a vyvrhla 150 km3 popola.",
    )
    bad = _row(
        question="V roku 1816 sopka ochladila Zem o 0,5 stupňa. Prečo?",
        explanation="Vybuchla v 10. rokoch a vyvrhla 150 km3 popola.",
    )
    assert text_hygiene.translation_parity_findings(english, good) == []
    found = text_hygiene.translation_parity_findings(english, bad)
    assert "translation lacks the number 1815" in found
    assert "translation lacks the unit °C" in found


def test_translation_parity_fails_the_verdict():
    english = _row(language="en", question="Founded in 1889?", explanation="Yes.")
    verdict = combine(
        _row(question="Založená v roku 1898?", explanation="Áno."), [], english
    )
    assert verdict.status == FAIL
