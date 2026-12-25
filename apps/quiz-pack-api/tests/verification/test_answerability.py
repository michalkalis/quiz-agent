"""#135 D10 — round-trip answerability checker.

The checker is the early gate against unclear/ambiguous/dead-end questions:
a cheap model answers blind, and a miss (or the model's own unclear flag)
drops the question before it pays for verification and judging. These tests
pin the three behaviours the pipeline relies on: (1) the fail-safe — a dead
or unparseable checker KEEPS the question; (2) the comparison semantics —
lenient for text (paraphrase/containment), option-identity for MCQ, and
signal-only for open shapes; (3) the drop reasons the stage logs.
"""

from __future__ import annotations

from typing import Any, Optional

import pytest

from app.verification.answerability import (
    AnswerabilityChecker,
    _mcq_answers_match,
    _text_answers_match,
)
from quiz_shared.models.question import GenerationProvenance, Question


def _question(**overrides: Any) -> Question:
    base: dict[str, Any] = dict(
        id="q_1",
        question="Which spice was traded for Manhattan?",
        correct_answer="Nutmeg",
        topic="General",
        category="general",
        difficulty="medium",
    )
    base.update(overrides)
    return Question(**base)


def _checker_returning(raw: Optional[str]) -> AnswerabilityChecker:
    checker = AnswerabilityChecker(model="stub-model")

    async def _complete(prompt: str) -> Optional[str]:
        checker.last_prompt = prompt  # type: ignore[attr-defined]
        return raw

    checker._complete = _complete  # type: ignore[method-assign]
    return checker


# --- comparison semantics -----------------------------------------------------


def test_text_match_tolerates_articles_case_and_containment() -> None:
    assert _text_answers_match("the nutmeg", ["Nutmeg"])
    assert _text_answers_match("Nutmeg (a spice)", ["nutmeg"])
    assert not _text_answers_match("Cinnamon", ["Nutmeg"])


def test_text_match_accepts_token_overlap_paraphrase() -> None:
    # Model paraphrases a multi-word answer — enough content-token overlap
    # must pass, or every phrased-differently correct answer becomes a drop.
    assert _text_answers_match(
        "the International Space Station", ["International Space Station (ISS)"]
    )


def test_mcq_match_resolves_letter_and_text_picks() -> None:
    options = {"a": "Nearest landmass", "b": "International Space Station"}
    correct = "International Space Station"
    assert _mcq_answers_match("b", options, correct)
    assert _mcq_answers_match("International Space Station", options, correct)
    assert not _mcq_answers_match("a", options, correct)


# --- checker verdicts ---------------------------------------------------------


@pytest.mark.asyncio
async def test_checker_fail_safe_keeps_question_when_call_or_parse_fails() -> None:
    # Dead call, non-JSON, JSON of a different shape (a hermetic-test mock's
    # canned payload), or an empty answer without an explicit gave_up — all
    # mean "no verdict", never "failed verdict".
    for raw in (
        None,
        "no json here",
        '{"questions": [{"question": "canned mock"}]}',
        '{"answer": "", "gave_up": false, "issue": null}',
    ):
        result = await _checker_returning(raw).check(_question())
        assert result.passed is True, raw
        assert result.reason == "check_unavailable"


@pytest.mark.asyncio
async def test_checker_passes_on_correct_blind_answer() -> None:
    checker = _checker_returning('{"answer": "nutmeg", "gave_up": false, "issue": null}')
    result = await checker.check(_question())
    assert result.passed is True


@pytest.mark.asyncio
async def test_checker_drops_on_wrong_answer_gave_up_and_unclear_flag() -> None:
    cases = [
        ('{"answer": "cinnamon", "gave_up": false, "issue": null}', "wrong_answer"),
        ('{"answer": "", "gave_up": true, "issue": null}', "unanswerable"),
        ('{"answer": "nutmeg", "gave_up": false, "issue": "ambiguous"}', "flagged_ambiguous"),
    ]
    for raw, expected_reason in cases:
        result = await _checker_returning(raw).check(_question())
        assert result.passed is False, raw
        assert result.reason == expected_reason


@pytest.mark.asyncio
async def test_checker_renders_mcq_options_into_the_blind_prompt() -> None:
    checker = _checker_returning('{"answer": "b", "gave_up": false, "issue": null}')
    q = _question(
        type="text_multichoice",
        possible_answers={"a": "Nearest landmass", "b": "International Space Station"},
        correct_answer="International Space Station",
    )
    result = await checker.check(q)
    assert result.passed is True
    assert "OPTIONS: a) Nearest landmass | b) International Space Station" in (
        checker.last_prompt  # type: ignore[attr-defined]
    )


@pytest.mark.asyncio
async def test_open_shape_ignores_answer_mismatch_but_honours_flags() -> None:
    # Sentence answers can't be fuzzy-matched; only the model's own signals
    # count for open shapes.
    open_q = _question(
        question="Why do mountain climbers wear dark sunglasses on grey days?",
        correct_answer="Snow reflects UV light strongly even under clouds",
        generation_metadata=GenerationProvenance(reasoning_pattern="open_question"),
    )
    mismatch = _checker_returning(
        '{"answer": "something entirely different", "gave_up": false, "issue": null}'
    )
    assert (await mismatch.check(open_q)).passed is True

    flagged = _checker_returning(
        '{"answer": "glare", "gave_up": false, "issue": "unclear"}'
    )
    result = await flagged.check(open_q)
    assert result.passed is False
    assert result.reason == "flagged_unclear"


@pytest.mark.asyncio
async def test_slovak_answer_with_another_ending_is_not_a_miss() -> None:
    """#192 trial run: the blind model answered "Čachtická hrad" for
    "Čachtický hrad" and the question was dropped as unanswerable. Slovak and
    Czech inflect word endings, so a right answer in another form must pass —
    otherwise native packs lose good questions and pay for extra top-ups."""
    question = _question(
        question="Na ktorom hrade zomrela v roku 1614 Alžbeta Báthoryová?",
        correct_answer="Čachtický hrad",
        language="sk",
    )
    checker = _checker_returning('{"answer": "Čachtická Hrad", "gave_up": false, "issue": null}')
    assert (await checker.check(question)).passed is True

    # Still strict: a different castle shares only the generic word.
    checker = _checker_returning('{"answer": "Oravský hrad", "gave_up": false, "issue": null}')
    assert (await checker.check(question)).passed is False


def test_apostrophe_spelling_is_not_a_miss() -> None:
    """2026-11-06 eval: "April Fools' Day" was dropped against "April Fool's
    Day" because the apostrophe split "fool s". A right answer spelled with
    the apostrophe elsewhere must pass, or good questions cost extra top-ups."""
    assert _text_answers_match("April Fools' Day (1 April)", ["April Fool's Day"])
    assert not _text_answers_match("Halloween", ["April Fool's Day"])


@pytest.mark.asyncio
async def test_slovak_short_words_in_a_longer_answer_still_match() -> None:
    """2026-11-06 eval: "Pretože bol už mŕtvy" was dropped against "Bol mŕtvy":
    the 3-letter word "bol" never met the 4-letter stem bar even though it is
    the identical word. A right answer said in a full sentence must pass."""
    question = _question(
        question="Prečo sa Formosus na súde nemohol brániť?",
        correct_answer="Bol mŕtvy",
        language="sk",
    )
    checker = _checker_returning(
        '{"answer": "Pretože bol už mŕtvy (exhumovaná mŕtvola).", "gave_up": false, "issue": null}'
    )
    assert (await checker.check(question)).passed is True

    # Still strict: one shared short word alone is not the answer.
    checker = _checker_returning('{"answer": "Bol chorý", "gave_up": false, "issue": null}')
    assert (await checker.check(question)).passed is False


def test_default_check_model_is_the_evaluated_one(monkeypatch: pytest.MonkeyPatch) -> None:
    """#228.3: the founder approved Gemini 4 Argon for this check on eval data;
    the shared flash-class ANSWERABILITY role must not silently come back."""
    monkeypatch.delenv("ANSWERABILITY_MODEL", raising=False)
    assert AnswerabilityChecker()._model == "google/gemini-4-argon"
    monkeypatch.setenv("ANSWERABILITY_MODEL", "deepseek-v4-flash")
    assert AnswerabilityChecker()._model == "deepseek-v4-flash"


@pytest.mark.asyncio
async def test_english_answers_get_no_stem_tolerance() -> None:
    """Prefix matching is only safe for inflected languages; in English it would
    let "Marseille" pass for "Mars landing site" style near-misses."""
    question = _question(correct_answer="Mars rover")
    checker = _checker_returning('{"answer": "Marseille rovers", "gave_up": false, "issue": null}')
    assert (await checker.check(question)).passed is False


# --- #201 casual-player leniency ---------------------------------------------


@pytest.mark.asyncio
async def test_casual_gate_skips_text_miss_for_covered_category(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A pre-cutoff blind model cannot know a fair 2026 fact; with the #201
    check covering entertainment, a text miss is no longer a drop."""
    monkeypatch.setenv("CASUAL_PLAYER_GATE", "shadow")
    checker = _checker_returning('{"answer": "cinnamon", "gave_up": false, "issue": null}')

    result = await checker.check(_question(category="entertainment"))

    assert result.passed


@pytest.mark.asyncio
async def test_casual_gate_keeps_mcq_mismatch_drop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The MCQ mismatch drop is the second-defensible-option guard — it must
    survive the leniency, or the 3-option MCQs #201 adds go unguarded."""
    monkeypatch.setenv("CASUAL_PLAYER_GATE", "1")
    checker = _checker_returning('{"answer": "b", "gave_up": false, "issue": null}')

    result = await checker.check(
        _question(
            category="entertainment",
            possible_answers={"a": "Nutmeg", "b": "Cinnamon", "c": "Pepper"},
        )
    )

    assert not result.passed
    assert result.reason == "wrong_answer"


@pytest.mark.asyncio
async def test_casual_gate_off_keeps_text_miss_drop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("CASUAL_PLAYER_GATE", raising=False)
    checker = _checker_returning('{"answer": "cinnamon", "gave_up": false, "issue": null}')

    result = await checker.check(_question(category="entertainment"))

    assert result.reason == "wrong_answer"


# --- 2026-12-12: OpenRouter 402 on a low balance ------------------------------


@pytest.mark.asyncio
async def test_provider_error_caps_output_and_is_logged(monkeypatch, caplog) -> None:
    """Why: without an output cap OpenRouter reserves the model's full output
    limit per request, so parallel checks ran out of credit (402) and the
    questions shipped unchecked with no log line. The cap keeps the
    reservation small; the warning makes an unchecked question visible."""
    from quiz_shared.llm import factory as llm_factory

    seen: dict[str, Any] = {}

    class _Failing:
        async def ainvoke(self, prompt: str) -> Any:
            raise RuntimeError("402 in_flight_budget_exhausted")

    def _chat_model(model: str, **kwargs: Any) -> _Failing:
        seen.update(kwargs)
        return _Failing()

    monkeypatch.setattr(llm_factory, "chat_model", _chat_model)

    with caplog.at_level("WARNING", logger="app.verification.answerability"):
        result = await AnswerabilityChecker().check(_question())

    assert result.reason == "check_unavailable"
    assert 0 < seen["max_tokens"] <= 8192
    assert "in_flight_budget_exhausted" in caplog.text
