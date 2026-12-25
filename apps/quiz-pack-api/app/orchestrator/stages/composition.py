"""CompositionStage — deterministic batch-composition caps (#153 Phase 0.1).

The 2026-08-07 rated batch showed that per-question quality gates cannot see
batch-level defects: 27 questions drew on ~2 themes (13+13) and 6 of 8 MCQs
were true/false. Founder-approved rules, enforced here with zero LLM calls:

- **Topic cap** — at most 2 questions per (normalized) topic per 30-pack,
  scaled as ``max(1, ceil(2 * target / 30))`` for other sizes. Overridable
  per run via the constructor (``--per-topic-cap`` on the CLI, #167) for
  batches with a deliberately small locked topic set. A customer-ordered
  pack (any audience) has no topic cap unless an override is set: see
  ``CompositionStage.__init__``.
- **True/false cap** — at most 2 T/F questions per 30-pack, same scaling.
  A child-band pack (#236) uses `CHILD_PER_30_TF_CAP` instead.

Runs after ``ScoringStage`` (in the main walk and inside every top-up round)
so that when judge scores exist the caps keep each topic's/format's
best-scored questions; without scores (judges-off experiment runs) original
generation order decides. Dropping below ``target_count`` is fine — the
top-up loop regenerates the shortfall and re-applies the caps each round.

Drops are loud: one warning per dropped question with the binding cap, and
counts in ``StageResult.info``.
"""

from __future__ import annotations

import logging
import math
import re

from app.audience import is_child
from app.orchestrator.context import OrderContext, StageResult
from app.orchestrator.progress_sink import ProgressSink
from app.orchestrator.stages.subthemes import stamp_of
from app.scoring import craft_guards

logger = logging.getLogger(__name__)

# Founder rule of thumb: a 30-pack samples 12-15 topics, so no topic appears
# more than twice, and T/F stays a rarity rather than a default format.
PER_30_TOPIC_CAP = 2
PER_30_TF_CAP = 2

# #236 (founder 2026-11-15): the T/F rarity rule is an adult taste call, and
# in a 7-9 trial its cap of 1 per 10-pack dropped a good question. For a
# child, "true or false?" read by a parent is a natural format, so it may
# fill about a third of the pack (3 of 10). 4-6 has no cap: its two-option
# questions are yes/no or a pick of two by design (`app.audience._SHAPE`,
# about a third of the pack since 2026-12-02), so a cap would only throw
# away on-spec questions and buy top-up rounds. The T/F key-balance
# guard (`craft_guards.tf_imbalance_excess`) still applies to every band.
CHILD_PER_30_TF_CAP: dict[str, int | None] = {
    "kids_4_6": None,
    "kids_7_9": 9,
    "kids_10_12": 9,
}

# #192: letters of any alphabet, so Slovak/Czech words keep their diacritic
# letters ("[a-z0-9]+" cut "čokoláda" into "okol", "d", "a"). ASCII text
# tokenizes exactly as before.
_NORM_RE = re.compile(r"[^\W_]+")


def _scaled_cap(per_30: int, target: int, floor: int = 1) -> int:
    return max(floor, math.ceil(per_30 * target / 30))


def _normalize_topic(topic: str | None) -> str:
    return " ".join(_NORM_RE.findall((topic or "").lower()))


class CompositionStage:
    """Enforces per-topic and true/false caps on the surviving batch."""

    name = "composition"

    def __init__(
        self, per_topic_cap: int | None = None, *, customer_order: bool = False
    ) -> None:
        """``per_topic_cap`` overrides the scaled per-topic cap for this run.

        #167: the entertainment pilot locks a small themed topic set (6
        themes x ~5 questions), so the "~target/2 topics" assumption behind
        the scaled cap does not hold — a cap of 2 made 30 questions
        arithmetically unreachable from 6 topics and the top-up loop burned
        the full judge/verify/score pipeline chasing an impossible target.
        Operator-set (CLI only); ``None`` keeps the default below.

        ``customer_order`` (the worker, and ``--customer-order`` on the CLI,
        as for ``GenerationStage``): no topic cap by default. A customer
        pack is one order on one topic ("LEGO"), and the model labels nearly
        every whole-topic question with that topic, so the cap counted the
        order, not a sub-subject: it threw away finished, paid questions
        ("dropped ... topic='LEGO' over per-topic cap 2", #236 trial
        2026-11-17) and, with sub-theme planning failed or off, could cut a
        pack down round after round until the order failed. Founder
        2026-11-18: off for every customer pack, children's and adults'.
        Spread there comes from the sub-theme plan and the same-fact and
        duplicate checks. Corpus batches keep the scaled cap.
        """
        self._per_topic_cap = per_topic_cap
        self._customer_order = customer_order

    async def run(self, ctx: OrderContext, sink: ProgressSink) -> StageResult:
        target = ctx.target_count
        # Topic cap keeps a floor of 2: topic sampling yields ~target/2
        # topics (#153 sourcing rule), so a cap of 1 on a small pack would
        # mathematically guarantee a shortfall. T/F has no such risk (the
        # format is substitutable), so its floor stays 1.
        # A customer order has no topic cap (see __init__); an explicit
        # operator override still wins.
        if self._per_topic_cap is not None:
            topic_cap = self._per_topic_cap
        elif self._customer_order:
            topic_cap = None
        else:
            topic_cap = _scaled_cap(PER_30_TOPIC_CAP, target, floor=2)
        tf_per_30 = (
            CHILD_PER_30_TF_CAP[ctx.audience]
            if is_child(ctx.audience)
            else PER_30_TF_CAP
        )
        # None = uncapped (4-6, see CHILD_PER_30_TF_CAP).
        tf_cap = None if tf_per_30 is None else _scaled_cap(tf_per_30, target)

        # Judge-score order when available (mean of per-model overalls from
        # ctx.scores); stable sort keeps generation order otherwise, so the
        # judges-off experiment path stays deterministic.
        def mean_score(question) -> float:
            per_model = ctx.scores.get(question.id) or {}
            if not per_model:
                return float("-inf")
            return sum(per_model.values()) / len(per_model)

        # #182: the first `ctx.locked_count` questions are already persisted
        # (and may be mid-play), so they are ranked first and never dropped —
        # they still consume cap budget, so a new batch cannot push a topic
        # or the T/F count past the cap on top of them.
        locked = min(max(ctx.locked_count, 0), len(ctx.questions))
        ranked = list(enumerate(ctx.questions[:locked])) + sorted(
            enumerate(ctx.questions[locked:], start=locked),
            key=lambda pair: -mean_score(pair[1]),
        )

        topic_counts: dict[str, int] = {}
        tf_count = 0
        kept_indices: list[int] = []
        topic_dropped = 0
        tf_dropped = 0
        for index, q in ranked:
            # #203 203.9: a sub-theme question's spread is already set by its
            # plan quota (3-4 on one narrow sub-theme, by design); the model's
            # own topic label would repeat across them and cap the quota at 2.
            topic = _normalize_topic(q.topic) if stamp_of(q) is None else ""
            if index < locked:
                if topic:
                    topic_counts[topic] = topic_counts.get(topic, 0) + 1
                if (
                    craft_guards.true_false_key(q.correct_answer, q.possible_answers)
                    is not None
                ):
                    tf_count += 1
                kept_indices.append(index)
                continue
            if (
                topic
                and topic_cap is not None
                and topic_counts.get(topic, 0) >= topic_cap
            ):
                topic_dropped += 1
                logger.warning(
                    "CompositionStage dropped id=%s topic=%r over per-topic "
                    "cap %d",
                    q.id, q.topic, topic_cap,
                )
                continue
            is_tf = (
                craft_guards.true_false_key(q.correct_answer, q.possible_answers)
                is not None
            )
            if is_tf and tf_cap is not None and tf_count >= tf_cap:
                tf_dropped += 1
                logger.warning(
                    "CompositionStage dropped id=%s over true/false cap %d",
                    q.id, tf_cap,
                )
                continue
            if topic:
                topic_counts[topic] = topic_counts.get(topic, 0) + 1
            if is_tf:
                tf_count += 1
            kept_indices.append(index)

        kept_indices.sort()
        ctx.questions = [ctx.questions[i] for i in kept_indices]
        return StageResult(
            info={
                "kept": len(kept_indices),
                "topic_cap": topic_cap,
                "tf_cap": tf_cap,
                "topic_cap_dropped": topic_dropped,
                "tf_cap_dropped": tf_dropped,
            },
            cost_cents=0,
        )
