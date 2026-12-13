"""#261 — plain, direct questions behind ``GEN_PLAIN_STEM``.

Why this test exists
--------------------
Testers found questions overcomplicated: a story or fun fact in front of the
actual question (founder 2026-12-13, "the simpler the question, the better").
The fix ships behind a switch, and the live corpus quality must not move while
it is off (founder rule: question quality must not change without approval).
So the tests pin both halves:

- OFF: every prompt path renders exactly what it rendered before #261, and no
  stem is dropped for its length.
- ON: the rule block is the LAST section of the direct, fact-first,
  entertainment and MCQ prompts (last so it outranks the reveal/footholds
  wording above it), the open puzzle slice and kids prompt keep their own
  shape, and the deterministic guard drops a story-first stem in any language.
"""

from __future__ import annotations

import random
import uuid
from typing import Any

import pytest
from app.generation import advanced_generator
from app.generation.advanced_generator import (
    _PLAIN_STEM_SECTION,
    PLAIN_STEM_VERSION,
    AdvancedQuestionGenerator,
)
from app.orchestrator import OrderContext
from app.orchestrator.stages.scoring import ScoringStage
from app.scoring import craft_guards
from quiz_shared.models.question import GenerationProvenance, Question

_FACTS = [
    {
        "text": "Kate Bush recorded Running Up That Hill in 1985.",
        "source_url": "https://en.wikipedia.org/wiki/Running_Up_That_Hill",
        "source_name": "Wikipedia",
        "topic": "Music",
        "surprise_rating": 8.0,
    }
]

# (label, extra kwargs, expected prompt_version) — the paths session runs use.
_PATHS = [
    ("direct", {}, "direct_v1"),
    ("fact_first", {"source_facts": _FACTS}, "v3_fact_first"),
    (
        "entertainment",
        {"source_facts": _FACTS, "categories": ["entertainment"]},
        "v3_fact_first_entertainment",
    ),
    ("mcq", {"mcq_patterns": {"scale_surprise"}, "mcq_emphasis": True}, "direct_v1"),
]


@pytest.fixture(autouse=True)
def _stub_openai_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-used")


@pytest.fixture
def gen() -> AdvancedQuestionGenerator:
    return AdvancedQuestionGenerator(
        generation_model="gpt-4o", critique_model="gpt-4o-mini", prompt_version="direct_v1"
    )


def _build(gen: AdvancedQuestionGenerator, band: str | None = None, **kw: Any):
    args: dict[str, Any] = {
        "count": 5,
        "difficulty": "medium",
        "topics": ["music"],
        "categories": None,
        "question_type": "text",
        "excluded_topics": None,
        "avoid_questions": None,
        "user_bad_examples": None,
    }
    args.update(kw)
    # Examples are sampled per call; the same seed makes two renders comparable.
    random.seed(261)
    token = advanced_generator._ORDER_AUDIENCE.set(band)
    try:
        return gen._build_batch_prompt(**args)
    finally:
        advanced_generator._ORDER_AUDIENCE.reset(token)


@pytest.mark.parametrize("label,kw,version", _PATHS, ids=[p[0] for p in _PATHS])
def test_flag_off_prompt_unchanged_and_flag_on_appends_rule_last(
    gen, monkeypatch, label, kw, version
) -> None:
    # Off must be today's prompt to the byte: the only difference the switch
    # may make is the rule block appended at the very end.
    monkeypatch.delenv("GEN_PLAIN_STEM", raising=False)
    off, off_version, *_ = _build(gen, **kw)
    monkeypatch.setenv("GEN_PLAIN_STEM", "1")
    on, on_version, *_ = _build(gen, **kw)

    assert off_version == on_version == version
    assert "PLAIN QUESTION RULE" not in off
    assert on == off + _PLAIN_STEM_SECTION
    # It must tell the model to override the long-stem pressure above it.
    assert "ONE sentence" in on and "18 words is the hard limit" in on
    assert "overrides the instructions above about reveals" in on


def test_flag_on_leaves_open_puzzles_and_kids_alone(gen, monkeypatch) -> None:
    # Lateral puzzles need their setup and kids have their own word caps;
    # the plain rule is for adult factual questions only.
    monkeypatch.setenv("GEN_PLAIN_STEM", "1")
    kids, *_ = _build(gen, band="kids_7_9")
    assert "PLAIN QUESTION RULE" not in kids
    if gen.open_prompt_builder is not None:
        open_prompt, version, use_open, _ = _build(gen, open_shape=True)
        assert use_open and version == "open"
        assert "PLAIN QUESTION RULE" not in open_prompt


# --- the guard ----------------------------------------------------------------

_STORY_STEM = (
    "Štvrtá séria seriálu Stranger Things v roku 2022 vrátila na vrchol svetových "
    "rebríčkov pieseň Running Up That Hill z roku 1985. Ktorá britská speváčka ju "
    "pôvodne naspievala?"
)
_PLAIN_UK_12 = "Яка британська співачка записала пісню Running Up That Hill у 1985 році?"


def test_guard_rejects_story_and_long_stems_accepts_plain_ones() -> None:
    # The live sk example testers complained about: story sentence + question.
    assert craft_guards.plain_stem_reason(_STORY_STEM) == "long_stem(2s)"
    # One sentence but 19 words is still too long to land on one listen.
    nineteen = " ".join(["слово"] * 18) + " питання?"
    assert craft_guards.stem_word_count(nineteen) == 19
    assert craft_guards.plain_stem_reason(nineteen) == "long_stem(19w)"
    eighteen = " ".join(["slovo"] * 17) + " otázka?"
    assert craft_guards.plain_stem_reason(eighteen) is None
    # A 12-word plain Ukrainian question passes; dashes are not words.
    assert craft_guards.stem_word_count(_PLAIN_UK_12) == 12
    assert craft_guards.plain_stem_reason(_PLAIN_UK_12) is None
    assert craft_guards.stem_word_count("Хто — автор «Кобзаря»?") == 3


def _q(idx: int, text: str, plain: bool) -> Question:
    extra = {"plain_stem": PLAIN_STEM_VERSION} if plain else {}
    return Question(
        id=f"q_{idx}",
        question=text,
        correct_answer="Kate Bush",
        topic="Music",
        category="general",
        difficulty="medium",
        generation_metadata=GenerationProvenance(extra=extra),
    )


class _Sink:
    async def start_step(self, step: str, info: Any = None) -> int:
        return 0

    async def finish_step(self, step: str, event_id: int, info: Any = None) -> None:
        pass

    async def publish(self, event_id: int, step: str, progress: int, info: Any = None) -> None:
        pass


async def _score(questions: list[Question]) -> tuple[list[str], dict]:
    ctx = OrderContext(order_id=uuid.uuid4(), prompt="music", language="sk",
                       target_count=len(questions))
    ctx.questions = list(questions)
    result = await ScoringStage(None).run(ctx, sink=_Sink())  # type: ignore[arg-type]
    return [q.id for q in ctx.questions], result.info


@pytest.mark.asyncio
async def test_scoring_drops_story_stem_only_when_flag_on(monkeypatch) -> None:
    # The drop sends the slot back to the top-up round, which regenerates it.
    monkeypatch.delenv("CRAFT_GUARDS_ENFORCE", raising=False)
    plain = "Ktorá speváčka naspievala pieseň Running Up That Hill?"
    questions = [_q(0, _STORY_STEM, True), _q(1, plain, True), _q(2, _STORY_STEM, False)]

    monkeypatch.delenv("GEN_PLAIN_STEM", raising=False)
    kept, info = await _score([q.model_copy() for q in questions])
    # Off: the live corpus behaviour, nothing dropped for its length.
    assert kept == ["q_0", "q_1", "q_2"] and info["craft_dropped"] == 0

    monkeypatch.setenv("GEN_PLAIN_STEM", "1")
    kept, info = await _score([q.model_copy() for q in questions])
    # On: only a stem written under the rule is held to it (q_2 came from a
    # prompt without the rule, e.g. the open puzzle slice).
    assert kept == ["q_1", "q_2"] and info["craft_dropped"] == 1


def test_prefilter_drops_long_stem_only_when_flag_on(monkeypatch) -> None:
    candidates = [_q(0, _STORY_STEM, True), _q(1, _PLAIN_UK_12, True)]
    monkeypatch.delenv("GEN_PLAIN_STEM", raising=False)
    viable, filtered = AdvancedQuestionGenerator._prefilter_craft_gates(candidates)
    assert filtered == 0 and len(viable) == 2
    monkeypatch.setenv("GEN_PLAIN_STEM", "1")
    viable, filtered = AdvancedQuestionGenerator._prefilter_craft_gates(candidates)
    assert filtered == 1 and [q.id for q in viable] == ["q_1"]
