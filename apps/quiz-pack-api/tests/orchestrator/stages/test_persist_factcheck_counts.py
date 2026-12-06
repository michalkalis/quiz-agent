"""#256.3 — the order carries how many questions the fact check let through and
how many it dropped, true for the WHOLE order.

Why: the app tells the buyer "we checked N questions and dropped M". Money is
paid for exactly this work, so the numbers must not undercount (a top-up round
or a retry whose drops are lost) and must not double count (a resumed attempt
re-adding what an earlier attempt already saved). These tests drive the real
TopUpStage + VerificationStage + PersistStage against Postgres.
"""

# ruff: noqa: F811, F401  (pytest fixtures imported from test_persist)
from __future__ import annotations

import uuid
from typing import Any

import pytest
import pytest_asyncio
from app.db.models import GenerationOrder
from app.orchestrator.context import OrderContext, StageResult
from app.orchestrator.stages.persist import PersistStage
from app.orchestrator.stages.topup import TopUpStage
from app.orchestrator.stages.verification import VerificationStage
from app.verification.fact_verifier import VerificationResult
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from .test_persist import (
    _alembic_head,
    _cleanup_order,
    _make_ctx,
    _make_order,
    _RecordingSink,
    _stub_question,
    engine,
    session,
    session_factory,
)

OK = VerificationResult(verdict="ok", confidence=0.9)
BAD = VerificationResult(verdict="fact_error", confidence=0.0)


class _ScriptedGen:
    """Each round hands out the next scripted list of (is_good) questions."""

    name = "generating"

    def __init__(self, rounds: list[list[bool]], bad_ids: set[str]) -> None:
        self._rounds = list(rounds)
        self._bad_ids = bad_ids

    async def run(self, ctx: OrderContext, sink: Any) -> StageResult:
        flags = self._rounds.pop(0) if self._rounds else []
        qs = []
        for i, good in enumerate(flags):
            q = _stub_question(i)
            if not good:
                self._bad_ids.add(q.id)
            qs.append(q)
        ctx.questions = qs
        return StageResult()


class _IdVerifier:
    def __init__(self, bad_ids: set[str]) -> None:
        self._bad_ids = bad_ids

    async def verify_batch(self, questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [
            {"id": q["id"], "verification": BAD if q["id"] in self._bad_ids else OK}
            for q in questions
        ]


class _Passthrough:
    name = "scoring"

    async def run(self, ctx: OrderContext, sink: Any) -> StageResult:
        return StageResult()


def _topup(
    persist: PersistStage, rounds: list[list[bool]], **kw: Any
) -> TopUpStage:
    bad: set[str] = set()
    return TopUpStage(
        _ScriptedGen(rounds, bad),
        VerificationStage(_IdVerifier(bad)),  # type: ignore[arg-type]
        _Passthrough(),
        _Passthrough(),
        persist_stage=persist,
        batch_schedule=(2,),
        max_rounds=kw.pop("max_rounds", 3),
        max_ask=kw.pop("max_ask", 16),
        **kw,
    )


async def _counts(session: AsyncSession, order_id: uuid.UUID) -> tuple[int | None, int | None]:
    session.expire_all()
    order = await session.get(GenerationOrder, order_id)
    assert order is not None
    return order.factcheck_passed_count, order.factcheck_dropped_count


@pytest.mark.asyncio
async def test_normal_run_counts_every_checked_question(
    session: AsyncSession, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    """Target 4: round 1 asks 2 and both pass; round 2 gets 2 good + 1 bad
    (adaptive over-ask). 4 passed, 1 dropped."""
    order = await _make_order(session, target_count=4)
    ctx = _make_ctx(order, [])
    stage = _topup(PersistStage(session_factory), [[True, True], [True, False, True]])

    await stage.run(ctx, _RecordingSink())

    assert await _counts(session, order.id) == (4, 1)
    await _cleanup_order(session, order.id)


@pytest.mark.asyncio
async def test_topup_round_that_loses_everything_is_still_counted(
    session: AsyncSession, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    """A round whose questions are ALL dropped persists no batch; its drops must
    still reach the order (they were checked, and paid for)."""
    order = await _make_order(session, target_count=2)
    ctx = _make_ctx(order, [])
    stage = _topup(
        PersistStage(session_factory),
        [[True], [False, False], [True]],
    )

    await stage.run(ctx, _RecordingSink())

    assert await _counts(session, order.id) == (2, 2)
    await _cleanup_order(session, order.id)


@pytest.mark.asyncio
async def test_failed_run_keeps_the_counts_of_the_work_done(
    session: AsyncSession, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    """A run that ends below the floor raises, but the questions it did check
    stay counted so a retry builds on true totals."""
    order = await _make_order(session, target_count=10)
    ctx = _make_ctx(order, [])
    stage = _topup(
        PersistStage(session_factory), [[True, False], [False]], max_rounds=0
    )

    with pytest.raises(ValueError, match="pack shortfall"):
        await stage.run(ctx, _RecordingSink())

    passed, dropped = await _counts(session, order.id)
    assert (passed, dropped) == (1, 2)
    await _cleanup_order(session, order.id)


@pytest.mark.asyncio
async def test_retry_adds_to_the_first_attempts_counts_without_double_counting(
    session: AsyncSession, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    """Attempt 1 fails short (2 passed, 1 dropped saved). Attempt 2 is a fresh
    context that resumes on the persisted pack: its own work is added once, and
    the resumed questions are not re-counted."""
    order = await _make_order(session, target_count=4)
    persist = PersistStage(session_factory)

    first = _make_ctx(order, [])
    stage1 = _topup(persist, [[True, False], [True]], max_rounds=0)
    with pytest.raises(ValueError, match="pack shortfall"):
        await stage1.run(first, _RecordingSink())
    assert await _counts(session, order.id) == (2, 1)

    second = _make_ctx(order, [])
    stage2 = _topup(persist, [[True, True]])
    await stage2.run(second, _RecordingSink())

    assert await _counts(session, order.id) == (4, 1)
    await _cleanup_order(session, order.id)


@pytest.mark.asyncio
async def test_order_without_checks_keeps_null_counts(
    session: AsyncSession, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    """Nothing fact-checked (e.g. an old-style single batch) must stay NULL, not
    0: the app shows the line only when numbers exist."""
    order = await _make_order(session, target_count=2)
    ctx = _make_ctx(order, [])
    await PersistStage(session_factory).persist_batch(
        ctx, [_stub_question(0), _stub_question(1)]
    )

    assert await _counts(session, order.id) == (None, None)
    await _cleanup_order(session, order.id)
