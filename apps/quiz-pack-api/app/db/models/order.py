"""`generation_orders` ORM table (issue #33 Task 1.5).

`job_id` / `pack_id` FKs use `use_alter=True` because `generation_jobs` and
`question_packs` both FK back to orders — the migration creates orders first
without those constraints, then adds them after the other tables exist.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base, UUIDPrimaryKeyMixin

ORDER_STATUSES = ("pending", "in_progress", "delivered", "failed", "refunded")


class GenerationOrder(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "generation_orders"

    user_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    transaction_id: Mapped[str] = mapped_column(
        String(128), nullable=False, unique=True
    )
    product_id: Mapped[str] = mapped_column(String(64), nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    theme: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    # #224 224.3: buyer-chosen difficulty (easy|medium|hard). NULL = mixed
    # batch (orders from before the picker / older app builds).
    difficulty: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    # #236 236.1: who the pack is written for (`app.audience`): adults or a
    # child band. A content setting, never a person's age. NULL = builds
    # before the choice, the same pack as "adults".
    audience: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    target_count: Mapped[int] = mapped_column(Integer, nullable=False)
    language: Mapped[str] = mapped_column(String(16), nullable=False)
    # #157 (D4): server-side generation-mode switch. Set only by internal
    # paths (CLI, experiments) — never from customer input; the old in-prompt
    # marker is ignored by PackGenerator.
    # #167 (D2): both values are authoritative — "direct" skips sourcing,
    # "grounded" forces it. NULL (the app/API path) inherits the global
    # DIRECT_GENERATION default, which has been ON since #166 — so NULL is no
    # longer a synonym for grounded.
    generation_mode: Mapped[Optional[str]] = mapped_column(
        String(16), nullable=True
    )
    # #207 207.5: Apple's store environment of the verified purchase
    # ("Sandbox" = TestFlight/App Review, "Production" = App Store customer).
    # NULL = unknown (pre-#207 rows, admin-key orders). The mba backup worker
    # runs on the founder's Claude subscription and may generate only Sandbox
    # orders; NULL is not eligible (fail closed).
    storekit_environment: Mapped[Optional[str]] = mapped_column(
        String(16), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending", server_default="pending"
    )
    job_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(
            "generation_jobs.id",
            use_alter=True,
            name="fk_orders_job_id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    pack_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(
            "question_packs.id",
            use_alter=True,
            name="fk_orders_pack_id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    # When this order was last parked at 'pending' and handed to the queue.
    # Load-bearing for the stuck-order sweep's `pending` branch, which used to
    # measure `created_at`: for a *requeued* order (manual /retry or a sweep
    # recovery) that is hours old, so a tick landing in the few ms between "park
    # at pending" and "enqueue" classified a live requeue as stuck and started a
    # second paid pipeline for one purchase. Every writer that parks an order at
    # 'pending' bumps this; `server_default now()` covers the initial insert.
    enqueued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    delivered_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    refund_eligible: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    # Cost capture (#95 decision 5): measured all-in spend for this order.
    # llm_cost_usd = OpenRouter account-usage delta across the generation run
    # (NULL when the gateway is direct or the credits API was unreachable);
    # search_cost_cents = Tavily spend estimated from the actual per-order
    # search-call count (credits × PAYG rate).
    llm_cost_usd: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(12, 6), nullable=True
    )
    search_cost_cents: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    # #225: match key for reusing a finished pack (hash of the normalized
    # prompt, `app.pack_reuse.prompt_key`) and the original order a reused
    # pack was copied from (NULL = generated for this order).
    prompt_key: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    reused_from_order_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("generation_orders.id", ondelete="SET NULL"),
        nullable=True,
    )

    # #256.3: how many of this order's questions the web fact-check let
    # through and how many it dropped, summed over every batch, top-up round
    # and retry. NULL = order from before the counts (or a reused pack with
    # no counts to copy); the app then shows nothing.
    factcheck_passed_count: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True
    )
    factcheck_dropped_count: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','in_progress','delivered','failed','refunded')",
            name="ck_orders_status",
        ),
        CheckConstraint(
            "generation_mode IS NULL OR generation_mode IN ('grounded','direct')",
            name="ck_orders_generation_mode",
        ),
        CheckConstraint(
            "difficulty IS NULL OR difficulty IN ('easy','medium','hard')",
            name="ck_orders_difficulty",
        ),
        CheckConstraint(
            "audience IS NULL OR audience IN "
            "('adults','kids_4_6','kids_7_9','kids_10_12')",
            name="ck_orders_audience",
        ),
        CheckConstraint(
            "storekit_environment IS NULL OR storekit_environment IN ('Sandbox','Production')",
            name="ck_orders_storekit_environment",
        ),
        Index("ix_orders_prompt_key", "prompt_key", "language"),
    )
