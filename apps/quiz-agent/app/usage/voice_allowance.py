"""The free voice-answer allowance (founder experiment, 2026-11-21).

A free player gets ``FREE_MONTHLY_LIMIT`` questions a month, of which at most
``FREE_MONTHLY_VOICE_LIMIT`` may be answered by voice: the transcription is the
only part of an answer with a real per-use cost. Typed and tapped answers
(``/sessions/{id}/input``) never touch this counter.

Counter: ``daily_usage.voice_answers``, summed over the calendar month exactly
like ``questions_count`` — the same reset instant and the same sign-in fold.
``/voice/submit`` charges it once a recording yields a usable transcript; a
recogniser error or "nothing heard" charges nothing. One answer, one charge:
the charge is keyed on (session, question) in ``usage_counters``, so a retried
upload of the same question (lost response, 503, "say it again") never charges
twice, and a re-submit of an already graded question is never charged.

Who it binds: an account with neither Trubbo Plus nor pack credits (both are
paying players), in a session that draws on the question quota (not a pack,
daily challenge or shared quiz). Everyone else is counted, never refused. A
family round (#236) is never refused mid-round, like the question quota.
On the voice-only model (#256 task 256.5b, ``usage.voice_only``) Trubbo Plus
has a voice limit too (``plus_monthly_voice_answers``), always enforced, and
pack credits no longer lift the limit: past it each voice answer spends one
answer of today's daily-challenge bonus (free players), else one credit (keyed
on the same answer key in ``credit_ledger``) until none are left.

Refusal: 429 ``{"code": "voice_limit_reached", ...}`` before any STT is paid
for. A build that declares the ``voice-allowance`` capability gets it as soon
as the allowance is spent. Shipped builds (up to TF 90) only when the
``voice_limit_old_builds`` switch is on: they show their generic "Too many
requests" screen, whose Try Again returns to the question where typing and
tapping still work. Not the quota body, which would end the round and open the
paywall with questions left. The switch is off by default because that screen
does not say why voice stopped.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from .. import app_switches
from ..client_capabilities import VOICE_ALLOWANCE, has_capability
from ..config import get_settings
from ..db.models import CreditLedger, DailyUsage, UsageCounter
from . import voice_only as voice_only_model

OLD_BUILDS_SWITCH = "voice_limit_old_builds"


@dataclass(frozen=True)
class Charge:
    """What ``/voice/submit`` charges once the transcript is usable."""

    key: str
    voice_only: bool


def answer_key(session_id: str, question_id: Optional[str]) -> str:
    """The ``usage_counters`` metric that marks ONE voice answer as charged."""
    return f"voice_answer:{session_id}:{question_id}"


async def voice_answers_since(
    session: AsyncSession, subject_id: str, month_start: date
) -> int:
    used = (
        await session.execute(
            select(func.coalesce(func.sum(DailyUsage.voice_answers), 0)).where(
                DailyUsage.subject_id == subject_id,
                DailyUsage.usage_date >= month_start,
            )
        )
    ).scalar_one()
    return int(used)


def voice_limit_for(
    entitled: bool, credit_balance: int, limits: dict[str, int], *, voice_only: bool
) -> int | None:
    """The monthly voice limit (None = not limited). Today: only a free player
    without pack credits. On the voice-only model (#256 task 256.5b) Plus is
    limited too (``plus_monthly_voice_answers``), and pack credits do not lift
    the limit: a voice answer past it spends one credit instead
    (``UsageTracker.record_voice_answer``)."""
    if entitled:
        return limits["plus_monthly_voice_answers"] if voice_only else None
    if credit_balance > 0 and not voice_only:
        return None
    if voice_only and limits.get("voice_only_free_voice_answers") is not None:
        return limits["voice_only_free_voice_answers"]
    return limits["free_monthly_voice_answers"]


async def credit_paid(session: AsyncSession, key: str) -> bool:
    """A pack credit was already debited for this voice answer (the ledger
    row outlives the ``usage_counters`` marker, which is purged daily)."""
    return (
        await session.execute(
            select(CreditLedger.id).where(CreditLedger.voice_answer_key == key).limit(1)
        )
    ).first() is not None


def _bonus_metric(key: str) -> str:
    return f"voice_bonus:{key}"


async def bonus_paid(session: AsyncSession, subject_id: str, key: str) -> bool:
    """A daily-challenge bonus answer was already spent on this voice answer
    (voice-only model, #256 task 256.5b)."""
    return await already_charged(session, subject_id, _bonus_metric(key))


async def mark_bonus_paid(
    session: AsyncSession, subject_id: str, key: str, keep_until: date
) -> None:
    """Remember that the bonus paid for ``key`` — no commit. Dated
    ``keep_until`` (the next monthly reset), not today, so the daily purge of
    older ``usage_counters`` rows keeps it while a retry can still arrive."""
    await session.execute(
        pg_insert(UsageCounter)
        .values(
            subject_id=subject_id,
            usage_date=keep_until,
            metric=_bonus_metric(key),
            amount=1,
        )
        .on_conflict_do_nothing()
    )


async def already_charged(session: AsyncSession, subject_id: str, key: str) -> bool:
    # Any day, not just today: a retry after midnight is still the same answer
    # (until the daily purge in ``caps.consume`` drops yesterday's rows).
    return (
        await session.execute(
            select(UsageCounter.metric)
            .where(UsageCounter.subject_id == subject_id, UsageCounter.metric == key)
            .limit(1)
        )
    ).first() is not None


async def charge(session: AsyncSession, subject_id: str, key: str, today: date) -> bool:
    """Mark ``key`` charged and add one voice answer to today's row — no commit.
    False (nothing written) when this answer was charged before."""
    if await already_charged(session, subject_id, key):
        return False
    marked = (
        await session.execute(
            pg_insert(UsageCounter)
            .values(subject_id=subject_id, usage_date=today, metric=key, amount=1)
            .on_conflict_do_nothing()
            .returning(UsageCounter.metric)
        )
    ).first()
    if marked is None:
        return False
    await session.execute(
        pg_insert(DailyUsage)
        .values(subject_id=subject_id, usage_date=today, voice_answers=1)
        .on_conflict_do_update(
            index_elements=["subject_id", "usage_date"],
            set_={"voice_answers": DailyUsage.voice_answers + 1},
        )
    )
    return True


def limit_error(used: int, limit: int, resets_at: datetime) -> HTTPException:
    # No `error` / `questions_used` / `upgrade_available`: a shipped build must
    # not decode this as the quota 429 (that one ends the round and opens the
    # paywall although questions are left). It lands on "Too many requests".
    return HTTPException(
        status_code=429,
        detail={
            "code": "voice_limit_reached",
            "message": (
                "You've used this month's free voice answers. "
                "Type or tap your answer instead."
            ),
            "voice_answers_used": used,
            "voice_answers_limit": limit,
            "resets_at": resets_at.isoformat(),
        },
    )


async def gate_voice_answer(
    quiz_flow: Any,
    session: Any,
    question_id: Optional[str],
    is_resubmission: bool,
    switch_sessionmaker: Any,
    on_refused: Callable[[], None],
    *,
    room_host: bool = False,
) -> Optional[Charge]:
    """Before transcription: refuse a voice answer past the allowance, or
    return what to charge once the transcript is usable (None = nothing to
    charge: a re-submit, or a session the question quota does not bind).
    ``room_host`` (#256 task 256.5c): the caller checked that the answer is
    the host's own in a game together (``voice_only.applies``)."""
    tracker = quiz_flow.usage_tracker
    if (
        is_resubmission
        or tracker is None
        or not session.user_id
        or session.is_quota_exempt
    ):
        return None
    key = answer_key(session.session_id, question_id)
    # #256 task 256.5b: a build on the voice-only model has a voice limit on
    # Plus too, and is always refused at it (it explains the refusal).
    voice_only = await voice_only_model.applies(tracker, session, room_host=room_host)
    check = await tracker.check_voice_answer(
        session.user_id, key, voice_only=voice_only
    )
    if check.allowed:
        return Charge(key, voice_only)
    enforced = not session.age_band and (
        voice_only
        or has_capability(session, VOICE_ALLOWANCE)
        or await app_switches.is_on(
            get_settings(), switch_sessionmaker, OLD_BUILDS_SWITCH
        )
    )
    quiz_flow.analytics.emit(
        "voice_quota_hit",
        subject_id=session.user_id,
        session_id=session.session_id,
        properties={
            "voice_answers_used": check.used,
            "voice_answers_limit": check.limit,
            "enforced": enforced,
        },
    )
    if not enforced:
        return Charge(key, voice_only)
    on_refused()
    raise limit_error(check.used, check.limit, check.resets_at)
