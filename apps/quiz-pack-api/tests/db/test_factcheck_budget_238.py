"""Monthly fact-check budget (#238 — question QA gates, F6) — live DB.

WHY: founder 2026-12-04 switched the paid whole-question fact-check on for new
questions only under a monthly cap (default 10 USD). The counter must live in
the database the importer writes to, so a restart, the server job and the
generation machine all see one sum; a new calendar month starts from zero; and
two runs racing for the last slot cannot both get it.

Needs TEST_DATABASE_URL (CI has Postgres); skipped otherwise.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
import pytest_asyncio
from app.corpus.factcheck_budget import FactCheckBudget, month_key
from app.db.engine import build_engine, normalize_async_url
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

APP_ROOT = Path(__file__).resolve().parents[2]
DEC = datetime(2026, 12, 31, 23, 59, tzinfo=UTC)
JAN = datetime(2027, 1, 1, 0, 1, tzinfo=UTC)


def _raw_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL / DATABASE_URL not set")
    return url


@pytest.fixture(scope="module", autouse=True)
def _alembic_head() -> None:
    env = {**os.environ, "DATABASE_URL": _raw_url()}
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=APP_ROOT, env=env, check=True, capture_output=True, text=True,
    )


@pytest_asyncio.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    eng = build_engine(normalize_async_url(_raw_url()))
    async with eng.begin() as conn:
        await conn.execute(text("TRUNCATE qa_factcheck_spend"))
    try:
        yield eng
    finally:
        await eng.dispose()


def _budget(engine, now=DEC, cap=30.0, estimate=10.0) -> FactCheckBudget:
    return FactCheckBudget(engine, cap_cents=cap, estimate_cents=estimate, clock=lambda: now)


def test_month_is_the_utc_calendar_month() -> None:
    assert month_key(DEC) == "2026-12" and month_key(JAN) == "2027-01"


def test_default_cap_is_ten_dollars(monkeypatch) -> None:
    monkeypatch.delenv("QA_FACTCHECK_MONTHLY_CAP_USD", raising=False)
    assert FactCheckBudget(engine=None).cap_cents == 1000
    monkeypatch.setenv("QA_FACTCHECK_MONTHLY_CAP_USD", "2.5")
    assert FactCheckBudget(engine=None).cap_cents == 250


async def test_reservations_stop_before_the_cap_and_settle_to_real_cost(engine) -> None:
    b = _budget(engine)
    first = await b.reserve(str(uuid.uuid4()), "gpt-5-mini")
    await b.settle(first, 4.2)
    assert await b.spent_cents() == pytest.approx(4.2)
    assert await b.reserve("q2", "gpt-5-mini") is not None  # 14.2
    assert await b.reserve("q3", "gpt-5-mini") is not None  # 24.2
    assert await b.reserve("q4", "gpt-5-mini") is None  # 34.2 > 30: not called
    # A fresh counter object (a restart, the other machine) sees the same sum.
    assert await _budget(engine).reserve("q5", "gpt-5-mini") is None


async def test_new_month_starts_from_zero(engine) -> None:
    full = _budget(engine, DEC, cap=10.0)
    assert await full.reserve("q1", "gpt-5-mini") is not None
    assert await full.reserve("q2", "gpt-5-mini") is None
    assert await _budget(engine, JAN, cap=10.0).reserve("q3", "gpt-5-mini") is not None


async def test_parallel_runs_cannot_both_take_the_last_slot(engine) -> None:
    """Two runs (server job + generation machine) race for room for 3 calls."""
    a, b = _budget(engine), _budget(engine)
    got = await asyncio.gather(*[
        (a if i % 2 else b).reserve(f"q{i}", "gpt-5-mini") for i in range(10)
    ])
    assert sum(r is not None for r in got) == 3
    assert await a.spent_cents() <= 30.0
