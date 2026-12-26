"""Unit tests for TopUpStage (issue #103 F5).

Why these scenarios:

- `test_no_shortfall_is_a_noop`: the common case (nothing dropped) must not
  pay for an extra generation round — asserting zero calls into the
  generation stage pins that.
- `test_backfills_shortfall_to_target`: the core contract — a pack short
  after the first pass gets topped up to `target_count` via the SAME
  generation/verification/scoring/dedup stages, not a special-cased path.
- `test_stops_at_max_rounds_above_floor`: bounded retries — a persistently
  low-yield prompt still delivers (above the floor) instead of looping
  forever or blocking on an unbounded number of LLM calls.
- `test_raises_below_floor`: the fail-loud gate — #103 F5's whole point is
  that a pack this short must NOT reach `PersistStage`/`delivered` silently.
- `test_merges_existing_before_dedup`: proves a top-up round's new batch is
  deduped against what's ALREADY accepted (not just against itself) — the
  bug this stage exists to avoid is reintroducing a near-duplicate of an
  earlier-round question.

Spent-fact exclusion (#167, founder directive 2026-09-02) — intent: **generation
must never pay for a question that dedup is guaranteed to kill.**

- `test_spent_facts_are_excluded_from_topup_pool`: the directive itself.
- `test_exhausted_fact_pool_skips_the_round`: nothing left to write on → the
  round is skipped with a loud warning and the pack delivers short, rather
  than buying a batch dedup will drop wholesale.
- `test_initial_fact_pool_is_restored_after_topup`: the filter is scoped to
  the top-up generation call; `ctx.facts` is the untouched pool everywhere
  else, so the initial round's behaviour is unchanged.
- `test_direct_generation_passes_empty_facts_through`: direct-mode orders
  carry no facts, so the filter is inert by construction.
"""

from __future__ import annotations

import math

import logging
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.orchestrator.context import OrderContext, StageResult
from app.orchestrator.stages.topup import TopUpStage
from app.sourcing.models import Fact
from quiz_shared.models.question import GenerationProvenance, Question


def _stub_question(text: str) -> Question:
    return Question(
        id=f"q_{uuid.uuid4().hex}",
        question=text,
        correct_answer="answer",
        topic="General",
        category="general",
        difficulty="medium",
    )


def _make_ctx(target_count: int, initial: int) -> OrderContext:
    ctx = OrderContext(
        order_id=uuid.uuid4(),
        prompt="famous capitals of the world",
        language="en",
        target_count=target_count,
    )
    ctx.questions = [_stub_question(f"initial {i}") for i in range(initial)]
    return ctx


class _RecordingSink:
    async def start_step(self, step: str, info: Any = None) -> int:
        return 0

    async def finish_step(self, step: str, event_id: int, info: Any = None) -> None:
        pass

    async def publish(self, event_id: int, step: str, progress: int, info: Any = None) -> None:
        pass


class _FakeGenStage:
    """Mirrors GenerationStage: OVERWRITES ctx.questions with `ctx.target_count`
    fresh questions (the shortfall, per TopUpStage's temporary retarget)."""

    name = "generating"

    def __init__(self) -> None:
        self.calls: list[int] = []
        # #167: the fact pool as the generator actually received it, per round.
        self.facts_seen: list[list[Any]] = []

    async def run(self, ctx: OrderContext, sink: Any) -> StageResult:
        self.calls.append(ctx.target_count)
        self.facts_seen.append(list(ctx.facts))
        ctx.questions = [
            _stub_question(f"round{len(self.calls)}-{i}")
            for i in range(ctx.target_count)
        ]
        return StageResult(info={"questions": len(ctx.questions)}, cost_cents=1)


class _FakeDropStage:
    """Mirrors Verification/ScoringStage: drops `drop_n` from the END of
    whatever is currently in ctx.questions (the new batch, at the point
    TopUpStage calls it)."""

    def __init__(self, name: str, drop_n: int) -> None:
        self.name = name
        self._drop_n = drop_n

    async def run(self, ctx: OrderContext, sink: Any) -> StageResult:
        keep = max(0, len(ctx.questions) - self._drop_n)
        ctx.questions = ctx.questions[:keep]
        return StageResult(info={"dropped": self._drop_n}, cost_cents=0)


class _FakeKeepStage:
    """#228: keeps only the first `keep_n` of the new batch — a gate that
    lets a fixed number through however many questions were asked for."""

    def __init__(self, name: str, keep_n: int) -> None:
        self.name = name
        self._keep_n = keep_n

    async def run(self, ctx: OrderContext, sink: Any) -> StageResult:
        ctx.questions = ctx.questions[: self._keep_n]
        return StageResult(info={}, cost_cents=0)


class _FakeHalfStage:
    """#228: keeps half of the new batch (rounded up) — the yield measured on a
    popular topic on 2026-11-04."""

    name = "scoring"

    async def run(self, ctx: OrderContext, sink: Any) -> StageResult:
        ctx.questions = ctx.questions[: math.ceil(len(ctx.questions) / 2)]
        return StageResult(info={}, cost_cents=0)


class _PassthroughDedupStage:
    """No-op dedup — records the merged batch it saw for assertions."""

    name = "dedup"

    def __init__(self) -> None:
        self.seen_batches: list[list[Question]] = []

    async def run(self, ctx: OrderContext, sink: Any) -> StageResult:
        self.seen_batches.append(list(ctx.questions))
        return StageResult(info={"kept": len(ctx.questions), "dropped": 0}, cost_cents=0)


@pytest.mark.asyncio
async def test_no_shortfall_is_a_noop() -> None:
    """target already met after the initial pass → zero top-up rounds, zero
    extra generation calls (must not pay for LLM calls it doesn't need)."""
    gen = _FakeGenStage()
    verify = _FakeDropStage("verifying", drop_n=0)
    score = _FakeDropStage("scoring", drop_n=0)
    dedup = _PassthroughDedupStage()
    stage = TopUpStage(gen, verify, score, dedup)
    ctx = _make_ctx(target_count=10, initial=10)

    result = await stage.run(ctx, _RecordingSink())

    assert gen.calls == []
    assert len(ctx.questions) == 10
    assert result.info["topup_rounds"] == 0


@pytest.mark.asyncio
async def test_backfills_shortfall_to_target() -> None:
    """A pack short by 3 gets topped up to target_count in one round."""
    gen = _FakeGenStage()
    verify = _FakeDropStage("verifying", drop_n=0)
    score = _FakeDropStage("scoring", drop_n=0)
    dedup = _PassthroughDedupStage()
    stage = TopUpStage(gen, verify, score, dedup)
    ctx = _make_ctx(target_count=10, initial=7)

    result = await stage.run(ctx, _RecordingSink())

    assert gen.calls == [3]  # asked for exactly the shortfall
    assert len(ctx.questions) == 10
    assert result.info["topup_rounds"] == 1
    assert result.info["final_count"] == 10
    # ctx.target_count must be restored to the real target after the round.
    assert ctx.target_count == 10


@pytest.mark.asyncio
async def test_stops_at_max_rounds_above_floor() -> None:
    """Verification keeps dropping 1 of every top-up batch — after 2 rounds
    (the bounded max) the pack is still short of target_count but above the
    80% floor, so it delivers rather than looping forever."""
    gen = _FakeGenStage()
    verify = _FakeDropStage("verifying", drop_n=1)
    score = _FakeDropStage("scoring", drop_n=0)
    dedup = _PassthroughDedupStage()
    stage = TopUpStage(gen, verify, score, dedup, max_rounds=2)
    ctx = _make_ctx(target_count=10, initial=6)

    result = await stage.run(ctx, _RecordingSink())

    # Round 1: shortfall=4, verify drops 1 -> +3 (9 total).
    # Round 2: shortfall=1, verify drops 1 -> +0 (still 9 total).
    assert gen.calls == [4, 1]
    assert result.info["topup_rounds"] == 2
    assert len(ctx.questions) == 9
    assert 9 >= 0.8 * 10  # above the floor — must NOT have raised


@pytest.mark.asyncio
async def test_raises_below_floor() -> None:
    """Every top-up round's batch is wiped out entirely — the pack never
    climbs off its initial low count, which sits below the 80% floor. The
    stage must fail loud instead of letting the worker mark this 'delivered'."""
    gen = _FakeGenStage()
    verify = _FakeDropStage("verifying", drop_n=999)  # drops everything
    score = _FakeDropStage("scoring", drop_n=0)
    dedup = _PassthroughDedupStage()
    stage = TopUpStage(gen, verify, score, dedup, max_rounds=2)
    ctx = _make_ctx(target_count=10, initial=5)  # 5/10 = 50% < 80% floor

    with pytest.raises(ValueError, match="pack shortfall"):
        await stage.run(ctx, _RecordingSink())

    assert len(ctx.questions) == 5  # unchanged — no top-up batch survived


@pytest.mark.asyncio
async def test_merges_existing_before_dedup() -> None:
    """Dedup must see the FULL merged list (existing + new), not just the
    new batch — otherwise a top-up round could reintroduce a near-duplicate
    of a question an earlier round already accepted."""
    gen = _FakeGenStage()
    verify = _FakeDropStage("verifying", drop_n=0)
    score = _FakeDropStage("scoring", drop_n=0)
    dedup = _PassthroughDedupStage()
    stage = TopUpStage(gen, verify, score, dedup)
    ctx = _make_ctx(target_count=10, initial=7)

    await stage.run(ctx, _RecordingSink())

    assert len(dedup.seen_batches) == 1
    assert len(dedup.seen_batches[0]) == 10  # 7 existing + 3 new, merged


# ---------------------------------------------------------------------------
# Spent-fact exclusion (#167)
# ---------------------------------------------------------------------------

_SPENT_URL = "https://en.wikipedia.org/wiki/2026_in_film"

_SPENT_FACT = Fact(
    text=(
        "Paul Thomas Anderson's One Battle After Another was released in "
        "September 2026 and stars Leonardo DiCaprio."
    ),
    source_url=_SPENT_URL,
    topic="Film",
)
_FRESH_FACT = Fact(
    text="Wicked: For Good opened in November 2026, directed by Jon M. Chu.",
    source_url=_SPENT_URL,
    topic="Film",
)


def _question_on_spent_fact() -> Question:
    return Question(
        id=f"q_{uuid.uuid4().hex}",
        question="Which actor stars in One Battle After Another?",
        correct_answer="Leonardo DiCaprio",
        topic="Film",
        category="entertainment",
        difficulty="medium",
        source_url=_SPENT_URL,
    )


@pytest.mark.asyncio
async def test_spent_facts_are_excluded_from_topup_pool() -> None:
    """The founder directive: a fact already backing a surviving question is
    not handed to the generator again. In the #167 pilot it was, and every
    question written on it died in dedup as `fact key reuse` — after its
    generation and fact-check had already been billed."""
    gen = _FakeGenStage()
    stage = TopUpStage(
        gen,
        _FakeDropStage("verifying", drop_n=0),
        _FakeDropStage("scoring", drop_n=0),
        _PassthroughDedupStage(),
    )
    ctx = _make_ctx(target_count=10, initial=8)
    ctx.questions[0] = _question_on_spent_fact()
    ctx.facts = [_SPENT_FACT, _FRESH_FACT]

    await stage.run(ctx, _RecordingSink())

    assert gen.facts_seen == [[_FRESH_FACT]]


@pytest.mark.asyncio
async def test_exhausted_fact_pool_skips_the_round(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Every remaining fact is spent → the round is skipped with a loud
    warning and the pack delivers short (above the floor), rather than paying
    for a batch dedup is guaranteed to drop in full."""
    gen = _FakeGenStage()
    stage = TopUpStage(
        gen,
        _FakeDropStage("verifying", drop_n=0),
        _FakeDropStage("scoring", drop_n=0),
        _PassthroughDedupStage(),
    )
    ctx = _make_ctx(target_count=10, initial=9)  # 9/10 is above the 80% floor
    ctx.questions[0] = _question_on_spent_fact()
    ctx.facts = [_SPENT_FACT]

    with caplog.at_level(logging.WARNING):
        result = await stage.run(ctx, _RecordingSink())

    assert gen.calls == []  # no generation paid for
    assert result.info["topup_rounds"] == 0
    assert result.info["fact_pool_exhausted"] is True
    assert len(ctx.questions) == 9  # short, but not a crash
    assert "fact pool exhausted" in caplog.text


@pytest.mark.asyncio
async def test_initial_fact_pool_is_restored_after_topup() -> None:
    """The filter is scoped to the top-up generation call only — `ctx.facts`
    is the full sourced pool before and after, so the initial round (which
    runs before this stage) is untouched by construction."""
    gen = _FakeGenStage()
    stage = TopUpStage(
        gen,
        _FakeDropStage("verifying", drop_n=0),
        _FakeDropStage("scoring", drop_n=0),
        _PassthroughDedupStage(),
    )
    ctx = _make_ctx(target_count=10, initial=8)
    ctx.questions[0] = _question_on_spent_fact()
    pool = [_SPENT_FACT, _FRESH_FACT]
    ctx.facts = pool

    await stage.run(ctx, _RecordingSink())

    assert ctx.facts == pool


@pytest.mark.asyncio
async def test_direct_generation_passes_empty_facts_through() -> None:
    """Direct-generation orders source no facts (#153 Phase 0.4), so the
    exclusion is inert: the generator still sees an empty pool and the round
    runs normally. Pins that #167 cannot starve the direct path."""
    gen = _FakeGenStage()
    stage = TopUpStage(
        gen,
        _FakeDropStage("verifying", drop_n=0),
        _FakeDropStage("scoring", drop_n=0),
        _PassthroughDedupStage(),
    )
    ctx = _make_ctx(target_count=10, initial=7)
    ctx.direct_generation = True
    ctx.facts = []

    result = await stage.run(ctx, _RecordingSink())

    assert gen.calls == [3]
    assert gen.facts_seen == [[]]
    assert ctx.facts == []
    assert result.info["final_count"] == 10
    assert result.info["fact_pool_exhausted"] is False


# ── #182 incremental delivery ────────────────────────────────────────────────
# Intent: a player can start on the first small batch while the rest keeps
# generating. The contract is (1) the first round is small, later rounds are
# chunk-sized, (2) every round's accepted tail is persisted immediately and
# locked, (3) a retried attempt resumes on what was already delivered instead
# of regenerating or duplicating it, (4) the run ends by closing the pack.


class _FakePersistStage:
    name = "persisting"

    def __init__(self, existing: list[Question] | None = None) -> None:
        self.existing = existing or []
        self.batches: list[list[Question]] = []
        self.locked_seen: list[int] = []
        self.finalized: str | None = None
        self.factcheck_recorded = 0
        self.pack = SimpleNamespace(id=uuid.uuid4())

    async def load_existing(self, ctx: OrderContext):
        if not self.existing:
            return None
        ctx.questions = list(self.existing)
        ctx.locked_count = len(self.existing)
        return self.pack

    async def persist_batch(self, ctx: OrderContext, new_questions: list[Question]):
        self.batches.append(list(new_questions))
        self.locked_seen.append(ctx.locked_count)
        return self.pack

    async def record_factcheck(self, ctx: OrderContext) -> None:
        # #256.3: called for a round that persisted no batch.
        self.factcheck_recorded += 1

    async def finalize(self, ctx: OrderContext, status: str):
        self.finalized = status
        return self.pack


class _CountingSink(_RecordingSink):
    def __init__(self) -> None:
        self.steps: list[tuple[str, Any]] = []
        self.published: list[tuple[str, int]] = []

    async def start_step(self, step: str, info: Any = None) -> int:
        self.steps.append((step, info))
        return len(self.steps)

    async def publish(self, event_id: int, step: str, progress: int, info: Any = None) -> None:
        self.published.append((step, progress))


def _incremental_stage(persist: _FakePersistStage, gen: _FakeGenStage, **kw) -> TopUpStage:
    return TopUpStage(
        gen,
        _FakeDropStage("verifying", 0),
        _FakeDropStage("scoring", 0),
        _PassthroughDedupStage(),
        persist_stage=persist,
        batch_schedule=(1, 2, 4, 8),
        **kw,
    )


@pytest.mark.asyncio
async def test_incremental_persists_every_round_and_closes_the_pack() -> None:
    gen = _FakeGenStage()
    persist = _FakePersistStage()
    sink = _CountingSink()
    ctx = _make_ctx(target_count=30, initial=0)

    result = await _incremental_stage(persist, gen).run(ctx, sink)

    # Ramp 1 → 2 → 4 → 8 → 8 → rest (founder 2026-09-18): the very first
    # question is playable after one generation + one verification.
    assert gen.calls == [1, 2, 4, 8, 8, 7]
    # Each round's new tail was written right away …
    assert [len(b) for b in persist.batches] == [1, 2, 4, 8, 8, 7]
    # … on top of what was already locked (nothing rewritten).
    assert persist.locked_seen == [0, 1, 3, 7, 15, 23]
    assert ctx.locked_count == 30
    assert persist.finalized == "complete"
    assert result.info["pack"] is persist.pack
    # A `round` step per persisted batch carries the playable count.
    rounds = [info for step, info in sink.steps if step == "round"]
    assert [r["ready"] for r in rounds] == [1, 3, 7, 15, 23, 30]
    assert sink.published[-1] == ("round", 99)


@pytest.mark.asyncio
async def test_incremental_resume_continues_from_persisted_questions() -> None:
    """An ARQ retry / manual retry must NOT regenerate what a player may
    already be playing: existing pack questions are loaded as the locked
    prefix and only the shortfall is generated."""
    existing = [_stub_question(f"delivered {i}") for i in range(12)]
    gen = _FakeGenStage()
    persist = _FakePersistStage(existing=existing)
    ctx = _make_ctx(target_count=30, initial=0)

    await _incremental_stage(persist, gen).run(ctx, _CountingSink())

    # No ramp on resume — the player already has a playable prefix.
    assert gen.calls == [8, 8, 2]
    assert persist.locked_seen == [12, 20, 28]
    assert ctx.questions[:12] == existing
    assert persist.finalized == "complete"


@pytest.mark.asyncio
async def test_incremental_round_budget_scales_with_chunking() -> None:
    """`max_rounds` keeps meaning "extra rounds": a 30-pack on the 1/2/4/8
    ramp needs 6 rounds on its own, so a lossy pipeline still gets its two
    retries on top instead of failing the floor after 2 rounds."""
    gen = _FakeGenStage()
    persist = _FakePersistStage()
    ctx = _make_ctx(target_count=30, initial=0)
    stage = TopUpStage(
        gen,
        _FakeDropStage("verifying", 2),
        _FakeDropStage("scoring", 0),
        _PassthroughDedupStage(),
        persist_stage=persist,
        batch_schedule=(1, 2, 4, 8),
        max_rounds=2,
    )

    await stage.run(ctx, _CountingSink())

    assert len(gen.calls) <= 8
    assert len(ctx.questions) >= 24  # above the 80 % floor
    assert persist.finalized == "complete"


@pytest.mark.asyncio
async def test_incremental_floor_failure_keeps_pack_open_for_retry() -> None:
    """Below the floor the stage still raises (fail loud), but it must not
    close the pack: the retry resumes on it, and the worker's failure path
    decides between `generating` (retry pending) and `failed` (final)."""
    gen = _FakeGenStage()
    persist = _FakePersistStage()
    ctx = _make_ctx(target_count=30, initial=0)
    stage = TopUpStage(
        gen,
        # #228: one survivor per round, however much is asked, so even the
        # adaptive over-ask cannot reach the floor in the scheduled rounds.
        _FakeKeepStage("verifying", 1),
        _FakeDropStage("scoring", 0),
        _PassthroughDedupStage(),
        persist_stage=persist,
        batch_schedule=(1, 2, 4, 8),
        max_rounds=0,
    )

    with pytest.raises(ValueError, match="pack shortfall"):
        await stage.run(ctx, _CountingSink())

    assert persist.finalized is None
    assert persist.batches, "rounds that did survive were persisted before the floor check"


@pytest.mark.parametrize("schedule", [None, (), (0, 2)])
def test_incremental_requires_a_valid_batch_schedule(schedule) -> None:
    with pytest.raises(ValueError, match="batch_schedule"):
        TopUpStage(
            _FakeGenStage(),
            _FakeDropStage("verifying", 0),
            _FakeDropStage("scoring", 0),
            _PassthroughDedupStage(),
            persist_stage=_FakePersistStage(),
            batch_schedule=schedule,
        )


def test_corpus_cli_walk_is_untouched_by_the_ramp() -> None:
    """Regression guard for the corpus generator (founder 2026-09-18: it
    finally works well, no regressions): without a persist stage TopUpStage
    is the classic backfill-only loop — one full-size initial pass happens
    outside it, and it never chunks, persists or closes anything."""
    gen = _FakeGenStage()
    stage = TopUpStage(gen, _FakeDropStage("verifying", 0), _FakeDropStage("scoring", 0), _PassthroughDedupStage())
    ctx = _make_ctx(target_count=30, initial=27)

    import asyncio

    asyncio.run(stage.run(ctx, _RecordingSink()))

    assert gen.calls == [3]
    assert ctx.locked_count == 0


# ── #228 — a customer pack must reach what was bought ─────────────────────────


def _adaptive_stage(persist, gen, gate, **kw) -> TopUpStage:
    return TopUpStage(
        gen,
        _FakeDropStage("verifying", 0),
        gate,
        _PassthroughDedupStage(),
        persist_stage=persist,
        batch_schedule=(1, 2, 4, 8),
        **kw,
    )


@pytest.mark.asyncio
async def test_lossy_gates_still_fill_the_pack_by_asking_for_more() -> None:
    """Measured 2026-11-04: about half of a round survives the gates, and
    asking only for the need left a paid 30-pack at 24. With the same loss the
    pack must now reach 30 — the generator is asked for more, never the gates
    loosened."""
    gen = _FakeGenStage()
    persist = _FakePersistStage()
    ctx = _make_ctx(target_count=30, initial=0)

    result = await _adaptive_stage(persist, gen, _FakeHalfStage()).run(ctx, _CountingSink())

    assert len(ctx.questions) == 30
    assert persist.finalized == "complete"
    # First round unchanged: the first question still comes as fast as before.
    assert gen.calls[0] == 1
    # Later rounds over-ask, bounded by the per-call cap.
    assert any(asked > wanted for asked, wanted in zip(gen.calls[1:], (2, 4, 8, 8, 8)))
    assert max(gen.calls) <= 16
    assert result.info["survived_total"] >= 30


@pytest.mark.asyncio
async def test_extra_survivors_are_trimmed_to_what_was_bought() -> None:
    """Over-asking can overshoot; the pack holds exactly the bought count and
    the overshoot is counted (it feeds the surplus-to-corpus step later)."""
    gen = _FakeGenStage()
    persist = _FakePersistStage()
    ctx = _make_ctx(target_count=10, initial=0)
    # Round 1 loses its only question, so round 2 over-asks 4x into a gate
    # that then lets everything through.
    gate = _FakeKeepStage("scoring", 0)
    stage = _adaptive_stage(persist, gen, gate)

    gen_run = gen.run

    async def _gen_then_open(ctx, sink):
        result = await gen_run(ctx, sink)
        if len(gen.calls) > 1:
            gate._keep_n = 100
        return result

    gen.run = _gen_then_open  # type: ignore[method-assign]
    result = await stage.run(ctx, _CountingSink())

    assert len(ctx.questions) == 10
    assert sum(len(b) for b in persist.batches) == 10
    assert result.info["surplus"] > 0


@pytest.mark.asyncio
async def test_time_budget_ends_on_what_is_persisted() -> None:
    """A slow order must not be killed mid-round by the stage timeout: after
    the budget no new round starts, and the floor check decides (and says
    why)."""
    gen = _FakeGenStage()
    persist = _FakePersistStage()
    ctx = _make_ctx(target_count=30, initial=0)
    ticks = iter(range(0, 10_000, 100))
    stage = _adaptive_stage(
        persist,
        gen,
        _FakeDropStage("scoring", 0),
        time_budget_s=250,
        clock=lambda: next(ticks),
    )

    with pytest.raises(ValueError, match="time budget reached"):
        await stage.run(ctx, _CountingSink())

    assert persist.batches, "what was generated before the budget stays playable"
    assert persist.finalized is None


class _BlockedGenStage:
    """Generation whose provider keeps blocking its own output."""

    name = "generating"

    def __init__(self, message: str = "400 Output blocked by content filtering policy"):
        self._message = message

    async def run(self, ctx: OrderContext, sink: Any) -> StageResult:
        raise RuntimeError(self._message)


def _blocked_stage(gen, **kwargs) -> TopUpStage:
    return TopUpStage(
        gen,
        _FakeDropStage("verifying", drop_n=0),
        _FakeDropStage("scoring", drop_n=0),
        _PassthroughDedupStage(),
        **kwargs,
    )


@pytest.mark.asyncio
async def test_blocked_topup_keeps_the_questions_already_accepted() -> None:
    """fresh-topup 2026-12-23: five Slovak questions had passed every gate when
    the top-up call was blocked, and all five were thrown away with it."""
    ctx = _make_ctx(target_count=15, initial=5)
    accepted = list(ctx.questions)

    result = await _blocked_stage(_BlockedGenStage(), floor_fraction=0).run(
        ctx, _RecordingSink()
    )

    assert ctx.questions == accepted
    assert ctx.target_count == 15
    # Short because of a block, not because the week was thin: the report says so.
    assert ctx.generation_blocked is True
    assert result.info["generation_blocked"] is True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("initial", "floor", "message"),
    [
        (0, 0, "400 Output blocked by content filtering policy"),
        (5, 0.8, "400 Output blocked by content filtering policy"),
        (5, 0, "You have no credits remaining"),
    ],
    ids=["nothing-accepted", "below-the-floor", "another-failure"],
)
async def test_blocked_topup_still_fails_loud(initial, floor, message) -> None:
    """An empty result, a pack under its floor and any other provider failure
    must never pass for a finished run."""
    ctx = _make_ctx(target_count=15, initial=initial)

    with pytest.raises((RuntimeError, ValueError)):
        await _blocked_stage(_BlockedGenStage(message), floor_fraction=floor).run(
            ctx, _RecordingSink()
        )


# ── #228 228.4 — the last seats from the library ─────────────────────────────
# Intent (founder 2026-11-05): "ideálne by sa fakt nemalo dopĺňať". The library
# completes a pack that would be delivered short, never replaces generation,
# never rescues a pack below the floor, and never breaks a deliverable order.


class _FakeLibrary:
    def __init__(self, count: int = 0, exc: Exception | None = None) -> None:
        self.found = [_stub_question(f"library {i}") for i in range(count)]
        self.exc = exc
        self.calls = 0

    async def find(self, ctx: OrderContext) -> list[Question]:
        self.calls += 1
        if self.exc:
            raise self.exc
        return self.found


def _short_stage(persist, library, survive: int, **kw) -> TopUpStage:
    """A 10-pack whose single round keeps `survive` questions."""
    return TopUpStage(
        _FakeGenStage(),
        _FakeKeepStage("verifying", survive),
        _FakeDropStage("scoring", 0),
        _PassthroughDedupStage(),
        persist_stage=persist,
        batch_schedule=(10,),
        max_rounds=0,
        library_fill=library,
        **kw,
    )


@pytest.mark.asyncio
async def test_library_fills_only_the_missing_seats_with_copies() -> None:
    library, persist = _FakeLibrary(5), _FakePersistStage()
    ctx = _make_ctx(target_count=10, initial=0)

    result = await _short_stage(persist, library, 8).run(ctx, _CountingSink())

    assert len(ctx.questions) == ctx.locked_count == 10
    assert result.info["from_library"] == 2
    saved = persist.batches[-1]
    # Copies: the approved corpus row keeps its id and stays in the library.
    assert [q.question for q in saved] == ["library 0", "library 1"]
    assert not {q.id for q in saved} & {q.id for q in library.found}
    assert persist.finalized == "complete"


@pytest.mark.asyncio
async def test_library_is_not_touched_when_the_pack_is_full() -> None:
    library = _FakeLibrary(5)
    ctx = _make_ctx(target_count=10, initial=0)
    await _short_stage(_FakePersistStage(), library, 10).run(ctx, _CountingSink())
    assert library.calls == 0


@pytest.mark.asyncio
async def test_library_never_rescues_a_pack_below_the_floor() -> None:
    """Such an order is retried; its seats stay free for own questions."""
    library, persist = _FakeLibrary(10), _FakePersistStage()
    ctx = _make_ctx(target_count=10, initial=0)
    with pytest.raises(ValueError, match="pack shortfall"):
        await _short_stage(persist, library, 5).run(ctx, _CountingSink())
    assert library.calls == 0
    assert sum(len(b) for b in persist.batches) == 5


@pytest.mark.asyncio
async def test_library_fault_still_delivers_the_pack() -> None:
    persist = _FakePersistStage()
    ctx = _make_ctx(target_count=10, initial=0)
    stage = _short_stage(persist, _FakeLibrary(exc=RuntimeError("db down")), 8)
    result = await stage.run(ctx, _CountingSink())
    assert len(ctx.questions) == 8
    assert result.info["from_library"] == 0
    assert persist.finalized == "complete"


@pytest.mark.asyncio
async def test_slow_library_still_delivers_the_pack(monkeypatch) -> None:
    import asyncio

    monkeypatch.setattr("app.orchestrator.stages.topup.LIBRARY_FILL_TIMEOUT_S", 0.01)
    library, persist = _FakeLibrary(5), _FakePersistStage()

    async def _never(ctx):
        await asyncio.Event().wait()

    library.find = _never  # type: ignore[method-assign]
    ctx = _make_ctx(target_count=10, initial=0)
    await _short_stage(persist, library, 8).run(ctx, _CountingSink())
    assert len(ctx.questions) == 8
    assert persist.finalized == "complete"


@pytest.mark.asyncio
async def test_library_is_skipped_when_the_stage_is_almost_out_of_time() -> None:
    """The extra must not push a deliverable order over the stage timeout."""
    library, persist = _FakeLibrary(5), _FakePersistStage()
    ticks = iter(range(0, 10_000, 100))
    ctx = _make_ctx(target_count=10, initial=0)
    stage = _short_stage(
        persist, library, 8, library_deadline_s=50, clock=lambda: next(ticks)
    )
    await stage.run(ctx, _CountingSink())
    assert library.calls == 0
    assert persist.finalized == "complete"


# ── #228 228.9 — a rejected question must not come back reworded ──────────────


class _RejectedSeenGenStage(_FakeGenStage):
    def __init__(self) -> None:
        super().__init__()
        self.rejected_seen: list[list[str]] = []

    async def run(self, ctx: OrderContext, sink: Any) -> StageResult:
        self.rejected_seen.append(list(ctx.rejected_questions))
        return await super().run(ctx, sink)


@pytest.mark.asyncio
async def test_next_round_is_told_what_the_gates_rejected() -> None:
    """Trial 2026-12-26: later rounds knew only the accepted questions, so a
    rejected fact was tried again until one wording slipped through."""
    gen = _RejectedSeenGenStage()
    ctx = _make_ctx(target_count=6, initial=0)

    await _adaptive_stage(_FakePersistStage(), gen, _FakeHalfStage()).run(
        ctx, _CountingSink()
    )

    # Round 1 asks for one and keeps it, round 2 asks for two and loses one.
    assert gen.rejected_seen[:3] == [[], [], ["round2-1"]]
    accepted = {q.question for q in ctx.questions}
    assert not accepted & set(ctx.rejected_questions)


@pytest.mark.asyncio
async def test_unchecked_and_surplus_questions_are_not_called_rejected() -> None:
    """A fact-check outage or a pack that is already full says nothing about
    the question; barring its fact would only narrow the topic for no reason."""

    class _OutageOnce:
        name = "verifying"
        done = False

        async def run(self, ctx: OrderContext, sink: Any) -> StageResult:
            if not self.done:
                self.done = True
                for q in ctx.questions:
                    q.generation_metadata = GenerationProvenance(
                        extra={"held_for_review": True}
                    )
                ctx.questions = []
            return StageResult(info={}, cost_cents=0)

    gen = _FakeGenStage()
    stage = TopUpStage(
        gen,
        _OutageOnce(),
        _FakeDropStage("scoring", 0),
        _PassthroughDedupStage(),
        persist_stage=_FakePersistStage(),
        batch_schedule=(1, 2, 4),
    )
    ctx = _make_ctx(target_count=4, initial=0)
    await stage.run(ctx, _CountingSink())

    assert sum(gen.calls) > 5  # one lost to the outage, some trimmed as surplus
    assert ctx.rejected_questions == []


@pytest.mark.asyncio
async def test_a_round_that_lost_everything_is_still_logged() -> None:
    """The survival share of real orders decides whether PACK_DEEPEN is needed;
    a log without the empty rounds would hide exactly the topics it is for."""

    class _FirstRoundLost:
        name = "scoring"
        done = False

        async def run(self, ctx: OrderContext, sink: Any) -> StageResult:
            if not self.done:
                self.done = True
                ctx.questions = []
            return StageResult(info={}, cost_cents=0)

    sink = _CountingSink()
    ctx = _make_ctx(target_count=3, initial=0)
    result = await _adaptive_stage(
        _FakePersistStage(), _FakeGenStage(), _FirstRoundLost()
    ).run(ctx, sink)

    rounds = [info for step, info in sink.steps if step == "round"]
    assert (rounds[0]["asked"], rounds[0]["survived"], rounds[0]["ready"]) == (1, 0, 0)
    assert sum(r["asked"] for r in rounds) == result.info["asked_total"]
