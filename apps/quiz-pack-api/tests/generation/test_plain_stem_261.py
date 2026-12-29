"""#261 — plain, direct questions (``GEN_PLAIN_STEM``, on by default).

Why this test exists
--------------------
Testers found questions overcomplicated: a story or fun fact in front of the
actual question (founder 2026-12-13, "the simpler the question, the better").
The founder made it the rule for every NEW question in every language, and on
2026-12-29 tightened it: ask directly, no decoration, nothing untrue; context
only when the question needs it, never for variety. So the tests pin:

- DEFAULT (unset) = ON: the rule block is the LAST section of the direct,
  fact-first, entertainment and MCQ prompts (last so it outranks the
  reveal/footholds wording above it); the open puzzle slice and kids prompt
  keep their own shape; the weekly job pins it on.
- ``GEN_PLAIN_STEM=0`` is a real off-switch: every prompt path renders
  exactly what it rendered before #261 and no stem is dropped for its length.
- The guard: one sentence ≤ 18 words or a short context + question (two
  sentences ≤ 22 words); a story-first stem is dropped in any language, and
  the context form stays a minority of each batch.
"""

from __future__ import annotations

import random
import uuid
from pathlib import Path
from typing import Any

import pytest
from app.corpus import fresh_pins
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
def test_default_on_appends_rule_last_and_off_switch_restores_baseline(
    gen, monkeypatch, label, kw, version
) -> None:
    # The founder made the plain rule the default for all new questions, so
    # an unset env must already carry it. The off-switch must give the
    # pre-#261 prompt to the byte: the only difference the switch may make is
    # the rule block appended at the very end. The later checked-claims rule
    # (#238, also on by default) is switched off here so that this test sees
    # the plain rule alone; test_checked_claims_238 pins the order of the two.
    monkeypatch.setenv("GEN_CHECKED_CLAIMS", "0")
    monkeypatch.delenv("GEN_PLAIN_STEM", raising=False)
    default, default_version, *_ = _build(gen, **kw)
    monkeypatch.setenv("GEN_PLAIN_STEM", "0")
    off, off_version, *_ = _build(gen, **kw)

    assert off_version == default_version == version
    assert "PLAIN QUESTION RULE" not in off
    assert default == off + _PLAIN_STEM_SECTION
    # It must tell the model to override the long-stem pressure above it,
    # keep the length caps, and allow context only out of need (founder
    # 2026-12-29): "for variety" is what let decorated questions in.
    assert "ONE sentence" in default and "18 words is the hard limit" in default
    assert "at most one in five" in default and "22 words" in default
    assert "No decoration" in default and "literally true" in default
    assert "Never for variety" in default
    assert "overrides the instructions above about reveals" in default


def test_flag_on_leaves_open_puzzles_and_kids_alone(gen, monkeypatch) -> None:
    # Lateral puzzles need their setup and kids have their own word caps;
    # the plain rule is for adult factual questions only.
    monkeypatch.delenv("GEN_PLAIN_STEM", raising=False)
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


def _words(n: int, word: str = "slovo") -> str:
    return " ".join([word] * n)


def test_guard_rejects_story_and_long_stems_accepts_plain_ones() -> None:
    # The live sk example testers complained about: a story sentence (date
    # dump included) + the question, 27 words — past the context cap.
    assert craft_guards.plain_stem_reason(_STORY_STEM) == "long_stem(2s,27w)"
    # One sentence but 19 words is still too long to land on one listen.
    nineteen = _words(18, "слово") + " питання?"
    assert craft_guards.stem_word_count(nineteen) == 19
    assert craft_guards.plain_stem_reason(nineteen) == "long_stem(19w)"
    assert craft_guards.plain_stem_reason(_words(17) + " otázka?") is None
    # A 12-word plain Ukrainian question passes; dashes are not words.
    assert craft_guards.stem_word_count(_PLAIN_UK_12) == 12
    assert craft_guards.plain_stem_reason(_PLAIN_UK_12) is None
    assert craft_guards.stem_word_count("Хто — автор «Кобзаря»?") == 3


def test_guard_allows_short_context_form_but_not_more() -> None:
    # The founder's "occasionally with a story": a short context sentence +
    # the question may run to 22 words; past that, or a third sentence, it is
    # the long story-first stem testers complained about again.
    # (A sentence goes on in lower case, so the second one starts capitalised.)
    ok = _words(10) + ". Ktorá " + _words(10) + " otázka?"
    assert craft_guards.stem_word_count(ok) == 22
    assert craft_guards.plain_stem_reason(ok) is None
    assert craft_guards.is_context_stem(ok)
    too_long = _words(11) + ". Ktorá " + _words(10) + " otázka?"
    assert craft_guards.plain_stem_reason(too_long) == "long_stem(2s,23w)"
    three = "Krátko. Ešte jedna veta. Ktorá speváčka to naspievala?"
    assert craft_guards.plain_stem_reason(three) == "long_stem(3s)"
    assert not craft_guards.is_context_stem(_PLAIN_UK_12)


def test_context_share_keeps_earliest_within_thirty_percent() -> None:
    # About one in five may carry a context; the guard tolerates up to 30 %
    # (at least one) so a single extra story does not cost a regeneration,
    # but a batch drifting back to story-first questions is cut.
    ids = [f"c{i}" for i in range(5)]
    assert craft_guards.context_stem_excess(ids, 10) == ["c3", "c4"]
    assert craft_guards.context_stem_excess(ids[:1], 2) == []
    assert craft_guards.context_stem_excess(ids[:2], 3) == ["c1"]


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
async def test_scoring_drops_story_stem_by_default_not_when_off(monkeypatch) -> None:
    # The drop sends the slot back to the top-up round, which regenerates it.
    monkeypatch.delenv("CRAFT_GUARDS_ENFORCE", raising=False)
    plain = "Ktorá speváčka naspievala pieseň Running Up That Hill?"
    questions = [_q(0, _STORY_STEM, True), _q(1, plain, True), _q(2, _STORY_STEM, False)]

    monkeypatch.setenv("GEN_PLAIN_STEM", "0")
    kept, info = await _score([q.model_copy() for q in questions])
    # Off-switch: the pre-#261 behaviour, nothing dropped for its length.
    assert kept == ["q_0", "q_1", "q_2"] and info["craft_dropped"] == 0

    monkeypatch.delenv("GEN_PLAIN_STEM", raising=False)
    kept, info = await _score([q.model_copy() for q in questions])
    # Default: only a stem written under the rule is held to it (q_2 came
    # from a prompt without the rule, e.g. the open puzzle slice).
    assert kept == ["q_1", "q_2"] and info["craft_dropped"] == 1


@pytest.mark.asyncio
async def test_scoring_drops_context_stems_past_the_batch_share(monkeypatch) -> None:
    # A batch drifting back to "context + question" for most items is the
    # overcomplicated style again; past the share, later ones are dropped and
    # regenerated. An unstamped (open/kids) question never counts.
    monkeypatch.delenv("CRAFT_GUARDS_ENFORCE", raising=False)
    monkeypatch.delenv("GEN_PLAIN_STEM", raising=False)
    context = "Táto pieseň sa vrátila do rebríčkov. Kto ju naspieval?"
    plain = "Ktorá speváčka naspievala pieseň Running Up That Hill?"
    questions = [
        _q(0, context, True),
        _q(1, plain, True),
        _q(2, context, True),
        _q(3, plain, True),
        _q(4, context, False),
    ]
    kept, info = await _score([q.model_copy() for q in questions])
    # 4 plain-rule stems → one context allowed; the second (q_2) goes.
    assert kept == ["q_0", "q_1", "q_3", "q_4"] and info["craft_dropped"] == 1


def test_prefilter_drops_long_stem_by_default_not_when_off(monkeypatch) -> None:
    # Kids/open candidates (unstamped) keep their own shape even with the
    # rule on: only stems written under it are held to it.
    candidates = [
        _q(0, _STORY_STEM, True),
        _q(1, _PLAIN_UK_12, True),
        _q(2, _STORY_STEM, False),
    ]
    monkeypatch.setenv("GEN_PLAIN_STEM", "0")
    viable, filtered = AdvancedQuestionGenerator._prefilter_craft_gates(candidates)
    assert filtered == 0 and len(viable) == 3
    monkeypatch.delenv("GEN_PLAIN_STEM", raising=False)
    viable, filtered = AdvancedQuestionGenerator._prefilter_craft_gates(candidates)
    assert filtered == 1 and [q.id for q in viable] == ["q_1", "q_2"]


def test_weekly_job_pins_the_plain_rule_on() -> None:
    # All new questions follow the rule, the weekly fresh job included; a
    # worker secret GEN_PLAIN_STEM=0 must not reach it.
    assert fresh_pins.ENV_PINS["GEN_PLAIN_STEM"] == "1"


@pytest.mark.parametrize("prompt_file", [
    "question_generation_direct_kids.md", "question_generation_kids.md", "question_shorten.md",
])
def test_kids_and_shortening_prompts_ask_directly_too(prompt_file) -> None:
    # Founder 2026-12-29: the rule holds for every question in the project. The
    # kids prompts never get the appended block and the shortener has its own
    # text, so each must carry the rule itself or decorated questions return
    # through that door.
    text = " ".join((Path(advanced_generator.__file__).parents[2] / "prompts" / prompt_file)
                    .read_text().split())
    assert "decoration" in text and "literally true" in text
