"""OrderContext + StageResult — the mutable state threaded through stages."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from quiz_shared.models.question import Question

# #157 (D4): direct mode is activated ONLY by `GenerationOrder.generation_mode
# == "direct"` — a server-side column customer input can never set. This legacy
# in-prompt marker is kept solely so PackGenerator can log attempts to smuggle
# it inside customer order text; it has no activating effect.
DIRECT_GENERATION_MARKER = "DIRECT GENERATION MODE"

# Product id of offline CLI orders (`offline_stages.build_order`). Only these
# may steer the pipeline through in-prompt markers (`--mcq-bias`): a paying
# customer's or admin's order text is player data, same rule as #157.
CLI_PRODUCT_ID = "pack_cli"


@dataclass
class OrderContext:
    """Mutable state carried through every Stage.

    Stages read fields they consume (e.g. SourcingStage reads category/theme),
    write fields they produce (e.g. SourcingStage writes `facts`), and
    increment `cost_cents` as they make billable API calls.
    """

    order_id: uuid.UUID
    prompt: str
    language: str
    target_count: int
    category: str | None = None
    theme: str | None = None
    # 2026-07-27 live-run F-e: optional order-level difficulty target
    # (easy|medium|hard). None (default, and every current order) = mixed
    # batch — the generation prompt asks the LLM for an honest per-question
    # assessment with a spread instead of one echoed value.
    difficulty: str | None = None
    # #236: who the pack is written for (`app.audience`). None / "adults" =
    # today's generation; a child band picks the kids prompt and the
    # post-generation kids check.
    audience: str | None = None
    # Issue #42 task 42.20 blocker fix (root cause D): True when the order
    # asks for a mostly-MCQ batch. Set by `PackGenerator` from the
    # MULTIPLE-CHOICE EMPHASIS marker on the order prompt; read by
    # `GenerationStage` so the hard MCQ quota reaches the generation LLM.
    mcq_emphasis: bool = False
    pack_id: uuid.UUID | None = None
    # Issue #72 F-1 (no-category mode): when an order carries no usable topic
    # signal (no category/theme, generic-only prompt), SourcingStage samples a
    # diverse concrete topic set from the curated TopicPool and records it here
    # so the chosen topics surface in progress/telemetry. None when the
    # heuristic path produced topics or the pool was dormant/empty.
    auto_topics: list[str] | None = None
    # #153 Phase 0.4: True = skip fact sourcing entirely (SourcingStage
    # returns no facts, GenerationStage's F8 source_url hard-fail stands
    # down); end-of-pipe verification still runs, so a hallucinated answer
    # is still caught — just later, which is the experiment's point.
    direct_generation: bool = False
    facts: list[Any] = field(default_factory=list)
    questions: list[Question] = field(default_factory=list)
    scores: dict[str, dict[str, float]] = field(default_factory=dict)
    cost_cents: int = 0
    # #182: how many leading entries of `questions` are already persisted to
    # the pack (and possibly being played). Batch-level stages must count them
    # but never drop them — a played question cannot be un-delivered.
    locked_count: int = 0
    # #203 203.9 (PACK_SUBTHEMES): the order's full size. `target_count` is
    # retargeted to each round's shortfall by TopUpStage, so the sub-theme
    # quotas need the original. Defaults to the construction-time target.
    pack_target: int | None = None
    # #203 203.9: the sub-theme plan — `[{"name": str, "quota": int}, ...]`,
    # `[]` once the planner failed (the pack then runs as before), `None`
    # until it is known. `subtheme_task` is the planner call running
    # concurrently with round 1.
    subtheme_plan: list[dict[str, Any]] | None = None
    subtheme_task: Any = None
    # #228 228.2 (PACK_DEEPEN): TopUpStage saw a round mostly lost to the gates
    # and asks the next round for new angles inside the request.
    deepen_requested: bool = False
    # Planner calls spent on new angles so far (bounded per attempt).
    deepenings: int = 0
    # Sub-themes that already had a generation call in this attempt.
    subthemes_tried: set[str] = field(default_factory=set)
    # Names that came from deepening, for the order's analytics.
    deepened_subthemes: set[str] = field(default_factory=set)
    # #228 228.9: texts of the questions the gates rejected in this attempt's
    # incremental rounds, so a later round is told not to bring them back.
    rejected_questions: list[str] = field(default_factory=list)
    # #203 203.9 change 4: question id → question embedding, in memory only
    # (pack rows are persisted without embeddings), for the in-pack cosine.
    pack_embeddings: dict[str, list[float]] = field(default_factory=dict)
    # Ids the in-pack same-fact judge already let through. Never judged again,
    # so a later round cannot drop a question an earlier round accepted.
    same_fact_cleared: set[str] = field(default_factory=set)
    # #256.3: web fact-check outcomes of this attempt not yet written to the
    # order. VerificationStage adds to them on every call (the first pass and
    # each top-up round); PersistStage moves them onto the order's running
    # totals and zeroes them, so retries and resumes never double count.
    factcheck_passed: int = 0
    factcheck_dropped: int = 0
    # The provider blocked a top-up round's output and TopUpStage ended with the
    # questions accepted before it, so the batch is short for that reason.
    generation_blocked: bool = False

    def __post_init__(self) -> None:
        if self.pack_target is None:
            self.pack_target = self.target_count


@dataclass
class StageResult:
    """Returned by `Stage.run`. `info` is published to the ProgressSink.

    `cost_cents` is added to `OrderContext.cost_cents` by `PackGenerator`.
    """

    info: dict[str, Any] = field(default_factory=dict)
    cost_cents: int = 0
