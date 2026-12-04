"""The daily-challenge reward as voice answers on the voice-only model (#256
task 256.5b).

Founder 2026-12-03: on the voice-only model play without voice is unlimited,
so a reward of "extra questions" would be worth nothing; a finished daily
challenge earns extra VOICE answers for today instead. Past the monthly voice
allowance the bonus is spent first, then pack credits (bought money, so they
keep longest), then voice is refused. One answer pays once, also on a retry
after the daily purge of the ``usage_counters`` markers. Released builds keep
today's reward: extra questions, never touched by a voice answer.
"""

from __future__ import annotations

import pytest
from app.db.base import utcnow
from app.db.models import UsageCounter
from app.usage.tracker import UsageTracker
from sqlalchemy import delete

from tests import test_voice_only_limit as only
from tests.test_answer_retry_contract import _SUBJECT
from tests.test_voice_allowance import _seed
from tests.test_voice_credits import _answer, _voice_debits, _voice_used
from tests.test_voice_only_limit import (
    NEW,
    _bonus_used,
    _credits,
    _grant_bonus,
    _grant_credits,
    _plus,
    _switch_on,
)

misc_client = only.misc_client
_isolate = only._isolate

pytestmark = pytest.mark.asyncio

LIMIT = 30  # the free voice allowance pinned in these tests
BONUS = 15  # ``_grant_bonus``: score 10 = base 10 + top-score extra 5


def _tracker(db) -> UsageTracker:
    return UsageTracker(db, voice_monthly_limit=LIMIT)


async def test_bonus_buys_voice_answers_past_the_allowance_before_credits(
    db_sessionmaker,
):
    """The reward must be worth something on the new model: past the monthly
    allowance it pays for voice answers, and a bought credit is only spent
    once today's bonus is gone."""
    await _seed(db_sessionmaker, voice=LIMIT)
    await _grant_bonus(db_sessionmaker)
    await _grant_credits(db_sessionmaker, 1)
    tracker = _tracker(db_sessionmaker)

    for i in range(BONUS):
        assert await _answer(tracker, f"voice_answer:s:{i}") is True
    assert (await _bonus_used(db_sessionmaker), await _credits(db_sessionmaker)) == (
        BONUS,
        1,
    )
    assert await _answer(tracker, "voice_answer:s:credit") is True
    assert await _credits(db_sessionmaker) == 0
    assert await _answer(tracker, "voice_answer:s:refused") is False


async def test_bonus_alone_lifts_the_voice_limit_for_a_player_without_credits(
    db_sessionmaker,
):
    """A free player who finished the challenge but bought nothing may still
    answer by voice past the allowance (the gate must see the bonus)."""
    await _seed(db_sessionmaker, voice=LIMIT)
    await _grant_bonus(db_sessionmaker)

    assert await _answer(_tracker(db_sessionmaker), "voice_answer:s:q") is True
    assert await _bonus_used(db_sessionmaker) == 1


async def test_a_retried_answer_spends_one_bonus_answer_even_after_the_purge(
    db_sessionmaker,
):
    """The app re-uploads an answer whose response was lost, possibly after
    the daily purge: the player must not lose a second bonus answer, and the
    retry must not fall through to a credit either."""
    await _seed(db_sessionmaker, voice=LIMIT)
    await _grant_bonus(db_sessionmaker)
    await _grant_credits(db_sessionmaker, 2)
    tracker = _tracker(db_sessionmaker)
    key = "voice_answer:s:q"

    assert await _answer(tracker, key) is True
    assert await _answer(tracker, key) is True
    async with db_sessionmaker() as s:
        # The next day's purge drops every row dated before that day.
        await s.execute(
            delete(UsageCounter).where(UsageCounter.usage_date <= utcnow().date())
        )
        await s.commit()
    assert await _answer(tracker, key) is True

    assert await _bonus_used(db_sessionmaker) == 1
    assert (await _credits(db_sessionmaker), await _voice_debits(db_sessionmaker)) == (
        2,
        0,
    )
    assert await _voice_used(db_sessionmaker) == LIMIT + 1


async def test_plus_gets_no_bonus_as_on_the_old_model(db_sessionmaker):
    """Subscribers are not offered the reward (the challenge screen hides it),
    so their voice answers past 1,000 go straight to credits."""
    await _plus(db_sessionmaker)
    await _seed(db_sessionmaker, voice=1000)
    await _grant_bonus(db_sessionmaker)
    await _grant_credits(db_sessionmaker, 1)
    tracker = UsageTracker(db_sessionmaker, plus_voice_monthly_limit=1000)

    assert await _answer(tracker, "voice_answer:s:q") is True
    assert (await _bonus_used(db_sessionmaker), await _credits(db_sessionmaker)) == (
        0,
        0,
    )


async def test_old_model_voice_never_spends_the_bonus_and_questions_still_do(
    db_sessionmaker,
):
    """Released builds keep today's reward: extra questions. A voice answer
    there must not eat into it, and a served question still spends it."""
    await _seed(db_sessionmaker, voice=LIMIT - 1)
    await _grant_bonus(db_sessionmaker)
    tracker = _tracker(db_sessionmaker)

    await tracker.record_voice_answer(_SUBJECT, "voice_answer:s:q")
    assert await _bonus_used(db_sessionmaker) == 0
    check = await tracker.check_voice_answer(_SUBJECT, "voice_answer:s:next")
    assert check.allowed is False  # the old voice cap ignores the bonus

    await tracker.record_question(_SUBJECT)
    assert await _bonus_used(db_sessionmaker) == 1


async def test_usage_me_voice_remaining_includes_the_bonus_on_new_builds_only(
    misc_client, db_sessionmaker
):
    """The new app shows voice answers left = allowance left + today's bonus +
    credits; released builds see exactly today's fields."""
    await _switch_on(db_sessionmaker)
    await _seed(db_sessionmaker, voice=LIMIT - 2)
    await _grant_bonus(db_sessionmaker)
    await _grant_credits(db_sessionmaker, 4)

    old = (
        await misc_client.get("/api/v1/usage/me", headers={"X-App-Version": "1.3 (95)"})
    ).json()
    new = (
        await misc_client.get("/api/v1/usage/me", headers={"X-App-Version": NEW})
    ).json()

    assert "monthly_voice_remaining" not in old
    assert {k: new[k] for k in old} == old
    assert (new["monthly_voice_limit"], new["monthly_voice_remaining"]) == (
        LIMIT,
        2 + BONUS + 4,
    )
