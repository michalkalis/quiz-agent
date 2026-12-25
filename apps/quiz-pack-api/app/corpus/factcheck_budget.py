"""Monthly cap on the paid whole-question fact-check (#238 — question QA gates, F6).

Founder 2026-12-04: "Yes, but only with a monthly cap. OpenAI stays [...]
Monthly limit 10 USD." Every fact-check of a new corpus question first
reserves its estimated cost in `qa_factcheck_spend`; when the reservation
would take the calendar month (UTC) over the cap, the call is not made and
the caller gets `None` (the question stays `pending_review`, never approved).
After the call the reservation is settled to the measured cost.

Concurrency: the check and the reservation run in one transaction under a
Postgres advisory lock, so parallel runs (server job, generation machine)
reserve one after another and cannot both take the last slot. Overshoot is
limited to calls whose measured cost exceeds the estimate.

Settings (env): `QA_FACTCHECK_MONTHLY_CAP_USD` (default 10),
`QA_FACTCHECK_CALL_ESTIMATE_CENTS` (default 10: the step-3 eval averaged
4.2 cents per question, and a glitchy reply is retried once).
"""

from __future__ import annotations

import os
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import func, insert, select, text, update
from sqlalchemy.ext.asyncio import AsyncEngine

from app.db.models.factcheck_spend import FactCheckSpend

DEFAULT_CAP_USD = 10.0
DEFAULT_ESTIMATE_CENTS = 10.0
# pg_advisory_xact_lock key: any constant unique to this counter.
_LOCK_KEY = 238_006

_T = FactCheckSpend.__table__


def _env_float(name: str, default: float) -> float:
    raw = (os.getenv(name) or "").strip()
    try:
        value = float(raw) if raw else default
    except ValueError:
        return default
    return value if value >= 0 else default


def month_key(now: datetime) -> str:
    """The cap's unit: the calendar month in UTC, "YYYY-MM"."""
    return now.astimezone(UTC).strftime("%Y-%m")


class FactCheckBudget:
    """Durable per-month spend counter shared by every run against one database."""

    def __init__(
        self,
        engine: AsyncEngine,
        *,
        cap_cents: float | None = None,
        estimate_cents: float | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._engine = engine
        self.cap_cents = (
            cap_cents
            if cap_cents is not None
            else _env_float("QA_FACTCHECK_MONTHLY_CAP_USD", DEFAULT_CAP_USD) * 100
        )
        self.estimate_cents = (
            estimate_cents
            if estimate_cents is not None
            else _env_float("QA_FACTCHECK_CALL_ESTIMATE_CENTS", DEFAULT_ESTIMATE_CENTS)
        )
        self._clock = clock

    async def spent_cents(self) -> float:
        async with self._engine.connect() as conn:
            return float(
                await conn.scalar(
                    select(func.coalesce(func.sum(_T.c.cost_cents), 0.0)).where(
                        _T.c.month == month_key(self._clock())
                    )
                )
            )

    async def reserve(self, question_id: str, model: str) -> int | None:
        """Reserve the estimate for one call; `None` when it would pass the cap."""
        month = month_key(self._clock())
        async with self._engine.begin() as conn:
            await conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _LOCK_KEY})
            spent = await conn.scalar(
                select(func.coalesce(func.sum(_T.c.cost_cents), 0.0)).where(
                    _T.c.month == month
                )
            )
            if float(spent) + self.estimate_cents > self.cap_cents:
                return None
            return await conn.scalar(
                insert(_T)
                .values(
                    month=month,
                    question_id=question_id,
                    model=model,
                    cost_cents=self.estimate_cents,
                    settled=False,
                )
                .returning(_T.c.id)
            )

    async def settle(self, reservation_id: int, cost_cents: float) -> None:
        """Replace the estimate with the measured cost of the call."""
        async with self._engine.begin() as conn:
            await conn.execute(
                update(_T)
                .where(_T.c.id == reservation_id)
                .values(cost_cents=max(0.0, float(cost_cents)), settled=True)
            )
