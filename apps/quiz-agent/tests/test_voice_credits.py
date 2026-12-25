"""Pack credits are spent on voice answers on the voice-only model (#256 task
256.5b, second slice).

On the voice-only model only voice answers have a monthly limit, so a pack
credit (bought money) must buy exactly one voice answer past it: one answer,
one credit, never two, even when the app retries the upload or the daily purge
of the ``usage_counters`` markers has forgotten the answer. Released builds
keep today's rule (a positive balance means voice is not limited, and voice
never debits a credit), so these tests pin both models side by side.
"""

from __future__ import annotations

import asyncio

import pytest
from app.analytics.recorder import AppVersionMiddleware
from app.db.models import CreditLedger, DailyUsage, UsageCounter
from app.usage import voice_allowance
from app.usage.tracker import UsageTracker
from quiz_shared.models.phase import SessionPhase
from sqlalchemy import delete, func, select

from tests import test_answer_retry_contract as contract
from tests import test_voice_only_limit as only
from tests.test_answer_retry_contract import _SUBJECT
from tests.test_voice_allowance import NEW_BUILD, _harness, _seed
from tests.test_voice_only_limit import NEW, _credits, _grant_credits, _switch_on

client_for = contract.client_for
misc_client = only.misc_client
_isolate = only._isolate

pytestmark = pytest.mark.asyncio

LIMIT = 30  # the free voice allowance pinned in these tests


async def _voice_used(db) -> int:
    async with db() as s:
        return int(
            (
                await s.execute(
                    select(func.coalesce(func.sum(DailyUsage.voice_answers), 0)).where(
                        DailyUsage.subject_id == _SUBJECT
                    )
                )
            ).scalar_one()
        )


async def _voice_debits(db) -> int:
    async with db() as s:
        return int(
            (
                await s.execute(
                    select(func.count()).where(
                        CreditLedger.account_id == _SUBJECT,
                        CreditLedger.voice_answer_key.is_not(None),
                    )
                )
            ).scalar_one()
        )


async def _new_build_client(client_for, db, header=NEW):
    h = _harness(db, NEW_BUILD, voice_limit=LIMIT)
    h.app.add_middleware(AppVersionMiddleware)
    c = await client_for(h)
    c.headers["X-App-Version"] = header
    return h, c


async def _answer(tracker, key) -> bool:
    """The gate, then the charge, as ``/voice/submit`` runs them."""
    if not (await tracker.check_voice_answer(_SUBJECT, key, voice_only=True)).allowed:
        return False
    await tracker.record_voice_answer(_SUBJECT, key, voice_only=True)
    return True


# ── (a) credits buy voice answers past the allowance, one each ─────────────


async def test_three_credits_buy_three_voice_answers_then_voice_stops(
    client_for, db_sessionmaker
):
    """A player who bought credits gets exactly as many extra voice answers as
    credits; then voice is refused while typing still answers the question."""
    await _switch_on(db_sessionmaker)
    await _seed(db_sessionmaker, voice=LIMIT)
    await _grant_credits(db_sessionmaker, 3)
    h, c = await _new_build_client(client_for, db_sessionmaker)

    assert (await h.voice(c, "curling")).status_code == 200  # through the route
    assert await _credits(db_sessionmaker) == 2
    for key in ("voice_answer:s2:a", "voice_answer:s2:b"):
        assert await _answer(h.tracker, key) is True
    assert await _credits(db_sessionmaker) == 0
    assert await _answer(h.tracker, "voice_answer:s2:c") is False

    # The next question is on screen (the app moved on after the verdict).
    h.manager.stored = h.manager.stored.model_copy(
        update={"phase": SessionPhase.ASKING, "current_question_id": "q_next"}
    )
    refused = await h.voice(c, "curling", question_id="q_next")
    assert refused.status_code == 429
    assert refused.json()["detail"]["code"] == "voice_limit_reached"
    assert (await h.text(c, "c", question_id="q_next")).status_code == 200
    assert await _credits(db_sessionmaker) == 0  # never below zero


# ── (b)/(c) one answer, one credit ──────────────────────────────────────────


async def test_the_same_answer_twice_debits_one_credit(db_sessionmaker):
    """A lost response makes the app upload the same answer again: the player
    must not pay twice, and the retry must not be refused at zero credits."""
    await _seed(db_sessionmaker, voice=LIMIT)
    await _grant_credits(db_sessionmaker, 1)
    tracker = UsageTracker(db_sessionmaker, voice_monthly_limit=LIMIT)

    assert await _answer(tracker, "voice_answer:s:q") is True
    assert await _answer(tracker, "voice_answer:s:q") is True
    assert await _credits(db_sessionmaker) == 0
    assert await _voice_debits(db_sessionmaker) == 1


async def test_the_same_answer_after_the_marker_purge_debits_one_credit(
    db_sessionmaker,
):
    """The ``usage_counters`` marker is purged daily; the ledger row itself
    must remember the answer, or a retry after midnight costs a second credit."""
    await _seed(db_sessionmaker, voice=LIMIT)
    await _grant_credits(db_sessionmaker, 2)
    tracker = UsageTracker(db_sessionmaker, voice_monthly_limit=LIMIT)
    assert await _answer(tracker, "voice_answer:s:q") is True

    async with db_sessionmaker() as s:
        await s.execute(delete(UsageCounter))  # what the daily purge does
        await s.commit()
    assert await _answer(tracker, "voice_answer:s:q") is True

    assert await _credits(db_sessionmaker) == 1
    assert await _voice_debits(db_sessionmaker) == 1
    assert await _voice_used(db_sessionmaker) == LIMIT + 1


# ── (d) the allowance comes first ───────────────────────────────────────────


async def test_answers_within_the_allowance_touch_no_credit(db_sessionmaker):
    """Credits are bought for voice beyond the monthly allowance, so the
    allowance is used first and only the answer past it is debited."""
    await _seed(db_sessionmaker, voice=LIMIT - 1)
    await _grant_credits(db_sessionmaker, 3)
    tracker = UsageTracker(db_sessionmaker, voice_monthly_limit=LIMIT)

    assert await _answer(tracker, "voice_answer:s:1") is True
    assert await _credits(db_sessionmaker) == 3
    assert await _answer(tracker, "voice_answer:s:2") is True
    assert await _credits(db_sessionmaker) == 2


# ── (e) old model: exactly today ────────────────────────────────────────────


@pytest.mark.parametrize("switch_on, header", [(True, "1.3 (95)"), (False, NEW)])
async def test_old_model_with_credits_has_unlimited_voice_and_pays_nothing(
    client_for, db_sessionmaker, switch_on, header
):
    """Released builds and the switch off: a credit balance means voice is not
    limited, and a voice answer never costs a credit (today's behaviour)."""
    if switch_on:
        await _switch_on(db_sessionmaker)
    await _seed(db_sessionmaker, voice=LIMIT + 5)
    await _grant_credits(db_sessionmaker, 3)
    h, c = await _new_build_client(client_for, db_sessionmaker, header)

    assert (await h.voice(c, "curling")).status_code == 200
    assert await _credits(db_sessionmaker) == 3
    assert await _voice_used(db_sessionmaker) == LIMIT + 6  # still counted


# ── (f) only a usable transcript is paid for ────────────────────────────────


async def test_an_unusable_transcript_debits_nothing(client_for, db_sessionmaker):
    """Nothing heard is not an answer: it must not cost a credit."""
    await _switch_on(db_sessionmaker)
    await _seed(db_sessionmaker, voice=LIMIT)
    await _grant_credits(db_sessionmaker, 2)
    h, c = await _new_build_client(client_for, db_sessionmaker)

    resp = await h.voice(c, "")
    assert resp.status_code != 200
    assert await _credits(db_sessionmaker) == 2
    assert await _voice_used(db_sessionmaker) == LIMIT


# ── (g) /usage/me ───────────────────────────────────────────────────────────


async def test_usage_me_remaining_counts_credits_on_the_new_model_only(
    misc_client, db_sessionmaker
):
    """The new app shows voice answers left = allowance left + credits; the
    limit stays the monthly number. Old builds keep "not limited"."""
    await _switch_on(db_sessionmaker)
    await _seed(db_sessionmaker, voice=LIMIT - 2)
    await _grant_credits(db_sessionmaker, 4)

    old = (
        await misc_client.get("/api/v1/usage/me", headers={"X-App-Version": "1.3 (95)"})
    ).json()
    new = (
        await misc_client.get("/api/v1/usage/me", headers={"X-App-Version": NEW})
    ).json()

    assert "monthly_voice_remaining" not in old
    assert (old["voice_answers_limit"], old["voice_answers_remaining"]) == (None, None)
    assert {k: new[k] for k in old} == old
    assert (new["monthly_voice_limit"], new["monthly_voice_remaining"]) == (LIMIT, 6)


# ── (h) failed writes ───────────────────────────────────────────────────────


async def test_a_failed_write_neither_debits_without_counting_nor_twice(
    db_sessionmaker, monkeypatch
):
    """Chosen failure behaviour: fail open. A write that fails rolls back the
    marker, the count and the debit together, so that answer is free (the
    player still gets the verdict) and is never debited without being counted;
    its retry then debits exactly one credit."""
    await _seed(db_sessionmaker, voice=LIMIT)
    await _grant_credits(db_sessionmaker, 2)
    tracker = UsageTracker(db_sessionmaker, voice_monthly_limit=LIMIT)
    real = UsageTracker._debit_one_credit

    async def _debit_then_fail(self, *args, **kwargs):
        await real(self, *args, **kwargs)
        raise RuntimeError("connection lost")

    monkeypatch.setattr(UsageTracker, "_debit_one_credit", _debit_then_fail)
    key = "voice_answer:s:q"
    assert await tracker.record_voice_answer(_SUBJECT, key, voice_only=True) is False
    assert (await _credits(db_sessionmaker), await _voice_used(db_sessionmaker)) == (
        2,
        LIMIT,
    )
    async with db_sessionmaker() as s:
        assert not await voice_allowance.already_charged(s, _SUBJECT, key)

    monkeypatch.setattr(UsageTracker, "_debit_one_credit", real)
    assert await tracker.record_voice_answer(_SUBJECT, key, voice_only=True) is True
    assert await tracker.record_voice_answer(_SUBJECT, key, voice_only=True) is False
    assert await _credits(db_sessionmaker) == 1


async def test_two_answers_racing_for_the_last_credit_spend_it_once(db_sessionmaker):
    """Both passed the gate with one credit left: the per-account lock lets
    only one debit it; the other is counted but free, never a balance of -1."""
    await _seed(db_sessionmaker, voice=LIMIT)
    await _grant_credits(db_sessionmaker, 1)
    tracker = UsageTracker(db_sessionmaker, voice_monthly_limit=LIMIT)

    await asyncio.gather(
        tracker.record_voice_answer(_SUBJECT, "voice_answer:s:1", voice_only=True),
        tracker.record_voice_answer(_SUBJECT, "voice_answer:s:2", voice_only=True),
    )

    assert await _credits(db_sessionmaker) == 0
    assert await _voice_debits(db_sessionmaker) == 1
    assert await _voice_used(db_sessionmaker) == LIMIT + 2
