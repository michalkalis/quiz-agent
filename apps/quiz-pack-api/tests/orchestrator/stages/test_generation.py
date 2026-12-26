"""Unit tests for GenerationStage (issue #36 task 2.5).

Why these scenarios:

- `test_post_processes_questions_with_order_metadata`: `prompt_seed` is
  what groups a regenerated pack on the same prompt — without it,
  downstream cross-pack analytics (D7) sees unrelated rows. `language`
  is what voice-quiz reads (apps/quiz-agent retrieval); a None here
  makes the question invisible to language-filtered queries.
- `test_marks_pipeline_fact_first_when_facts_present`: F8 source-quality
  enforcement (task 2.15) relies on provenance carrying through — the
  audit trail must record that SourcingStage fed Generation.
- `test_carries_source_url_and_excerpt_from_facts`: the e2e test in
  task 2.11 asserts every persisted Question has a non-null
  `source_url`. The generator may or may not populate it; the stage
  backfills from the Fact references so the F8 invariant holds even
  when the LLM forgets to attribute.
- `test_calls_generator_with_target_count_and_facts`: pins the wrap's
  contract with `AdvancedQuestionGenerator` — if the generator's
  constructor or `generate_questions` kwargs shift in a later PR,
  this test breaks loudly (R11 in the risk register).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional, Sequence

import pytest

from app.generation import inline_options
from app.generation.pattern_routing import MCQ_EMPHASIS_MARKER
from app.generation.expiry_classifier import (
    CONTENT_CLASS_TTL,
    Classification,
    ExpiryClassifier,
)
from app.generation.topicality_classifier import Topicality
from app.orchestrator import OrderContext
from app.orchestrator.stages.generation import GenerationStage, _compute_prompt_seed
from app.sourcing.models import Fact
from quiz_shared.models.question import GenerationProvenance, Question


class _RecordingSink:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, Any]] = []
        self._next_id = 0

    async def start_step(self, step: str, info: Any = None) -> int:
        eid = self._next_id
        self._next_id += 1
        self.events.append(("start", step, info))
        return eid

    async def finish_step(self, step: str, event_id: int, info: Any = None) -> None:
        self.events.append(("finish", step, info))

    async def publish(
        self, event_id: int, step: str, progress: int, info: Any = None
    ) -> None:
        self.events.append(("publish", step, info))


class _FakeGenerator:
    """Stand-in for `AdvancedQuestionGenerator`.

    `repairs_inline_options` mirrors the one thing `_finalize_questions` does
    that this stage depends on: it repairs inline-option stems and reports the
    counts into whatever `inline_options.collect()` block the caller opened.
    Tests that assert those counts must use it, otherwise they assert zeros
    against a generator that never repairs anything.
    """

    def __init__(
        self, questions: list[Question], repairs_inline_options: bool = False
    ) -> None:
        self._questions = questions
        self._repairs_inline_options = repairs_inline_options
        self.calls: list[dict[str, Any]] = []

    async def generate_questions(self, **kwargs: Any) -> list[Question]:
        self.calls.append(kwargs)
        if self._repairs_inline_options:
            inline_options.apply_to_questions(self._questions)
        return self._questions


def _stub_question(idx: int, **overrides: Any) -> Question:
    base: dict[str, Any] = dict(
        id=f"q_{idx}",
        question=f"stub question {idx}",
        correct_answer="answer",
        topic="General",
        category="general",
        difficulty="medium",
        # #153 round-2: attribution happens inside the generator, so stubs
        # arrive attributed by default — the stage now DROPS unattributed
        # factual questions instead of backfilling them. Tests exercising
        # the ungrounded path override with `source_url=None`.
        source_url=f"https://ex/stub{idx}",
    )
    base.update(overrides)
    return Question(**base)


def _make_ctx(
    target_count: int = 3,
    facts: list[Fact] | None = None,
    **kwargs: Any,
) -> OrderContext:
    ctx = OrderContext(
        order_id=uuid.uuid4(),
        prompt=kwargs.get("prompt", "famous capitals"),
        language=kwargs.get("language", "sk"),
        target_count=target_count,
        category=kwargs.get("category", "geography"),
        theme=kwargs.get("theme"),
    )
    if facts is not None:
        ctx.facts = facts
    return ctx


@pytest.mark.asyncio
async def test_post_processes_questions_with_order_metadata() -> None:
    # #153 round-2: attribution is the generator's job; stage-level stubs
    # must arrive attributed or the ungrounded-drop filter removes them.
    questions = [
        _stub_question(i, source_url=f"https://ex/{i}") for i in range(3)
    ]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    facts = [
        Fact(text=f"t{i}", source_url=f"https://ex/{i}", excerpt=f"e{i}")
        for i in range(3)
    ]
    ctx = _make_ctx(target_count=3, facts=facts)

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    expected_seed = _compute_prompt_seed(
        ctx.prompt, ctx.language, ctx.category, ctx.theme
    )
    assert len(ctx.questions) == 3
    assert all(q.prompt_seed == expected_seed for q in ctx.questions)
    assert all(q.language == "sk" for q in ctx.questions)


@pytest.mark.asyncio
async def test_marks_pipeline_fact_first_when_facts_present() -> None:
    questions = [
        _stub_question(i, source_url=f"https://ex/{i}") for i in range(2)
    ]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    facts = [Fact(text="paris is the capital", source_url="https://ex/1")]
    ctx = _make_ctx(target_count=2, facts=facts)

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert all(q.generation_metadata is not None for q in ctx.questions)
    assert all(
        q.generation_metadata.pipeline == "fact_first" for q in ctx.questions
    )


@pytest.mark.asyncio
async def test_preserves_existing_provenance_fields_when_marking_pipeline() -> None:
    """The pipeline=='fact_first' update must not clobber other provenance
    set by `AdvancedQuestionGenerator` (e.g. `model`, `critique_score`)."""
    pre = GenerationProvenance(
        model="gpt-4o", provider="openai", critique_score=8.5
    )
    questions = [
        _stub_question(
            0, generation_metadata=pre, source_url="https://ex/x"
        )
    ]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    ctx = _make_ctx(target_count=1, facts=[Fact(text="x", source_url="https://ex/x")])

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    meta = ctx.questions[0].generation_metadata
    assert meta.pipeline == "fact_first"
    assert meta.model == "gpt-4o"
    assert meta.critique_score == 8.5


@pytest.mark.asyncio
async def test_drops_unattributed_factual_question() -> None:
    """#153 round-2: the stage no longer backfills a missing ``source_url``
    from the pack's facts (the old "pack_fallback" stamped a sibling fact's
    URL onto invented questions — seed-153 q26 shipped a wrong-answer puzzle
    citing the Mariana Trench Wikipedia page). A factual question the
    generator could not attribute is dropped and counted, never decorated.
    """
    questions = [
        _stub_question(0, source_url="https://wiki/attributed"),
        _stub_question(1, source_url=None),  # ungrounded → dropped
    ]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    facts = [Fact(text="t", source_url="https://wiki/attributed", excerpt="e")]
    ctx = _make_ctx(target_count=2, facts=facts)

    result = await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert len(ctx.questions) == 1
    assert ctx.questions[0].source_url == "https://wiki/attributed"
    assert result.info["dropped_ungrounded"] == 1


@pytest.mark.asyncio
async def test_drops_fallback_marked_factual_question() -> None:
    """A question whose URL is only an ``unmatched_fallback`` stamp (the
    generator found no fact sharing ≥2 content words) carries a fake
    citation by construction — it must be dropped, not shipped."""
    marked = GenerationProvenance(
        extra={"source_attribution": "unmatched_fallback"}
    )
    questions = [
        _stub_question(
            0, source_url="https://sibling/fact", generation_metadata=marked
        )
    ]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    facts = [Fact(text="t", source_url="https://sibling/fact")]
    ctx = _make_ctx(target_count=1, facts=facts)

    with pytest.raises(ValueError, match="F8 violated"):
        # the only question in the batch is ungrounded → all-dropped guard
        await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_logical_puzzle_fallback_url_is_cleared_not_dropped() -> None:
    """A lateral puzzle is a legitimate invention (consistency-judged, F8
    exempt) — but a fallback-stamped URL on it is fake and must be cleared
    (seed-153 q29: an ice-riddle citing the Mariana Trench page)."""
    # #160: the marker comes from the generator's open branch (server-side),
    # not from the stage re-deriving it off the model's label.
    marked = GenerationProvenance(
        reasoning_pattern="lateral_thinking",
        pipeline="logical_puzzle",
        extra={"source_attribution": "unmatched_fallback"},
    )
    questions = [
        _stub_question(
            0,
            correct_answer="A block of ice",
            source_url="https://wiki/mariana_trench",
            source_excerpt="unrelated",
            generation_metadata=marked,
        ),
        _stub_question(1, source_url="https://ex/1"),
    ]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    facts = [Fact(text="t", source_url="https://ex/1")]
    ctx = _make_ctx(target_count=2, facts=facts)

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert len(ctx.questions) == 2
    puzzle = ctx.questions[0]
    assert puzzle.generation_metadata.pipeline == "logical_puzzle"
    assert puzzle.source_url is None
    assert puzzle.source_excerpt is None


@pytest.mark.asyncio
async def test_does_not_overwrite_question_supplied_source_url() -> None:
    """If the generator already attributed a source, the stage must not
    replace it — preserves whatever finer-grained linkage the prompt found."""
    questions = [
        _stub_question(
            0,
            source_url="https://generator/attributed",
            source_excerpt="from prompt",
        )
    ]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    facts = [Fact(text="t", source_url="https://fact/url", excerpt="from fact")]
    ctx = _make_ctx(target_count=1, facts=facts)

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert ctx.questions[0].source_url == "https://generator/attributed"
    assert ctx.questions[0].source_excerpt == "from prompt"


@pytest.mark.asyncio
async def test_normalises_non_uuid_question_ids() -> None:
    """AdvancedQuestionGenerator returns questions with `q_<hex>` ids (Phase 1
    legacy from `app/generation/storage.py`). PersistStage's `_coerce_uuid`
    refuses non-UUID strings on purpose, so the stage must replace those
    legacy ids with real UUIDs at the boundary — otherwise the e2e flow
    fails on the first persist call.
    """
    questions = [
        _stub_question(0, id="q_abc123def456", source_url="https://ex/1"),
        _stub_question(1, source_url="https://ex/1"),
    ]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    facts = [Fact(text="t", source_url="https://ex/1")]
    ctx = _make_ctx(target_count=2, facts=facts)

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    for q in ctx.questions:
        uuid.UUID(q.id)  # raises if not a valid UUID


@pytest.mark.asyncio
async def test_raises_when_no_question_has_source_url() -> None:
    """F8 (task 2.15) requires every persisted question to have `source_url`.

    #153 round-2: with backfill gone, a batch where no question can be
    attributed (e.g. no fact carries a URL) is dropped in full — and an
    all-dropped batch must still fail loudly so the pack never silently
    arrives empty at PersistStage.
    """
    questions = [_stub_question(i, source_url=None) for i in range(3)]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    facts = [Fact(text=f"t{i}") for i in range(5)]  # no source_url anywhere
    ctx = _make_ctx(target_count=3, facts=facts)

    with pytest.raises(ValueError, match="F8 violated"):
        await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_logical_puzzle_persists_without_source_url() -> None:
    """Issue #46 task 46.B4 — a pure lateral puzzle arrives from the open
    branch already tagged ``pipeline == "logical_puzzle"`` (#160: the stage
    no longer derives the marker from the model's label) and is exempted
    from F8: it is invented, has no web source, and ships with
    ``source_url = null`` (D4/D5). Without the exemption the F8 invariant
    would reject it for lacking attribution.
    """
    questions = [
        _stub_question(
            0,
            correct_answer="The candle",
            source_url=None,
            generation_metadata=GenerationProvenance(
                reasoning_pattern="lateral_thinking",
                pipeline="logical_puzzle",
            ),
        )
    ]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    ctx = _make_ctx(target_count=1, facts=[])  # no facts → no source_url backfill

    result = await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert len(ctx.questions) == 1
    q = ctx.questions[0]
    assert q.source_url is None
    assert q.generation_metadata.pipeline == "logical_puzzle"
    assert result.info["questions"] == 1


@pytest.mark.asyncio
async def test_factual_question_without_source_url_still_fails_f8() -> None:
    """Issue #46 task 46.B4 — the F8 relaxation is keyed strictly on the
    ``logical_puzzle`` marker. A factual question (any non-logical pattern)
    with no ``source_url`` must still fail loudly so the relaxation can never
    mask an unsourced fact (R3).
    """
    questions = [
        _stub_question(
            0,
            correct_answer="Paris",
            source_url=None,
            generation_metadata=GenerationProvenance(
                reasoning_pattern="fact_recall"
            ),
        )
    ]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    ctx = _make_ctx(target_count=1, facts=[])

    with pytest.raises(ValueError, match="F8 violated"):
        await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_open_fraction_routes_slice_through_open_pipeline() -> None:
    """Issue #46 task 46.B4c — the orchestrated path routes a fraction of
    ``target_count`` to the open slice. With ``open_fraction`` set, the stage
    passes a non-zero ``open_count`` to the generator and the returned
    open-shape question (carrying ``headline_answer``, tagged
    ``pipeline=logical_puzzle``) survives post-processing — including the F8
    relaxation — so the open contract reaches persistence.
    """
    questions = [
        _stub_question(
            0,
            correct_answer="The candle",
            headline_answer="The candle",
            source_url=None,
            generation_metadata=GenerationProvenance(
                reasoning_pattern="lateral_thinking",
                pipeline="logical_puzzle",
            ),
        )
    ]
    gen = _FakeGenerator(questions)
    # 4 * 0.5 = 2 → a deterministic, non-zero open slice.
    stage = GenerationStage(gen, open_fraction=0.5)  # type: ignore[arg-type]
    ctx = _make_ctx(target_count=4, facts=[])  # no facts → F8 must rely on the marker

    result = await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert gen.calls[0]["open_count"] == 2
    assert len(ctx.questions) == 1
    q = ctx.questions[0]
    assert q.headline_answer == "The candle"
    assert q.generation_metadata.pipeline == "logical_puzzle"
    assert q.source_url is None
    assert result.info["questions"] == 1


@pytest.mark.asyncio
async def test_default_open_fraction_gives_standard_order_an_open_slice() -> None:
    """Issue #72 P1.5 — at the default ~4% fraction, bare ``round`` dropped the
    open slice to zero on a standard 10-question order (round(10 * 0.04) == 0),
    leaving the open/lateral branch dead at the most common order size. The
    stage now floors the open count to 1 once the order is at least a standard
    pack, so a typical order always carries at least one open question."""
    gen = _FakeGenerator([_stub_question(0)])
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    ctx = _make_ctx(target_count=10, facts=[Fact(text="x", source_url="https://ex/x")])

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    # Was 0 before P1.5; the standard order must now route ≥1 open question.
    assert gen.calls[0]["open_count"] >= 1


@pytest.mark.asyncio
async def test_default_open_fraction_keeps_micro_orders_factual() -> None:
    """Issue #72 P1.5 — the floor only applies at or above a standard pack
    (``OPEN_SHAPE_MIN_ORDER``). Below it the ~4% fraction still rounds to zero,
    so a tiny order stays entirely factual rather than becoming a lateral
    puzzle — open is a ~4% minority shape, not the common case for short packs."""
    gen = _FakeGenerator([_stub_question(0)])
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    ctx = _make_ctx(target_count=5, facts=[Fact(text="x", source_url="https://ex/x")])

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert gen.calls[0]["open_count"] == 0  # 5 < OPEN_SHAPE_MIN_ORDER → round(0.2) == 0


@pytest.mark.asyncio
async def test_normalizes_then_drops_violating_answers() -> None:
    """Issue #46 task 46.A2 — post-generation **normalize-then-drop**.

    Supersedes the old drop-only behaviour (42.7). A verbose
    `correct_answer` with a clean short head before an unambiguous tail
    marker (em/en-dash, "because", "while", …) is *split*: the head stays
    in `correct_answer`, the tail moves to `explanation` so the context is
    preserved rather than thrown away (the audit found 96% of "bad"
    answers were short answers written verbosely). A question is dropped
    only when no recoverable short head exists. Counts surface via
    `StageResult.info` so SSE clients + the audit log see the activity.
    """
    questions = [
        _stub_question(0, correct_answer="Paris"),  # OK → keep untouched
        _stub_question(
            1,
            correct_answer="Selective Availability — switched off in 2000 by Clinton",
        ),  # GPS audit example: em-dash → normalize to head
        _stub_question(2, correct_answer="Jupiter"),  # OK → keep
        _stub_question(
            3,
            correct_answer="False because the wall is not actually visible from orbit",
        ),  # "because" tail → normalize to "False"
        _stub_question(4, correct_answer=["Mercury", "Venus"]),  # OK (list, short)
        _stub_question(
            5,
            correct_answer="A lush green landscape with flowing rivers, lakes and abundant grazing wildlife",
        ),  # Sahara audit example: comma-only, over cap, no head → DROP
    ]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    facts = [Fact(text="t", source_url="https://ex/1")]
    ctx = _make_ctx(target_count=6, facts=facts)

    result = await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    by_text = {q.question: q for q in ctx.questions}
    assert set(by_text) == {
        "stub question 0",
        "stub question 1",
        "stub question 2",
        "stub question 3",
        "stub question 4",
    }
    # Normalized heads replace the verbose answer; the tail lands in explanation.
    assert by_text["stub question 1"].correct_answer == "Selective Availability"
    assert "switched off in 2000" in by_text["stub question 1"].explanation
    assert by_text["stub question 3"].correct_answer == "False"
    assert "because" in by_text["stub question 3"].explanation
    # Untouched short answers keep an empty explanation.
    assert by_text["stub question 0"].correct_answer == "Paris"
    assert result.info["normalized_quality"] == 2
    assert result.info["dropped_quality"] == 1  # Sahara example, no short head
    assert result.info["questions"] == 5


class _FakeNormalizer:
    """Stand-in AnswerNormalizer: splits a known answer, drops the rest."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    async def normalize(self, question: str, answer: str):
        from app.generation.answer_normalizer import NormalizedAnswer

        self.calls.append((question, answer))
        if answer.startswith("A lush green landscape"):
            return NormalizedAnswer(
                head="Grassland/savanna",
                explanation="A lush green landscape with rivers and lakes.",
            )
        return None  # indivisible / low-confidence → caller drops


@pytest.mark.asyncio
async def test_llm_normalizer_recovers_comma_tailed_remainder() -> None:
    """Issue #46 task 46.A2b — the comma-tailed over-cap remainder that the
    deterministic splitter (46.A2) leaves untouched is routed to the injected
    LLM normalizer. A recoverable head is normalized (Sahara example); an
    indivisible/low-confidence answer still drops. Without a normalizer (46.A2
    behaviour) both would drop — this pins the new fallback wiring.
    """
    questions = [
        _stub_question(0, correct_answer="Paris"),  # OK → keep untouched
        _stub_question(
            1,
            correct_answer="A lush green landscape with flowing rivers, lakes and grazing wildlife",
        ),  # Sahara: comma-only over cap → LLM normalizes to head
        _stub_question(
            2,
            correct_answer="A rambling unverifiable musing, with no canonical core at all here",
        ),  # comma-only over cap, normalizer returns None → DROP
    ]
    gen = _FakeGenerator(questions)
    normalizer = _FakeNormalizer()
    stage = GenerationStage(gen, answer_normalizer=normalizer)  # type: ignore[arg-type]
    facts = [Fact(text="t", source_url="https://ex/1")]
    ctx = _make_ctx(target_count=3, facts=facts)

    result = await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    by_text = {q.question: q for q in ctx.questions}
    assert set(by_text) == {"stub question 0", "stub question 1"}
    assert by_text["stub question 1"].correct_answer == "Grassland/savanna"
    assert "lush green landscape" in by_text["stub question 1"].explanation
    assert result.info["normalized_quality"] == 1
    assert result.info["dropped_quality"] == 1
    # Only the two over-cap remainders reach the normalizer, not "Paris".
    assert len(normalizer.calls) == 2


@pytest.mark.parametrize(
    "answer,expected",
    [
        # Splits: clean head before an unambiguous marker.
        (
            "Selective Availability — switched off in 2000 by Clinton",
            ("Selective Availability", "switched off in 2000 by Clinton"),
        ),
        ("True while the others are prime numbers", ("True", "while the others are prime numbers")),
        # No split: comma is structural in legitimate short answers and must
        # NOT be split by the deterministic pass (it defers to the LLM fallback).
        ("Tokyo, Japan", None),
        ("December 7, 1941", None),
        ("salt, pepper, flour", None),
        # No split: comma-only verbose answer has no unambiguous marker.
        ("A lush green landscape with rivers, lakes and wildlife", None),
        # No split: marker present but the head is itself over the cap → no
        # recoverable canonical answer.
        (
            "The very long winding country road that goes absolutely nowhere at all — because reasons",
            None,
        ),
    ],
)
def test_split_answer_head_deterministic(answer, expected) -> None:
    """46.A2 — the deterministic splitter only fires on unambiguous markers
    and never on a bare comma (the comma false-positive guard)."""
    from app.orchestrator.stages.generation import _split_answer_head

    assert _split_answer_head(answer) == expected


@pytest.mark.asyncio
async def test_tags_mcq_type_and_drops_when_options_missing() -> None:
    """Issue #42 task 42.9a — post-generation MCQ type tagging.

    The LLM picks the reasoning pattern; some patterns
    (`true_false`, `odd_one_out`, `comparison_bet_older_larger`,
    `year_guess`) are inherently multiple-choice and must surface as
    `type="text_multichoice"` so iOS `MCQOptionPicker` activates and
    the evaluator's `possible_answers` fast-path routes correctly.

    Fail-loud contract: when the pattern requires MCQ but the generator
    didn't emit `possible_answers`, drop the question rather than ship a
    half-built MCQ. Surface the drop count via
    `StageResult.info["dropped_mcq_missing_options"]` so audit / SSE
    sees the gap (same shape as `dropped_quality`).
    """
    questions = [
        _stub_question(
            0,
            correct_answer="a",
            possible_answers={"a": "True", "b": "False"},
            generation_metadata=GenerationProvenance(reasoning_pattern="true_false"),
        ),  # MCQ pattern + options → tag text_multichoice
        _stub_question(
            1,
            correct_answer="b",
            possible_answers={"a": "True", "b": "False"},
            generation_metadata=GenerationProvenance(reasoning_pattern="true_false"),
        ),  # MCQ pattern + options → tag text_multichoice
        _stub_question(
            2,
            correct_answer="True",
            generation_metadata=GenerationProvenance(reasoning_pattern="true_false"),
        ),  # MCQ pattern but NO options → drop
        _stub_question(
            3,
            correct_answer="Paris",
            generation_metadata=GenerationProvenance(reasoning_pattern="fact_recall"),
        ),  # non-MCQ pattern → keep as text
    ]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    facts = [Fact(text="t", source_url="https://ex/1")]
    ctx = _make_ctx(target_count=4, facts=facts)

    result = await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert len(ctx.questions) == 3
    types_by_qtext = {q.question: q.type for q in ctx.questions}
    assert types_by_qtext == {
        "stub question 0": "text_multichoice",
        "stub question 1": "text_multichoice",
        "stub question 3": "text",
    }
    assert result.info["dropped_mcq_missing_options"] == 1
    assert result.info["dropped_quality"] == 0
    assert result.info["questions"] == 3


@pytest.mark.asyncio
async def test_mcq_guard_covers_self_tagged_type_and_malformed_options() -> None:
    """Pilot 2026-07-11 hardening — the founder review received MCQs whose
    `correct_answer` was a bare option letter with no option text. Two holes:
    (1) the guard keyed only on `choose_question_type(reasoning_pattern)`, so
    a question the model self-tagged `text_multichoice` under an off-list
    pattern label bypassed it entirely; (2) `if q.possible_answers:` accepted
    a dict of blank strings. The guard must judge every MCQ (required OR
    self-tagged), reject blank options / unresolvable answers, and normalize
    a key-letter `correct_answer` to the full option text so the stored
    answer is self-contained for the TTS reveal and review renders.
    """
    questions = [
        _stub_question(
            0,
            type="text_multichoice",
            correct_answer="c",
            possible_answers={},
            generation_metadata=GenerationProvenance(reasoning_pattern="standard_mcq"),
        ),  # gemini shape: self-tagged, off-list pattern, no options → drop
        _stub_question(
            1,
            type="text_multichoice",
            correct_answer="Bruce Springsteen",
            possible_answers={"a": "", "b": "", "c": "", "d": ""},
            generation_metadata=GenerationProvenance(reasoning_pattern="hidden_property"),
        ),  # kimi shape: blank option texts → drop
        _stub_question(
            2,
            correct_answer="c",
            possible_answers={"a": "Axwell", "b": "Steve Angello", "c": "Alesso"},
            generation_metadata=GenerationProvenance(reasoning_pattern="odd_one_out"),
        ),  # key-letter answer → kept, normalized to option text
        _stub_question(
            3,
            type="text_multichoice",
            correct_answer="The Beatles",
            possible_answers={"a": "The Rolling Stones", "b": "The Beatles"},
            generation_metadata=GenerationProvenance(reasoning_pattern="surprising_connection"),
        ),  # value-form answer, self-tagged off-list pattern → kept verbatim
        _stub_question(
            4,
            type="text_multichoice",
            correct_answer="Nirvana",
            possible_answers={"a": "The Rolling Stones", "b": "The Beatles"},
            generation_metadata=GenerationProvenance(reasoning_pattern="standard_mcq"),
        ),  # answer resolves to no option → drop
    ]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    facts = [Fact(text="t", source_url="https://ex/1")]
    ctx = _make_ctx(target_count=5, facts=facts)

    result = await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    by_text = {q.question: q for q in ctx.questions}
    assert set(by_text) == {"stub question 2", "stub question 3"}
    assert by_text["stub question 2"].type == "text_multichoice"
    assert by_text["stub question 2"].correct_answer == "Alesso"
    assert by_text["stub question 3"].correct_answer == "The Beatles"
    assert result.info["dropped_mcq_missing_options"] == 3


@pytest.mark.asyncio
async def test_calls_generator_with_target_count_and_facts() -> None:
    questions = [_stub_question(i) for i in range(5)]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    # F8 (task 2.15): at least one fact must carry `source_url` so the
    # fallback can backfill all questions and the F8 invariant assert
    # doesn't trip — this test pins the generator-kwargs contract, not
    # attribution.
    facts = [Fact(text=f"t{i}", source_url=f"https://ex/{i}") for i in range(20)]
    ctx = _make_ctx(target_count=5, facts=facts, category="science", theme="space")

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert gen.calls[0]["count"] == 5
    assert gen.calls[0]["source_facts"] == facts
    assert gen.calls[0]["topics"] == ["science", "space"]
    assert gen.calls[0]["categories"] == ["science"]
    # Issue #42 task 42.9b — MCQ patterns must reach the generator so the
    # prompt's `{mcq_patterns_section}` is non-empty. Loose-set comparison
    # leaves room for the routing set to grow without churning this pin.
    assert {"true_false", "odd_one_out"} <= set(gen.calls[0]["mcq_patterns"])
    # 42.20 blocker root cause D — emphasis travels as an explicit bool
    # (ctx.prompt never reaches the generator). Default is off.
    assert gen.calls[0]["mcq_emphasis"] is False

    emphasis_ctx = _make_ctx(target_count=5, facts=facts)
    emphasis_ctx.mcq_emphasis = True
    await stage.run(emphasis_ctx, sink=_RecordingSink())  # type: ignore[arg-type]
    assert gen.calls[1]["mcq_emphasis"] is True


@pytest.mark.asyncio
async def test_player_request_and_language_reach_the_generator() -> None:
    """#192 — a custom pack is about what the player asked for, in the
    language they ordered. Until #192 the order prompt never reached the
    generation LLM (#42 root cause D): with direct generation as the default
    and no category from the app, a paid "custom" pack was generic trivia, and
    a Slovak order came back in English. The brief must carry both, and the
    CLI's MCQ steering footer must not leak in as part of the player's text."""
    gen = _FakeGenerator([_stub_question(i) for i in range(3)])
    stage = GenerationStage(gen)  # type: ignore[arg-type]

    ctx = _make_ctx(
        prompt=f"Slovenské hrady a zámky\n\n{MCQ_EMPHASIS_MARKER}: at least 7 of 10",
        language="sk",
    )
    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    brief = gen.calls[0]["order_brief"]
    assert "Slovenské hrady a zámky" in brief
    assert "OUTPUT LANGUAGE: Slovak" in brief
    assert MCQ_EMPHASIS_MARKER not in brief


@pytest.mark.asyncio
async def test_top_up_round_is_told_what_the_pack_already_holds() -> None:
    """#192 trial run: on a narrow request every top-up round picked the same
    stand-out facts again from a new angle (the Omar well legend asked twice,
    once for the reason and once for the castle). A top-up round must see the
    questions already in the pack — `ctx.questions` before this stage runs."""
    gen = _FakeGenerator([_stub_question(9)])
    stage = GenerationStage(gen)  # type: ignore[arg-type]

    ctx = _make_ctx(prompt="Slovenské hrady", language="sk")
    ctx.questions = [_stub_question(1, question="Prečo kopal Omar studňu?")]
    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    brief = gen.calls[0]["order_brief"]
    assert "ALREADY IN THIS PACK" in brief
    assert "Prečo kopal Omar studňu?" in brief


@pytest.mark.asyncio
async def test_mcq_emphasis_order_requests_mcq_typed_exemplars() -> None:
    """V18 — an MCQ-emphasis order must reach the generator as `question_type`.

    Why this matters (and why the loader-level test in
    `tests/generation/test_gold_standard_mcq.py` cannot catch it): the
    gold-standard sampler only biases toward MCQ-shaped exemplars when it is
    told `question_type == "text_multichoice"` (`app/generation/examples.py`),
    and the generator samples that example pack ONCE per invocation — before it
    fans out into the per-pattern MCQ sub-batches. So if this stage leaves
    `question_type` at its `"text"` default, every MCQ sub-batch of a paid
    MCQ-emphasis order is primed with type-blind exemplars and never sees the
    option-dict payload shape it is supposed to imitate. Nothing downstream can
    recover that; the only observable is this kwarg. A plain order must keep
    "text" so non-MCQ packs are not silently biased toward options.
    """
    questions = [_stub_question(i) for i in range(5)]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    facts = [Fact(text=f"t{i}", source_url=f"https://ex/{i}") for i in range(5)]

    plain_ctx = _make_ctx(target_count=5, facts=facts)
    await stage.run(plain_ctx, sink=_RecordingSink())  # type: ignore[arg-type]
    assert gen.calls[0]["question_type"] == "text"

    emphasis_ctx = _make_ctx(target_count=5, facts=facts)
    emphasis_ctx.mcq_emphasis = True
    await stage.run(emphasis_ctx, sink=_RecordingSink())  # type: ignore[arg-type]
    assert gen.calls[1]["question_type"] == "text_multichoice"


# ---------------------------------------------------------------------------
# Expiry stamping / dormancy / fail-safe (issue #76 F-3b task 3).
#
# These pin the collaborator seam mirrored from `answer_normalizer`: with no
# classifier the stage is byte-identical to pre-#76 (expiry never set); with one
# it stamps `expires_at`/`freshness_tag` from the shared `CONTENT_CLASS_TTL` map
# for `current`/`semi-stable` and leaves `evergreen`/unclassified untouched; and
# a classifier failure must degrade to "expiry unset", never block generation.
# ---------------------------------------------------------------------------


class _FakeExpiryClassifier:
    """Stand-in ExpiryClassifier: classifies by a question-text substring.

    Returns a list aligned to the input questions (the real classifier's
    contract); `None` for any question whose text matches no rule, so the
    stamping loop leaves it unexpired.
    """

    def __init__(self, rules: dict[str, str]) -> None:
        self.rules = rules  # question-substring → content_class
        self.calls: list[int] = []

    async def classify(
        self, questions: Sequence[Question]
    ) -> list[Optional[Classification]]:
        self.calls.append(len(questions))
        out: list[Optional[Classification]] = []
        for q in questions:
            match = next(
                (cls for sub, cls in self.rules.items() if sub in q.question),
                None,
            )
            out.append(
                Classification(content_class=match, rationale=f"because {match}")
                if match is not None
                else None
            )
        return out


@pytest.mark.asyncio
async def test_stamps_expiry_from_content_class() -> None:
    """A `current` question is stamped `expires_at ≈ now + CONTENT_CLASS_TTL
    ["current"]` (asserted via the map, with tolerance) + a `freshness_tag`
    equal to the class; an `evergreen` question is left with no expiry.

    Reading the TTL from `CONTENT_CLASS_TTL` — not a literal 14 days — is the
    point: retuning the map retunes this assertion, so the config stays the one
    source of truth.
    """
    current_q = _stub_question(0, question="who currently holds the record")
    evergreen_q = _stub_question(1, question="which film won in 1994")
    gen = _FakeGenerator([current_q, evergreen_q])
    classifier = _FakeExpiryClassifier(
        {"currently": "current", "1994": "evergreen"}
    )
    stage = GenerationStage(gen, expiry_classifier=classifier)  # type: ignore[arg-type]
    facts = [Fact(text="t", source_url="https://ex/1")]
    ctx = _make_ctx(target_count=2, facts=facts)

    before = datetime.now(timezone.utc)
    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert classifier.calls == [2]  # one batched call for the whole run
    by_text = {q.question: q for q in ctx.questions}
    stamped = by_text["who currently holds the record"]
    ttl = CONTENT_CLASS_TTL["current"]
    assert ttl is not None
    assert stamped.freshness_tag == "current"
    assert stamped.expires_at is not None
    assert stamped.expires_at.tzinfo is not None  # timezone-aware UTC
    assert abs((stamped.expires_at - (before + ttl)).total_seconds()) < 60

    evergreen = by_text["which film won in 1994"]
    assert evergreen.expires_at is None
    assert evergreen.freshness_tag is None


@pytest.mark.asyncio
async def test_semi_stable_uses_its_own_ttl() -> None:
    """`semi-stable` stamps the map's longer TTL (365 days today), distinct from
    `current` — proving the class→TTL lookup, not a single blanket expiry."""
    q = _stub_question(0, question="the current world record holder in X")
    gen = _FakeGenerator([q])
    classifier = _FakeExpiryClassifier({"record holder": "semi-stable"})
    stage = GenerationStage(gen, expiry_classifier=classifier)  # type: ignore[arg-type]
    ctx = _make_ctx(target_count=1, facts=[Fact(text="t", source_url="https://ex/1")])

    before = datetime.now(timezone.utc)
    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    ttl = CONTENT_CLASS_TTL["semi-stable"]
    assert ttl is not None
    stamped = ctx.questions[0]
    assert stamped.freshness_tag == "semi-stable"
    assert abs((stamped.expires_at - (before + ttl)).total_seconds()) < 60


@pytest.mark.asyncio
async def test_dormant_without_classifier_leaves_expiry_unset() -> None:
    """Default (no classifier) → byte-identical to pre-#76: every question keeps
    `expires_at`/`freshness_tag` at `None`, no LLM call made."""
    questions = [_stub_question(i) for i in range(3)]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    ctx = _make_ctx(target_count=3, facts=[Fact(text="t", source_url="https://ex/1")])

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert all(q.expires_at is None for q in ctx.questions)
    assert all(q.freshness_tag is None for q in ctx.questions)


@pytest.mark.asyncio
async def test_classifier_failure_leaves_expiry_unset_and_warns(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Fail-safe end to end: a real ExpiryClassifier whose LLM call raises must
    not break generation — the stage still returns the questions with expiry
    unset, and the classifier logs a warning. This exercises the actual
    fail-safe path, not a stub that returns `None`.
    """
    gen = _FakeGenerator([_stub_question(0), _stub_question(1)])
    classifier = ExpiryClassifier(api_key="test-key")

    async def _raise(prompt: str) -> str:
        raise RuntimeError("LLM down")

    classifier._complete = _raise  # type: ignore[assignment]
    stage = GenerationStage(gen, expiry_classifier=classifier)
    ctx = _make_ctx(target_count=2, facts=[Fact(text="t", source_url="https://ex/1")])

    with caplog.at_level("WARNING"):
        result = await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert result.info["questions"] == 2  # generation still delivered a pack
    assert all(q.expires_at is None for q in ctx.questions)
    assert all(q.freshness_tag is None for q in ctx.questions)
    assert any("ExpiryClassifier" in r.message for r in caplog.records)


class _FakeTopicalityClassifier:
    """Batch-recording stand-in for `TopicalityClassifier` (#195)."""

    def __init__(self, rules: dict[str, Topicality]) -> None:
        self.rules = rules
        self.calls: list[int] = []

    async def classify(self, questions: Sequence[Question]) -> list[Optional[Topicality]]:
        self.calls.append(len(questions))
        return [
            next((t for sub, t in self.rules.items() if sub in q.question), None)
            for q in questions
        ]


@pytest.mark.asyncio
async def test_stamps_boost_and_keeps_verdict_through_provenance_rewrite() -> None:
    """#195: a topical question leaves the stage with `boost_until` set and its
    tier/rationale in provenance — even on the fact-first path, where the
    stage rewrites provenance (`pipeline="fact_first"`) and could drop it. A
    `none` question stays unboosted, and the whole run costs ONE batched call.
    """
    oscar_q = _stub_question(0, question="who won best actress at the 2026 oscars")
    plain_q = _stub_question(1, question="what is the capital of france")
    gen = _FakeGenerator([oscar_q, plain_q])
    oscar = Topicality("year", datetime.now(timezone.utc).date(), "Oscar result")
    classifier = _FakeTopicalityClassifier(
        {"oscars": oscar, "capital": Topicality("none", None, "geography")}
    )
    stage = GenerationStage(gen, topicality_classifier=classifier)  # type: ignore[arg-type]
    ctx = _make_ctx(target_count=2, facts=[Fact(text="t", source_url="https://ex/1")])

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert classifier.calls == [2]
    by_text = {q.question: q for q in ctx.questions}
    boosted = by_text["who won best actress at the 2026 oscars"]
    assert boosted.boost_until is not None
    assert boosted.boost_until > datetime.now(timezone.utc)
    assert boosted.generation_metadata.pipeline == "fact_first"
    assert boosted.generation_metadata.extra["topicality"]["tier"] == "year"
    assert by_text["what is the capital of france"].boost_until is None


@pytest.mark.asyncio
async def test_normalizes_per_question_difficulty_and_category() -> None:
    """2026-07-27 live-run F-e — the stage is the fail-safe classifier gate.

    The generation LLM now emits per-question difficulty/category. Whatever
    it emits, only vocabulary values may reach Postgres: the voice-quiz
    retriever and the iOS filter match these strings exactly, so an
    off-vocabulary value would make the question invisible to players.
    """
    questions = [
        _stub_question(0, difficulty="Hard ", category="sports"),  # normalizes to hard
        _stub_question(1, difficulty="expert", category="Food"),   # junk -> default; alias
        _stub_question(3, category="History"),           # #170 R1: history IS a taxonomy id
    ]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    facts = [Fact(text="t", source_url="https://ex/1")]
    ctx = _make_ctx(target_count=3, facts=facts, category=None)

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert [q.difficulty for q in ctx.questions] == ["hard", "medium", "medium"]
    assert [q.category for q in ctx.questions] == [
        "sports", "food-everyday", "history",
    ]


@pytest.mark.asyncio
async def test_unclassifiable_question_is_dropped_never_stored_as_general() -> None:
    """2026-11-21 category review: 791 approved questions sat under `general`,
    which no picker offers, so a player choosing any category never met them.
    The cause was this gate quietly storing `general` for anything off the
    taxonomy. Without an order category, a question the model filed under
    `general`, an age label or nothing at all must be dropped (counted, so a
    run that loses many is visible), never persisted under an id no player
    filter reaches."""
    questions = [
        _stub_question(0, category="general"),
        _stub_question(1, category="children"),   # age axis, not a category
        _stub_question(2, category=""),           # the model emitted none
        _stub_question(3, category="geography-world"),
    ]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    facts = [Fact(text="t", source_url="https://ex/1")]
    ctx = _make_ctx(target_count=4, facts=facts, category=None)

    result = await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert [q.category for q in ctx.questions] == ["geography-world"]
    assert result.info["dropped_uncategorized"] == 3


@pytest.mark.asyncio
async def test_explicit_order_category_overrides_model_classification() -> None:
    """A themed/custom-pack order names its category — the model's own
    classification must never fork a paid pack across categories."""
    questions = [_stub_question(0, category="general")]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    facts = [Fact(text="t", source_url="https://ex/1")]
    ctx = _make_ctx(target_count=1, facts=facts, category="entertainment")

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert ctx.questions[0].category == "entertainment"


@pytest.mark.asyncio
async def test_passes_order_difficulty_to_generator() -> None:
    """None (every current order) = mixed batch; an explicit order-level
    difficulty must reach the generator so the prompt targets that level."""
    gen = _FakeGenerator([_stub_question(0)])
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    facts = [Fact(text="t", source_url="https://ex/1")]

    ctx = _make_ctx(target_count=1, facts=facts)
    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]
    assert gen.calls[-1]["difficulty"] is None

    ctx = _make_ctx(target_count=1, facts=facts)
    ctx.difficulty = "easy"
    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]
    assert gen.calls[-1]["difficulty"] == "easy"


@pytest.mark.asyncio
async def test_lying_lateral_label_does_not_buy_the_f8_exemption() -> None:
    """#160 (gen-review P4): the stage used to re-derive `logical_puzzle`
    from the model's own `pattern_used` label — so a generator labelling a
    factual claim `lateral_thinking` skipped grounding (F8) and web
    verification. The label alone must now buy nothing: without the
    server-stamped marker the question is factual and F8 still fails it."""
    questions = [
        _stub_question(
            0,
            correct_answer="Paris",
            source_url=None,
            generation_metadata=GenerationProvenance(
                reasoning_pattern="lateral_thinking"  # label only, no marker
            ),
        )
    ]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    ctx = _make_ctx(target_count=1, facts=[])

    with pytest.raises(ValueError, match="F8 violated"):
        await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]


class _FakeShapeClassifier:
    def __init__(self, verdict):
        self._verdict = verdict
        self.calls: list[str] = []

    async def classify(self, question_text, possible_answers=None):
        self.calls.append(question_text)
        return self._verdict


@pytest.mark.asyncio
async def test_shape_classifier_confirms_genuine_puzzle() -> None:
    """#160: a marker candidate the answer-blind classifier confirms keeps
    its logical routing (and the classifier saw only the question, which the
    fake's call log demonstrates by construction)."""
    questions = [
        _stub_question(
            0,
            correct_answer="The candle",
            source_url=None,
            generation_metadata=GenerationProvenance(
                reasoning_pattern="lateral_thinking",
                pipeline="logical_puzzle",
            ),
        )
    ]
    gen = _FakeGenerator(questions)
    classifier = _FakeShapeClassifier("logical")
    stage = GenerationStage(gen, shape_classifier=classifier)  # type: ignore[arg-type]
    ctx = _make_ctx(target_count=1, facts=[])

    result = await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert classifier.calls == [ctx.questions[0].question]
    assert ctx.questions[0].generation_metadata.pipeline == "logical_puzzle"
    assert result.info["demoted_puzzles"] == 0


@pytest.mark.asyncio
async def test_shape_classifier_demotes_factual_marker_to_web_verification() -> None:
    """#160: a `logical_puzzle` candidate the classifier calls "factual" is
    demoted — it loses the F8 exemption and the logical-judge routing. Here
    the demoted question has no source in a grounded batch, so F8 fails the
    batch loudly instead of shipping an unverified claim as a "puzzle"."""
    questions = [
        _stub_question(
            0,
            correct_answer="Paris",
            source_url=None,
            generation_metadata=GenerationProvenance(
                reasoning_pattern="lateral_thinking",
                pipeline="logical_puzzle",
            ),
        )
    ]
    gen = _FakeGenerator(questions)
    classifier = _FakeShapeClassifier("factual")
    stage = GenerationStage(gen, shape_classifier=classifier)  # type: ignore[arg-type]
    ctx = _make_ctx(target_count=1, facts=[])

    with pytest.raises(ValueError, match="F8 violated"):
        await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_shape_classifier_outage_fails_closed_to_factual() -> None:
    """#160 (P4): a classifier outage (verdict None) is NOT a pass — the
    candidate is demoted to the stricter factual path, same as a "factual"
    verdict. Absence of the audit must never grant the verification bypass."""
    questions = [
        _stub_question(
            0,
            correct_answer="The candle",
            source_url=None,
            generation_metadata=GenerationProvenance(
                reasoning_pattern="lateral_thinking",
                pipeline="logical_puzzle",
            ),
        )
    ]
    gen = _FakeGenerator(questions)
    classifier = _FakeShapeClassifier(None)
    stage = GenerationStage(gen, shape_classifier=classifier)  # type: ignore[arg-type]
    ctx = _make_ctx(target_count=1, facts=[])

    with pytest.raises(ValueError, match="F8 violated"):
        await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_options_carrying_question_is_mcq_regardless_of_label() -> None:
    """#160: structure outranks the label — a question that carries
    well-formed options surfaces as `text_multichoice` even when the model
    self-tagged a non-MCQ pattern and `type: text` (previously it shipped as
    free text with dangling options)."""
    questions = [
        _stub_question(
            0,
            type="text",
            correct_answer="True",
            possible_answers={"a": "True", "b": "False"},
            source_url="https://ex/1",
            generation_metadata=GenerationProvenance(
                reasoning_pattern="fact_recall"
            ),
        )
    ]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    facts = [Fact(text="t", source_url="https://ex/1")]
    ctx = _make_ctx(target_count=1, facts=facts)

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert ctx.questions[0].type == "text_multichoice"


# --- #166 D21b — best-of-N flag-gated off (founder 2026-08-24) ----------------


@pytest.mark.asyncio
async def test_best_of_n_off_by_default(monkeypatch) -> None:
    """#166: overgen + critique + pairwise duels leave the default flow — on
    D21b data critique predicted neither fun nor factuality. The stage must
    ask the generator for a plain batch (enable_best_of_n=False) so no
    critique/duel calls are ever made for a paid order."""
    monkeypatch.delenv("BEST_OF_N", raising=False)
    gen = _FakeGenerator([_stub_question(i) for i in range(3)])
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    ctx = _make_ctx(target_count=3)
    ctx.direct_generation = True

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert gen.calls[0]["enable_best_of_n"] is False


@pytest.mark.asyncio
async def test_best_of_n_env_rollback(monkeypatch) -> None:
    """BEST_OF_N=1 is the rollback lever restoring the full selection
    pipeline (#135 traceability convention: old and new reachable via env)."""
    monkeypatch.setenv("BEST_OF_N", "1")
    gen = _FakeGenerator([_stub_question(i) for i in range(3)])
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    ctx = _make_ctx(target_count=3)
    ctx.direct_generation = True

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert gen.calls[0]["enable_best_of_n"] is True


@pytest.mark.asyncio
async def test_inline_option_stems_become_mcq_before_type_tagging() -> None:
    """Founder blind rating 2026-09-03 — a `text` question that recites its
    own options is an MCQ the model forgot to declare.

    It shipped as free text: the player had to *say* "about 3,800 years" for
    the voice grader to match, and iOS never raised the option picker. The
    repair must run BEFORE the 42.9a type tagging so the routing below sees
    the real structure, and its counts must reach `StageResult.info` — that
    is the only signal a future batch regressed.
    """
    questions = [
        _stub_question(
            0,
            question="The Great Pyramid was the tallest structure for how "
            "long: closer to 400 years, 1,400 years, or 3,800 years?",
            correct_answer="About 3,800 years",
            generation_metadata=GenerationProvenance(
                reasoning_pattern="Pattern 11: The Estimation Challenge"
            ),
        ),
        _stub_question(
            1,
            question="Which of these mammals cannot inject venom: platypus, "
            "slow loris, shrew, or hedgehog?",
            type="text_multichoice",
            correct_answer="Hedgehog",
            possible_answers={
                "a": "Platypus",
                "b": "Slow loris",
                "c": "Shrew",
                "d": "Hedgehog",
            },
            generation_metadata=GenerationProvenance(reasoning_pattern="odd_one_out"),
        ),
        _stub_question(
            2,
            question="Which is older: the Sun or the Moon?",
            correct_answer="Neither — they formed together",
            generation_metadata=GenerationProvenance(
                reasoning_pattern="Pattern 12: The Comparison Bet"
            ),
        ),
    ]
    gen = _FakeGenerator(questions, repairs_inline_options=True)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    ctx = _make_ctx(target_count=3, facts=[Fact(text="t", source_url="https://ex/1")])

    result = await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    by_text = {q.question: q for q in ctx.questions}
    converted = by_text[
        "The Great Pyramid was the tallest structure for how long?"
    ]
    assert converted.type == "text_multichoice"
    assert converted.possible_answers == {
        "a": "400 years",
        "b": "1,400 years",
        "c": "3,800 years",
    }
    assert converted.correct_answer == "3,800 years"
    assert (
        "platypus" not in by_text["Which of these mammals cannot inject venom?"].question
    )
    assert result.info["inline_options_to_mcq"] == 1
    assert result.info["stem_options_stripped"] == 1
    # The comparison-bet answer resolves to neither listed option, so the
    # question is left exactly as generated rather than converted on a guess.
    assert result.info["inline_options_unmatched"] == 1


@pytest.mark.asyncio
async def test_numbered_mcq_labels_without_options_are_kept_as_text() -> None:
    """The `Pattern NN` label fix must not turn into a content deleter.

    Once numbered labels reach the MCQ route, the fail-loud guard would drop
    every such question that carries no options — including good free-text
    ones the normaliser cannot repair: a comma-only odd-one-out list (no "or"
    to split on) and an open comparison bet. Both read fine as spoken
    questions, so a label-only MCQ claim with nothing to build from keeps the
    question. `true_false` is the exception and still drops (asserted in
    `test_tags_mcq_type_from_pattern_and_drops_when_options_missing`).
    """
    # Both arrive SELF-TAGGED `text_multichoice` with no options — the shape
    # an MCQ-emphasis order provokes, since it renders `text_multichoice` in
    # the prompt schema (PR #76 review). Keeping the question means keeping it
    # as free text: a persisted MCQ with zero options fails `proxy_mcq_valid`
    # and shows the player an empty picker.
    questions = [
        _stub_question(
            0,
            question="Chocolate, coffee and tea all reached Europe within a "
            "century of each other. Which of the three arrived first?",
            type="text_multichoice",
            correct_answer="Chocolate",
            possible_answers=None,
            generation_metadata=GenerationProvenance(
                reasoning_pattern="Pattern 12: The Comparison Bet"
            ),
        ),
        _stub_question(
            1,
            question="Which of these doesn't belong: violin, cello, flute, "
            "double bass?",
            type="text_multichoice",
            correct_answer="Flute",
            possible_answers=None,
            generation_metadata=GenerationProvenance(
                reasoning_pattern="Pattern 9: The Odd One Out"
            ),
        ),
    ]
    gen = _FakeGenerator(questions)
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    ctx = _make_ctx(target_count=2, facts=[Fact(text="t", source_url="https://ex/1")])

    result = await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert len(ctx.questions) == 2
    assert [q.type for q in ctx.questions] == ["text", "text"]
    assert all(q.possible_answers is None for q in ctx.questions)
    assert result.info["dropped_mcq_missing_options"] == 0
    assert result.info["mcq_label_kept_as_text"] == 2


@pytest.mark.asyncio
async def test_inline_option_counts_are_collected_per_call_not_per_generator() -> None:
    """Counts must follow the order that caused them, not the generator object.

    The generator is a worker-wide singleton shared by two concurrent jobs
    across minutes of awaited LLM I/O, so counting on instance state let one
    order zero another's numbers mid-flight and publish its repairs under the
    wrong order (PR #76 review). The collector is a ContextVar opened around
    each `generate_questions` call, so two runs on the SAME generator report
    only their own repairs. `test_generate_batch_repairs_inline_option_stems`
    covers the repair itself at the real `_finalize_questions` boundary.
    """
    defect = "How many hearts does an octopus have: one, two, or three?"
    gen = _FakeGenerator(
        [_stub_question(0, question=defect, correct_answer="Three")],
        repairs_inline_options=True,
    )
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    facts = [Fact(text="t", source_url="https://ex/1")]

    first = await stage.run(  # type: ignore[arg-type]
        _make_ctx(target_count=1, facts=facts), sink=_RecordingSink()
    )
    # Same generator, fresh order: the question is already repaired, so this
    # run reports nothing — none of the first order's repairs leak into it.
    second = await stage.run(  # type: ignore[arg-type]
        _make_ctx(target_count=1, facts=facts), sink=_RecordingSink()
    )

    assert first.info["inline_options_to_mcq"] == 1
    assert second.info["inline_options_to_mcq"] == 0


@pytest.mark.asyncio
async def test_self_tagged_mcq_without_options_is_still_repaired() -> None:
    """Structure outranks the label inside the repair too.

    An MCQ-emphasis order renders `"type": "text_multichoice"` into the prompt
    schema and the model copies it while emitting `possible_answers: null`.
    Reading that label as "already an MCQ" sent the question down the
    stem-strip path, which bails without options — so this shape shipped with
    its options still recited in the stem and every counter at 0 (PR #76
    review).
    """
    gen = _FakeGenerator(
        [
            _stub_question(
                0,
                question="How many hearts does an octopus have: one, two, "
                "or three?",
                type="text_multichoice",
                possible_answers=None,
                correct_answer="Three",
            )
        ],
        repairs_inline_options=True,
    )
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    ctx = _make_ctx(target_count=1, facts=[Fact(text="t", source_url="https://ex/1")])

    result = await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    question = ctx.questions[0]
    assert question.question == "How many hearts does an octopus have?"
    assert question.type == "text_multichoice"
    assert question.possible_answers == {"a": "One", "b": "Two", "c": "Three"}
    assert question.correct_answer == "Three"
    assert result.info["inline_options_to_mcq"] == 1


# ── #170 170.13 — COVERAGE_STEERING wiring ───────────────────────────────────
#
# Why these scenarios: the coverage map is the POSITIVE half of #170 (dedup only
# ever says no). It may only ever reach the prompt through the two slots
# `question_generation_direct.md` leaves empty today — `{topic_section}` and
# `{avoid_section}` — and only on the direct branch. Everything else must stay
# exactly as it was, because the blind A/B run (170.15) can only attribute a
# quality change to the steering if the steering is the ONLY difference.


class _FakeAllocator:
    """Stands in for `CoverageAllocator`; records how it was called."""

    def __init__(
        self,
        subtopic: str = "volcanology",
        avoid: Sequence[str] = (),
        error: Exception | None = None,
    ) -> None:
        self._subtopic = subtopic
        self._avoid = tuple(avoid)
        self._error = error
        self.calls: list[tuple[str, str, int]] = []

    async def allocate(self, language: str, category: str, seed: int):
        self.calls.append((language, category, seed))
        if self._error is not None:
            raise self._error
        from app.generation.coverage import CoverageAllocation

        return CoverageAllocation(
            language=language,
            category=category,
            subtopic=self._subtopic,
            avoid_questions=self._avoid,
        )


def _direct_ctx(**kwargs: Any) -> OrderContext:
    ctx = _make_ctx(target_count=2, **kwargs)
    ctx.direct_generation = True
    return ctx


@pytest.mark.asyncio
async def test_no_allocator_leaves_generate_questions_kwargs_untouched() -> None:
    """The default (and the ONLY thing the customer-pack worker builds) must be
    byte-identical to pre-#170: no avoid slot, no subtopic in `topics`."""
    gen = _FakeGenerator([_stub_question(0)])
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    ctx = _direct_ctx()

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    kwargs = gen.calls[0]
    assert "avoid_questions" not in kwargs
    assert "excluded_topics" not in kwargs
    assert kwargs["topics"] == ["geography"]
    assert ctx.questions[0].subtopic is None


@pytest.mark.asyncio
async def test_allocated_subtopic_is_added_next_to_the_category() -> None:
    """ADDED, never substituted: arm B of the A/B run must differ from arm A by
    the steering alone, so the category (and any theme) still travels."""
    gen = _FakeGenerator([_stub_question(0), _stub_question(1)])
    allocator = _FakeAllocator(subtopic="volcanology")
    stage = GenerationStage(gen, coverage_allocator=allocator, coverage_seed=7)  # type: ignore[arg-type]
    ctx = _direct_ctx(theme="mountains")

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert gen.calls[0]["topics"] == ["geography", "mountains", "volcanology"]
    assert allocator.calls == [("sk", "geography", 7)]


@pytest.mark.asyncio
async def test_avoid_slot_carries_question_texts_capped_at_ten() -> None:
    """`prompt_builder._build_avoid_section` heads this list with "Do NOT repeat
    or rephrase these QUESTIONS" and hard-cuts at 10 — so what we send must be
    question texts (never answers), already within the cut."""
    gen = _FakeGenerator([_stub_question(0)])
    avoid = [f"already asked {i}?" for i in range(10)]
    stage = GenerationStage(  # type: ignore[arg-type]
        gen, coverage_allocator=_FakeAllocator(avoid=avoid)
    )

    await stage.run(_direct_ctx(), sink=_RecordingSink())  # type: ignore[arg-type]

    sent = gen.calls[0]["avoid_questions"]
    assert sent == avoid
    assert len(sent) <= 10
    # The other slot stays empty: excluding whole topics would shrink the
    # corpus' reachable space, which is the opposite of coverage steering.
    assert "excluded_topics" not in gen.calls[0]


@pytest.mark.asyncio
async def test_allocated_subtopic_is_stamped_on_every_question() -> None:
    """D4 — the subtopic is derived from the allocated cell, never classified
    afterwards; PersistStage writes whatever is stamped here."""
    gen = _FakeGenerator([_stub_question(0), _stub_question(1)])
    stage = GenerationStage(  # type: ignore[arg-type]
        gen, coverage_allocator=_FakeAllocator(subtopic="volcanology")
    )
    ctx = _direct_ctx()

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert [q.subtopic for q in ctx.questions] == ["volcanology", "volcanology"]


@pytest.mark.asyncio
async def test_grounded_run_never_calls_the_allocator() -> None:
    """A grounded #167 run already carries its topics from the sourced facts;
    steering it would fight them, so the allocator stays untouched even when
    it is injected (D5: direct branch only)."""
    gen = _FakeGenerator([_stub_question(0, source_url="https://ex/0")])
    allocator = _FakeAllocator()
    stage = GenerationStage(gen, coverage_allocator=allocator)  # type: ignore[arg-type]
    ctx = _make_ctx(
        target_count=1, facts=[Fact(text="lava is hot", source_url="https://ex/0")]
    )

    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert allocator.calls == []
    assert "avoid_questions" not in gen.calls[0]
    assert ctx.questions[0].subtopic is None


@pytest.mark.asyncio
async def test_coverage_unavailable_propagates_instead_of_steering_blind() -> None:
    """A category whose live rows carry no subtopic means the 170.7 backfill has
    not run. Swallowing that would report "steering" while steering nothing —
    the exact silent failure #170 exists to remove."""
    from app.generation.coverage import CoverageUnavailableError

    gen = _FakeGenerator([_stub_question(0)])
    stage = GenerationStage(  # type: ignore[arg-type]
        gen, coverage_allocator=_FakeAllocator(error=CoverageUnavailableError("boom"))
    )

    with pytest.raises(CoverageUnavailableError):
        await stage.run(_direct_ctx(), sink=_RecordingSink())  # type: ignore[arg-type]
    assert gen.calls == []


@pytest.mark.asyncio
async def test_order_without_a_category_fails_loud() -> None:
    """A coverage cell is (language, category, subtopic) — with no category
    there is no cell, and a silent no-op would be indistinguishable from a
    successful steered run in the A/B report."""
    from app.generation.coverage import CoverageUnavailableError

    gen = _FakeGenerator([_stub_question(0)])
    stage = GenerationStage(gen, coverage_allocator=_FakeAllocator())  # type: ignore[arg-type]

    with pytest.raises(CoverageUnavailableError):
        await stage.run(_direct_ctx(category=None), sink=_RecordingSink())  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_seed_is_deterministic_per_order_and_steps_per_round() -> None:
    """No `--coverage-seed`: the base is the order's own prompt seed, so both
    arms of one experiment draw the same cells. The step exists because
    TopUpStage reuses this stage instance for every backfill round (#103 F5) —
    a fixed seed would re-drill the cell the batch just spent."""
    allocator = _FakeAllocator()
    stage = GenerationStage(  # type: ignore[arg-type]
        _FakeGenerator([_stub_question(0)]), coverage_allocator=allocator
    )
    other = _FakeAllocator()
    twin = GenerationStage(  # type: ignore[arg-type]
        _FakeGenerator([_stub_question(0)]), coverage_allocator=other
    )

    await stage.run(_direct_ctx(), sink=_RecordingSink())  # type: ignore[arg-type]
    await stage.run(_direct_ctx(), sink=_RecordingSink())  # type: ignore[arg-type]
    await twin.run(_direct_ctx(), sink=_RecordingSink())  # type: ignore[arg-type]

    assert allocator.calls[0][2] == other.calls[0][2]
    assert allocator.calls[1][2] == allocator.calls[0][2] + 1


@pytest.mark.asyncio
async def test_house_style_off_keeps_the_brief_and_stamps_nothing(monkeypatch) -> None:
    """#203 203.9: until the blind round, GEN_HOUSE_STYLE is off and a paid
    order must reach the generator exactly as before — same brief, no stamp."""
    from app.generation.prompt_builder import order_brief_section

    monkeypatch.delenv("GEN_HOUSE_STYLE", raising=False)
    gen = _FakeGenerator([_stub_question(1)])
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    ctx = _make_ctx(prompt="Slovenské hrady", language="sk")
    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert gen.calls[0]["order_brief"] == order_brief_section("Slovenské hrady", "sk")
    meta = ctx.questions[0].generation_metadata
    assert meta is None or "house_style" not in meta.extra


@pytest.mark.asyncio
async def test_rejected_questions_reach_the_generation_prompt() -> None:
    """#228 228.9: the list helps only if the generator actually gets it."""
    gen = _FakeGenerator([_stub_question(1)])
    ctx = _make_ctx(prompt="Slovenské hrady", language="sk")
    ctx.rejected_questions = ["Kto zjedol Bratislavský hrad?"]
    await GenerationStage(gen).run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    assert "- Kto zjedol Bratislavský hrad?" in gen.calls[0]["order_brief"]


@pytest.mark.asyncio
async def test_house_style_on_reaches_the_prompt_and_is_stamped(monkeypatch) -> None:
    """#203 203.9 "done" = every generation path proves it ran with the house
    style through a stamp on the question, and the stamp must agree with the
    prompt the generator actually got."""
    from app.generation.prompt_builder import HOUSE_STYLE_VERSION

    monkeypatch.setenv("GEN_HOUSE_STYLE", "1")
    gen = _FakeGenerator([_stub_question(1)])
    stage = GenerationStage(gen)  # type: ignore[arg-type]
    ctx = _make_ctx(prompt="Slovenské hrady", language="sk")
    await stage.run(ctx, sink=_RecordingSink())  # type: ignore[arg-type]

    brief = gen.calls[0]["order_brief"]
    assert "## HOUSE STYLE" in brief
    assert "The players live in Slovakia" in brief
    assert ctx.questions, "the stub question must survive the stage"
    meta = ctx.questions[0].generation_metadata
    assert meta is not None and meta.extra["house_style"] == HOUSE_STYLE_VERSION
