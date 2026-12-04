"""`qa_factcheck_spend` ORM table (#238 — question QA gates, F6 monthly cap).

One row per whole-question fact-check of a new corpus question: the paid
OpenAI call (`gpt-5-mini` + web search) that decides whether the question may
become `approved`. Founder 2026-12-04: gates on for new questions, but at most
10 USD a calendar month. The row is written as a reservation (the estimate)
BEFORE the call and settled to the measured cost after it, so the sum per
`month` is the spend so far even across restarts, the server and the
generation machine (they share this database). A crash between the two keeps
the estimate: the counter can only over-count, never under-count.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Float, String, text
from sqlalchemy.orm import Mapped, mapped_column

from ..base import Base


class FactCheckSpend(Base):
    __tablename__ = "qa_factcheck_spend"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # Calendar month in UTC, "YYYY-MM": the cap's unit.
    month: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    question_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    cost_cents: Mapped[float] = mapped_column(Float, nullable=False)
    # False while only the pre-call estimate is stored.
    settled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
