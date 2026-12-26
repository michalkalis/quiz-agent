"""TopUpStage — backfills a pack toward target_count, fails loud below a floor
(issue #103 F5).

Best-of-N generation returns at most `count` questions, and each downstream
stage (`VerificationStage`, `ScoringStage`, `DedupStage`) only ever *drops*
questions — nothing tops the batch back up. Before this stage, a pack that
lost questions to verification/scoring/dedup silently delivered short:
`PersistStage` wrote `actual_count = len(ctx.questions)` and the worker
marked the order `delivered` unconditionally, with no client-visible signal
of the shortfall.

This stage re-runs generation → dedup → verification → scoring for just the
shortfall, up to `max_rounds` extra rounds, merging survivors into
`ctx.questions` before dedup each time (the merged list — not just the new
batch — goes through `DedupStage` again so a top-up round can't reintroduce
a duplicate of an already-accepted question). If the pack is still below
`FLOOR_FRACTION * target_count` after every round, it raises instead of
letting the worker mark the order `delivered` — the acceptance bar
(`app/worker/tasks.py`) is "fail loud, don't ship a silently short pack".

Dedup runs before verify/score (perf fix, 2026-08): DedupStage never drops a
question it has already accepted in an earlier round — the corpus/gold data
it reads is unchanged for the life of an order, so it is idempotent on the
same input. That means the merged list's already-accepted prefix always
survives dedup unchanged, so only the new (dedup-filtered) batch needs to
pay for verify/score each round, not the whole merged list.

Spent facts are excluded from each round's fact pool (#167, founder directive
2026-09-02): a fact already backing a surviving question can only produce a
question dedup will drop as same-fact reuse, so feeding it to the generator
again buys a guaranteed-dead question at full generation + fact-check price.
See `app.orchestrator.stages.spent_facts` for the predicate, which mirrors
DedupStage's own same-fact logic. The initial round is untouched (no kept
questions exist yet, so nothing is spent).
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
from collections.abc import Callable

from app import llm_usage
from app.generation.advanced_generator import is_output_blocked
from app.orchestrator.context import OrderContext, StageResult
from app.orchestrator.progress_sink import ProgressSink
from app.orchestrator.stages.dedup import DEFAULT_FACT_JACCARD_THRESHOLD
from app.orchestrator.stages.library_fill import LibraryFill, pack_copy
from app.orchestrator.stages.spent_facts import filter_spent_facts
from app.orchestrator.stages.strictness import NO_STRICTNESS, Strictness
from app.orchestrator.stages.subthemes import stamp_of

logger = logging.getLogger(__name__)

# Below this fraction of target_count, the order fails outright rather than
# delivering short. 80% is the floor #103 F5 calls out: a 10-question pack
# that comes back with 7 questions after two top-up rounds is still a
# materially incomplete product a customer paid full price for; below that
# the fix is a fresh generation attempt (a manual/auto retry), not a
# quietly-smaller pack.
FLOOR_FRACTION = 0.8

# Bounded so a persistently low-yield prompt (e.g. an obscure topic that
# keeps failing verification) can't loop the worker indefinitely — two extra
# rounds gives every question in the shortfall two more tries at surviving
# verification/scoring/dedup before the floor check decides the outcome.
MAX_TOPUP_ROUNDS = 2

# #228 (founder 2026-11-05: "radšej viac než menej") — a customer round asks
# the generator for more questions than it needs, scaled by how many of the
# order's own questions have survived the gates so far. Measured 2026-11-04:
# about half survive on a popular topic, fewer on a narrow one; asking for the
# bare need left "Harry Potter" at 24/30 and a narrow topic at 16/30. The
# floor keeps one unlucky round from asking for the whole pack 10x over; the
# cap bounds a single generation call.
MIN_SURVIVAL_RATE = 0.25
DEFAULT_MAX_ASK = 16

# #228 228.2: a round of at least this many questions that keeps less than this
# share means the sub-themes are running dry. A popular topic keeps about half
# (measured 2026-11-04); a smaller round says nothing about the topic.
DEEPEN_BELOW_SURVIVAL = 0.4
DEEPEN_MIN_ASKED = 4
# #228 228.4: longest the pack waits for library questions.
LIBRARY_FILL_TIMEOUT_S = 60.0


def _never_checked(q) -> bool:
    """Withheld because the fact-check was unavailable, not judged bad."""
    meta = q.generation_metadata
    return meta is not None and bool(meta.extra.get("held_for_review"))


async def _run_substage(stage, ctx: OrderContext, sink: ProgressSink) -> StageResult:
    """Run one inner sub-stage with `llm_usage.current_stage` pointed at its
    own name (#153 Phase 0.5) — without this, every LLM call inside a top-up
    round would attribute to "topup" instead of generation/verify/scoring,
    exactly like the main walk."""
    token = llm_usage.current_stage.set(stage.name)
    try:
        return await stage.run(ctx, sink)
    finally:
        llm_usage.current_stage.reset(token)


class TopUpStage:
    """Backfills `ctx.questions` toward `ctx.target_count`; fails below the floor."""

    name = "topup"

    def __init__(
        self,
        generation_stage,
        verification_stage,
        scoring_stage,
        dedup_stage,
        floor_fraction: float = FLOOR_FRACTION,
        max_rounds: int = MAX_TOPUP_ROUNDS,
        answerability_stage=None,
        composition_stage=None,
        strictness: Strictness | None = None,
        persist_stage=None,
        batch_schedule: tuple[int, ...] | list[int] | None = None,
        max_ask: int = DEFAULT_MAX_ASK,
        time_budget_s: float | None = None,
        clock: Callable[[], float] = time.monotonic,
        language_stage=None,
        deepen: bool = False,
        library_fill: LibraryFill | None = None,
        library_deadline_s: float | None = None,
    ) -> None:
        # #170 D6 — the same per-category profile DedupStage consults, so the
        # spent-fact filter and the dedup content check read ONE value (the
        # `spent_facts` ↔ `dedup` mirror stays identical). Only the corpus
        # CLI injects it; the customer-pack worker leaves the default.
        self._strictness = strictness if strictness is not None else NO_STRICTNESS
        self._generation_stage = generation_stage
        self._verification_stage = verification_stage
        self._scoring_stage = scoring_stage
        self._dedup_stage = dedup_stage
        # #135 D10 — optional; when present, top-up rounds re-apply the
        # round-trip check to the new tail, mirroring the main walk's
        # dedup → answerability → verify → score order.
        self._answerability_stage = answerability_stage
        # #153 Phase 0.1 — optional; batch-composition caps (per-topic, T/F)
        # are batch-level properties, so unlike verify/score they re-run on
        # the FULL merged set after each round, not just the new tail.
        self._composition_stage = composition_stage
        self._floor_fraction = floor_fraction
        self._max_rounds = max_rounds
        # #182 incremental delivery: when a persist stage is given, this stage
        # IS the whole generation walk — no initial full-size pass precedes
        # it. Round i asks for `batch_schedule[i]` questions (last value
        # repeats), each round's accepted tail is persisted immediately, and
        # `max_rounds` then means "extra rounds beyond the ones the schedule
        # needs". The ramp starts at 1 so the first question reaches the
        # player as soon as one generation + one verification finish.
        self._persist_stage = persist_stage
        self._batch_schedule = tuple(batch_schedule or ())
        if persist_stage is not None and (
            not self._batch_schedule or any(n < 1 for n in self._batch_schedule)
        ):
            raise ValueError("incremental TopUpStage needs a batch_schedule of sizes >= 1")
        # #228: adaptive asks and the round-start time budget apply only to the
        # incremental (customer) walk; the corpus CLI walk is unchanged.
        self._max_ask = max(1, max_ask)
        self._time_budget_s = time_budget_s
        self._clock = clock
        # PACK_LANGUAGE_FIX: incremental walk only — fixes each round's tail
        # right before it is persisted (saved questions never change).
        self._language_stage = language_stage
        # #228, incremental walk only: ask for new angles after a poor round
        # (PACK_DEEPEN) and fill the last seats from the library
        # (PACK_LIBRARY_FILL).
        self._deepen = deepen
        self._library_fill = library_fill
        self._library_deadline_s = library_deadline_s

    def _batch_size(self, round_index: int, resumed: bool) -> int:
        # A resumed attempt already has a playable prefix — skip the ramp.
        if resumed:
            return self._batch_schedule[-1]
        return self._batch_schedule[min(round_index, len(self._batch_schedule) - 1)]

    def _scheduled_rounds(self, remaining: int, resumed: bool) -> int:
        rounds = 0
        while remaining > 0:
            remaining -= self._batch_size(rounds, resumed)
            rounds += 1
        return rounds

    def _ask_size(self, wanted: int, asked: int, survived: int) -> int:
        """#228: questions to generate for `wanted` survivors. The first round
        has no evidence yet and asks for exactly what it wants, so the first
        question still reaches the player as fast as before (#182)."""
        if asked == 0:
            return wanted
        rate = max(survived / asked, MIN_SURVIVAL_RATE)
        return max(wanted, min(math.ceil(wanted / rate), self._max_ask))

    async def _emit_round(
        self,
        sink: ProgressSink,
        ctx: OrderContext,
        rounds: int,
        asked: int | None = None,
        survived: int | None = None,
        language_fix: dict | None = None,
    ) -> None:
        """One `round` step per round so the order's step log / SSE
        (and the client's progress bar via `job.progress`) track how many
        questions are playable, not just which stage is running."""
        target = max(ctx.target_count, 1)
        info = {"round": rounds, "ready": ctx.locked_count, "target": target}
        if asked is not None:
            # #228 analytics: per-round yield, to tune the ask from real orders.
            info["asked"] = asked
            info["survived"] = survived
        if language_fix:
            # The round's language-fix counts, kept in generation_jobs.step_log.
            info["language_fix"] = language_fix
        event_id = await sink.start_step("round", info=info)
        await sink.finish_step("round", event_id, info=info)
        await sink.publish(
            event_id, "round", min(int(ctx.locked_count / target * 100), 99), info=info
        )

    async def _fill_from_library(
        self, ctx: OrderContext, sink: ProgressSink, rounds: int, elapsed: float
    ) -> None:
        """#228 228.4: seat fitting approved questions on the free places.
        Finding them is an extra: a fault or a slow answer leaves the pack as
        it is."""
        if self._library_deadline_s is not None and elapsed > self._library_deadline_s:
            logger.warning(
                "library fill order_id=%s skipped: no time left", ctx.order_id
            )
            return
        own = ctx.questions
        try:
            async with asyncio.timeout(LIBRARY_FILL_TIMEOUT_S):
                found = await self._library_fill.find(ctx)
                if not found:
                    return
                # Same duplicate checks and caps as a generated round. Quality
                # and fact checks were passed when the question was approved.
                ctx.questions = own + found
                await _run_substage(self._dedup_stage, ctx, sink)
                if self._composition_stage is not None:
                    await _run_substage(self._composition_stage, ctx, sink)
                fitting = ctx.questions[len(own):]
        except Exception:
            logger.warning(
                "library fill order_id=%s failed, the pack stays short",
                ctx.order_id,
                exc_info=True,
            )
            return
        finally:
            ctx.questions = own
        copies = [pack_copy(q) for q in fitting[: ctx.target_count - len(own)]]
        if not copies:
            return
        ctx.questions = own + copies
        await self._persist_stage.persist_batch(ctx, copies)
        ctx.locked_count = len(ctx.questions)
        await self._emit_round(sink, ctx, rounds)

    async def run(self, ctx: OrderContext, sink: ProgressSink) -> StageResult:
        target = ctx.target_count
        cost_cents = 0
        rounds = 0
        incremental = self._persist_stage is not None
        pack = None
        max_rounds = self._max_rounds
        resumed = False
        if incremental:
            # Resume: a retried attempt keeps what the previous one delivered.
            pack = await self._persist_stage.load_existing(ctx)
            resumed = bool(ctx.questions)
            max_rounds = (
                self._scheduled_rounds(target - len(ctx.questions), resumed)
                + self._max_rounds
            )
        # Recomputed from the FULL pool each round rather than shrunk in place:
        # later stages (composition caps) can drop a survivor, which un-spends
        # its fact, and only a recompute against the current `ctx.questions`
        # stays in step with what dedup will actually compare against.
        original_facts = ctx.facts
        exhausted = False
        out_of_time = False
        asked_total = 0
        survived_total = 0
        surplus = 0
        started = self._clock()

        while len(ctx.questions) < target and rounds < max_rounds:
            shortfall = target - len(ctx.questions)
            wanted = shortfall
            if incremental:
                wanted = min(shortfall, self._batch_size(rounds, resumed))
                shortfall = self._ask_size(wanted, asked_total, survived_total)
                if (
                    self._time_budget_s is not None
                    and rounds > 0
                    and self._clock() - started >= self._time_budget_s
                ):
                    # End on what is persisted rather than being killed by the
                    # stage timeout mid-round; the floor check below decides.
                    out_of_time = True
                    break
            survivors_so_far = ctx.questions
            n_old = len(survivors_so_far)
            original_target = ctx.target_count
            round_facts = original_facts
            if original_facts:
                round_facts, spent = filter_spent_facts(
                    original_facts,
                    survivors_so_far,
                    fact_jaccard_threshold=self._strictness.fact_for(
                        ctx.category, DEFAULT_FACT_JACCARD_THRESHOLD
                    ),
                )
                logger.info(
                    "TopUpStage round=%d fact pool: %d spent, %d remain",
                    rounds + 1,
                    spent,
                    len(round_facts),
                )
                if not round_facts:
                    logger.warning(
                        "TopUpStage round=%d skipped: fact pool exhausted — "
                        "top-up round would only produce dedup-doomed "
                        "questions (%d/%d facts already spent)",
                        rounds + 1,
                        spent,
                        len(original_facts),
                    )
                    exhausted = True
                    break
            ctx.target_count = shortfall
            ctx.facts = round_facts
            try:
                cost_cents += (
                    await _run_substage(self._generation_stage, ctx, sink)
                ).cost_cents
            except Exception as exc:
                # Corpus walk only: a paid order's failed attempt is retried by
                # the worker and resumes from what it already persisted.
                if incremental or not survivors_so_far or not is_output_blocked(exc):
                    raise
                logger.warning(
                    "TopUpStage round=%d blocked by the provider, keeping the "
                    "%d questions accepted so far: %s",
                    rounds + 1,
                    n_old,
                    exc,
                )
                ctx.questions = survivors_so_far
                ctx.generation_blocked = True
                break
            finally:
                ctx.target_count = original_target
                ctx.facts = original_facts

            # Merge before dedup so a top-up round can't reintroduce a
            # near-duplicate of a question already accepted in an earlier
            # round or the initial pass.
            ctx.questions = survivors_so_far + ctx.questions
            cost_cents += (await _run_substage(self._dedup_stage, ctx, sink)).cost_cents

            # DedupStage is idempotent on already-accepted survivors (see
            # module docstring), so the surviving list's first `n_old`
            # entries are exactly `survivors_so_far`, unchanged. Only the new
            # (now dedup-filtered) tail needs to pay for verify/score.
            old_kept = ctx.questions[:n_old]
            ctx.questions = ctx.questions[n_old:]
            judged = ctx.questions
            if self._answerability_stage is not None:
                cost_cents += (
                    await _run_substage(self._answerability_stage, ctx, sink)
                ).cost_cents
            cost_cents += (
                await _run_substage(self._verification_stage, ctx, sink)
            ).cost_cents
            cost_cents += (
                await _run_substage(self._scoring_stage, ctx, sink)
            ).cost_cents
            if incremental:
                # Not the dedup drops before (their twin is already listed) nor
                # the composition caps after (a sound question, one too many).
                passed_ids = {q.id for q in ctx.questions}
                ctx.rejected_questions += [
                    q.question
                    for q in judged
                    if q.id not in passed_ids and not _never_checked(q)
                ]
            ctx.questions = old_kept + ctx.questions
            if self._composition_stage is not None:
                cost_cents += (
                    await _run_substage(self._composition_stage, ctx, sink)
                ).cost_cents
            rounds += 1
            if incremental:
                survived = len(ctx.questions) - n_old
                asked_total += shortfall
                survived_total += max(survived, 0)
                if (
                    self._deepen
                    and shortfall >= DEEPEN_MIN_ASKED
                    and survived < shortfall * DEEPEN_BELOW_SURVIVAL
                ):
                    ctx.deepen_requested = True
                if len(ctx.questions) > target:
                    # Asked for extra on purpose; the pack holds what was bought.
                    surplus += len(ctx.questions) - target
                    ctx.questions = ctx.questions[:target]
                # PACK_LANGUAGE_FIX: the unsaved tail only, right before it is saved.
                language_fix = None
                if (
                    self._language_stage is not None
                    and len(ctx.questions) > ctx.locked_count
                ):
                    language_fix = (
                        await _run_substage(self._language_stage, ctx, sink)
                    ).info
                new_tail = ctx.questions[ctx.locked_count:]
                if new_tail:
                    pack = await self._persist_stage.persist_batch(ctx, new_tail)
                    ctx.locked_count = len(ctx.questions)
                    await self._emit_round(
                        sink,
                        ctx,
                        rounds,
                        asked=shortfall,
                        survived=max(survived, 0),
                        language_fix=language_fix,
                    )
                else:
                    # #256.3: nothing to save, but the round's fact-check
                    # drops still belong to the order.
                    await self._persist_stage.record_factcheck(ctx)
                    # The yield log must hold the worst rounds too; without
                    # them real orders look better than they are (#228 228.8).
                    await self._emit_round(
                        sink, ctx, rounds, asked=shortfall, survived=0
                    )
            logger.info(
                "TopUpStage round=%d shortfall=%d now=%d/%d",
                rounds,
                shortfall,
                len(ctx.questions),
                target,
            )

        final_count = len(ctx.questions)
        floor = self._floor_fraction * target
        if final_count < floor:
            raise ValueError(
                f"pack shortfall: {final_count}/{target} questions survived "
                f"after {rounds} top-up round(s) — below the "
                f"{self._floor_fraction:.0%} floor ({floor:.1f})"
                + (" — time budget reached" if out_of_time else "")
            )

        from_library = 0
        # After the floor check on purpose: the library completes a pack that
        # is good enough to deliver, it never rescues one that is not (that one
        # is retried and keeps its seats for the player's own questions).
        if incremental and self._library_fill is not None and final_count < target:
            await self._fill_from_library(ctx, sink, rounds, self._clock() - started)
            from_library = len(ctx.questions) - final_count
            final_count = len(ctx.questions)

        info = {
            "final_count": final_count,
            "target_count": target,
            "topup_rounds": rounds,
            "fact_pool_exhausted": exhausted,
            "generation_blocked": ctx.generation_blocked,
        }
        if incremental:
            info["asked_total"] = asked_total
            info["survived_total"] = survived_total
            info["surplus"] = surplus
            info["out_of_time"] = out_of_time
            info["deepenings"] = ctx.deepenings
            info["from_deepening"] = sum(
                stamp_of(q) in ctx.deepened_subthemes for q in ctx.questions
            )
            info["from_library"] = from_library
            pack = await self._persist_stage.finalize(ctx, "complete")
            if pack is None:
                raise RuntimeError("incremental pipeline finished without a pack")
            info["pack"] = pack
            info["pack_id"] = str(pack.id)
        return StageResult(info=info, cost_cents=cost_cents)
