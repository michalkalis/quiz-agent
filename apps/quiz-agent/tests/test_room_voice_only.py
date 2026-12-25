"""A game together on the voice-only model (#256 task 256.5c).

Founder 2026-12-03: in a game together only the HOST's own voice answers count
against a limit; the room's questions count against nobody and guests never
pay. So for a host on a new build (behind ``voice_only_limit``) the room must
never end for ``usage_limit`` and never spend the host's daily bonus or pack
credits on a question, while the host's spoken answers are gated and paid
exactly like solo voice answers (allowance, then one credit each, then the
``voice_limit_reached`` refusal with typing still open). A guest's spoken
answer must never reach that gate: it charges the session owner (the host).
Released builds and the switch off keep today's rules, pinned at the end.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
import pytest_asyncio
from app.analytics.recorder import AppVersionMiddleware
from app.db.base import utcnow
from app.db.models import CreditLedger, DailyChallengePlay, DailyUsage
from app.rooms.service import RoomError
from app.usage.tracker import UsageTracker
from quiz_shared.models.question import Question
from sqlalchemy import func, select

from tests.test_room_play import OPEN, game  # noqa: F401  (fixture)
from tests.test_room_voice import _speak, voice  # noqa: F401  (fixture)
from tests.test_voice_only_limit import _isolate, _switch_on  # noqa: F401

pytestmark = pytest.mark.asyncio

NEW = "1.4 (120)"
OLD = "1.3 (95)"
FREE_LIMIT = 150  # the free monthly questions (old model)
VOICE_LIMIT = 30  # the free monthly voice answers pinned here
HOST = "host"

OPEN2 = Question(
    id="q_open2",
    question="What is the capital of Italy?",
    type="text",
    correct_answer="Rome",
    topic="geo",
    category="geography",
    difficulty="easy",
    language="en",
)


async def _seed(db, who=HOST, *, questions=0, voice_answers=0):
    async with db() as s:
        s.add(
            DailyUsage(
                subject_id=who,
                usage_date=utcnow().date().replace(day=1),
                questions_count=questions,
                voice_answers=voice_answers,
            )
        )
        await s.commit()


async def _sum(db, column, who=HOST) -> int:
    async with db() as s:
        return int(
            (
                await s.execute(
                    select(func.coalesce(func.sum(column), 0)).where(
                        DailyUsage.subject_id == who
                    )
                )
            ).scalar_one()
        )


async def _credits(db, who=HOST) -> int:
    async with db() as s:
        return int(
            (
                await s.execute(
                    select(func.coalesce(func.sum(CreditLedger.delta), 0)).where(
                        CreditLedger.account_id == who
                    )
                )
            ).scalar_one()
        )


async def _grant(db, credits=0, bonus=False):
    async with db() as s:
        if credits:
            s.add(
                CreditLedger(account_id=HOST, delta=credits, kind="grant", reason="t")
            )
        if bonus:
            s.add(
                DailyChallengePlay(
                    subject_id=HOST,
                    challenge_date=utcnow().date(),
                    language="en",
                    finished_at=utcnow(),
                    score=10,
                    bonus_expires_at=utcnow() + timedelta(hours=6),
                )
            )
        await s.commit()


async def _bonus_used(db) -> int:
    async with db() as s:
        return int(
            (
                await s.execute(
                    select(func.coalesce(func.sum(DailyChallengePlay.bonus_used), 0))
                )
            ).scalar_one()
        )


@pytest_asyncio.fixture
async def room(game, voice, db_sessionmaker):  # noqa: F811
    """The room harness with the real usage tracker on the test database and
    the build header read per request, as in production."""
    tracker = UsageTracker(db_sessionmaker, voice_monthly_limit=VOICE_LIMIT)
    app = game.c._transport.app
    app.add_middleware(AppVersionMiddleware)
    app.state.usage_tracker = tracker
    app.state.auth_sessionmaker = db_sessionmaker
    game.service.play.flow.usage_tracker = tracker
    game.service.play.flow.question_retriever.questions.append(OPEN2)
    game.c.headers["X-App-Version"] = NEW
    game.db = db_sessionmaker
    return game


def _as(build):
    return {"X-App-Version": build} if build else {}


async def _answer_all(game, qid, text, who=(HOST, "jana", "peto")):  # noqa: F811
    for w in who:
        assert (await game.answer(w, qid, text)).status_code == 200


async def _to_open(game, qid="q_open"):  # noqa: F811
    """Everyone answers the A–D question, the host moves on and reads aloud."""
    await _answer_all(game, "q_mcq", "b")
    assert (await game.post("next")).status_code == 200
    assert (await game.post("open", question_id=qid)).status_code == 200


# ── (a) questions count against nobody ──────────────────────────────────────


async def test_host_on_new_build_without_question_quota_plays_the_whole_room(room):
    """A host past the old question limit must still start and finish the
    game, and no question may eat the bonus or a pack credit: on the new
    model credits buy voice answers only. Served questions are still counted."""
    await _switch_on(room.db)
    await _seed(room.db, questions=FREE_LIMIT)
    await _grant(room.db, credits=5, bonus=True)

    await room.setup(max_questions=3)  # /start: 200, not the quota 429
    await _to_open(room)
    await _answer_all(room, "q_open", "Paris")
    assert (await room.post("next")).status_code == 200
    await _answer_all(room, "q_open2", "Rome")
    end = (await room.post("next")).json()

    assert end["status"] == "finished" and end["finished_reason"] == "max_questions"
    assert await _credits(room.db) == 5
    assert await _bonus_used(room.db) == 0
    assert await _sum(room.db, DailyUsage.questions_count) == FREE_LIMIT + 3
    assert not [r for r in room.events.rows if r[0] == "quota_hit"]


# ── (b) the host's own voice is gated like solo ─────────────────────────────


async def test_host_past_voice_allowance_without_credits_types_and_the_game_goes_on(
    room,
):
    """The host pays for their own voice answers: past the allowance with no
    credits the microphone is refused (the code 1.4 explains), typing still
    answers, and the room is never stopped for it."""
    await _switch_on(room.db)
    await _seed(room.db, voice_answers=VOICE_LIMIT)
    await room.setup(max_questions=2)
    await _to_open(room)

    refused = await _speak(room, who=HOST)
    assert refused.status_code == 429
    assert refused.json()["detail"]["code"] == "voice_limit_reached"
    await _answer_all(room, "q_open", "Paris")  # the host types instead
    end = (await room.post("next")).json()
    assert end["finished_reason"] == "max_questions"
    assert await _sum(room.db, DailyUsage.voice_answers) == VOICE_LIMIT


# ── (c) one credit per host voice answer ────────────────────────────────────


async def test_host_with_credits_spends_one_per_voice_answer_and_none_on_a_retry(
    room, monkeypatch
):
    """Credits are money: each spoken answer past the allowance costs exactly
    one, and an upload the host must repeat (storing the answer failed after
    the charge) must not cost a second."""
    await _switch_on(room.db)
    await _seed(room.db, voice_answers=VOICE_LIMIT)
    await _grant(room.db, credits=3)
    await room.setup(max_questions=3)
    await _to_open(room)

    assert (await _speak(room, who=HOST)).status_code == 200
    assert await _credits(room.db) == 2
    await _answer_all(room, "q_open", "Paris", who=("jana", "peto"))
    assert (await room.post("next")).status_code == 200
    assert (await room.post("open", question_id="q_open2")).status_code == 200

    play = room.service.play
    real_answer = play.answer
    failed = []

    async def fails_once(*args, **kwargs):
        if not failed:
            failed.append(1)
            raise RoomError(503, "storage hiccup")
        return await real_answer(*args, **kwargs)

    monkeypatch.setattr(play, "answer", fails_once)
    r = await _speak(room, who=HOST, qid="q_open2")
    assert r.status_code == 503, r.text
    assert await _credits(room.db) == 1
    assert (
        await _speak(room, who=HOST, qid="q_open2")
    ).status_code == 200  # the same answer
    assert await _credits(room.db) == 1
    assert await _sum(room.db, DailyUsage.voice_answers) == VOICE_LIMIT + 2


# ── (d) guests never pay and never charge the host ──────────────────────────


@pytest.mark.parametrize("guest_build", [NEW, OLD, None])
async def test_guest_voice_never_refused_and_never_charges_the_host(room, guest_build):
    """A guest's answer is keyed on the room session, whose owner is the
    host: it must never be refused for the host's empty allowance, nor add to
    the host's voice count or spend the host's credit, whatever build the
    guest runs."""
    await _switch_on(room.db)
    await _seed(room.db, voice_answers=VOICE_LIMIT)
    await _grant(room.db, credits=1)
    await room.setup(max_questions=2)
    await _to_open(room)

    for guest in ("jana", "peto"):
        room.c.headers.pop("X-App-Version", None)
        room.c.headers.update(_as(guest_build))
        assert (await _speak(room, who=guest)).status_code == 200
    assert await _sum(room.db, DailyUsage.voice_answers) == VOICE_LIMIT
    assert await _credits(room.db) == 1
    for guest in ("jana", "peto"):
        assert await _sum(room.db, DailyUsage.voice_answers, guest) == 0


# ── (e) released builds and the switch off: today's rules ───────────────────


@pytest.mark.parametrize("build, switch", [(OLD, True), (NEW, False), (None, True)])
async def test_old_build_or_switch_off_keeps_todays_room_rules(room, build, switch):
    """Build 1.3 says "questions" on its screens: the host pays each served
    question and the room ends for ``usage_limit`` when the quota runs out,
    while a spoken answer in a room is never gated (as today)."""
    if switch:
        await _switch_on(room.db)
    room.c.headers.pop("X-App-Version", None)
    room.c.headers.update(_as(build))
    await _seed(room.db, questions=FREE_LIMIT - 2, voice_answers=VOICE_LIMIT)
    await room.setup(max_questions=3)
    await _to_open(room)

    assert (await _speak(room, who=HOST)).status_code == 200  # not gated
    assert await _sum(room.db, DailyUsage.voice_answers) == VOICE_LIMIT
    await _answer_all(room, "q_open", "Paris", who=("jana", "peto"))
    end = (await room.post("next")).json()
    assert end["finished_reason"] == "usage_limit"
    assert await _sum(room.db, DailyUsage.questions_count) == FREE_LIMIT
    assert [r for r in room.events.rows if r[0] == "quota_hit"]
