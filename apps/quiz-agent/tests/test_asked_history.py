"""The server remembers which questions it served to whom (#256 — differentiation
from AI assistants: server remembers asked questions).

Why it matters: "never repeats" is a product promise, and it used to rest on the
phone's list alone. After a reinstall or on a new phone questions came back, and
in a game together the guests' phones were never asked. Every test below starts
the second game with NO list from the phone, because that is the case the phone
cannot cover.

The tables these tests need are created on their own (never ``drop_all``), so
they run on the throwaway Postgres in CI and on any other SQLAlchemy database.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from quiz_shared.models.participant import Participant
from quiz_shared.models.question import Question
from quiz_shared.models.room import RoomGame

from app.api.deps import StartQuizRequest
from app.api.routes.quiz import start_quiz
from app.asked_history import HISTORY_CAP, AskedHistory
from app.auth.identity import AuthSubject
from app.db.base import Base
from app.db.engine import build_engine
from app.db.models import AnonymousIdentity, AskedQuestion
from app.quiz.flow import FlowResult, QuizFlowService
from app.session.manager import SessionManager
from app.usage.account_merge import fold_asked_history
from tests.conftest import require_db_url

pytestmark = pytest.mark.asyncio

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
TABLES = [AskedQuestion.__table__, AnonymousIdentity.__table__]


def _q(n: int) -> Question:
    return Question(
        id=f"q{n}",
        question=f"Question {n}?",
        type="text",
        correct_answer="a",
        topic="t",
        category="general",
        difficulty="medium",
        language="en",
    )


class Library:
    """Serves the first question nobody excluded, like the real retriever: the
    session's own list, the list on the request and the one kept on the session."""

    def __init__(self, count: int = 6):
        self.questions = [_q(i) for i in range(1, count + 1)]

    async def get_next_question(self, session, client_excluded_ids=None, **_):
        skip = (
            set(session.asked_question_ids)
            | set(client_excluded_ids or [])
            | set(session.client_excluded_ids)
            | set(session.server_excluded_ids)
        )
        return next((q for q in self.questions if q.id not in skip), None)

    async def pack_is_generating(self, pack_id):
        return False


@pytest_asyncio.fixture
async def sm() -> async_sessionmaker[AsyncSession]:
    engine = build_engine(require_db_url("asked history"))
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all, tables=TABLES)
        await conn.run_sync(Base.metadata.create_all, tables=TABLES)
    try:
        yield async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    finally:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all, tables=TABLES)
        await engine.dispose()


@pytest.fixture(autouse=True)
def _no_rate_limit(monkeypatch):
    from app import rate_limit

    monkeypatch.setattr(rate_limit.limiter, "enabled", False)


async def _start(manager, history, session, player, library):
    """The phone starts a game and sends NO excluded_question_ids."""
    request = SimpleNamespace(
        url=SimpleNamespace(path="/x"),
        headers={},
        app=SimpleNamespace(state=SimpleNamespace(asked_history=history)),
    )
    response = await start_quiz(
        request=request,
        session_id=session.session_id,
        body=StartQuizRequest(),
        session_manager=manager,
        question_retriever=library,
        usage_tracker=None,
        translation_service=None,
        tts_service=MagicMock(),
        audio=False,
        subject=AuthSubject(subject_id=player, is_legacy=False, authenticated=True),
    )
    return response.current_question.id


async def test_second_solo_game_skips_what_the_first_served(sm):
    # A reinstalled phone sends no list; the server's memory alone must keep the
    # player from hearing the same question again.
    manager, library, history = SessionManager(), Library(), AskedHistory(sm)
    first = await manager.create_session(user_id="u1")
    assert await _start(manager, history, first, "u1", library) == "q1"

    second = await manager.create_session(user_id="u1")
    assert await _start(manager, history, second, "u1", library) == "q2"


async def test_questions_after_the_first_are_remembered_too(sm):
    # Only the first question goes through /start; the rest are served by the
    # answer flow. A game that ends after three must leave three in the memory.
    manager, library, history = SessionManager(), Library(), AskedHistory(sm)
    session = await manager.create_session(user_id="u1")
    await _start(manager, history, session, "u1", library)
    flow = QuizFlowService(
        session_manager=manager,
        input_parser=None,
        question_retriever=library,
        answer_evaluator=None,
        tts_service=None,
        usage_tracker=None,
        translation_service=None,
        asked_history=history,
    )
    session = await manager.get_session(session.session_id)
    for n in (2, 3):
        await flow._advance_to_question(session, _q(n), FlowResult(), False)

    assert await history.excluded_for(["u1"]) == ["q3", "q2", "q1"]


async def test_a_guest_in_a_game_together_is_remembered_and_heard(sm):
    # Guests' phones are never asked, so the server must know the guest's past
    # (the room must not serve what the guest heard) and record the game for
    # every player, the host and the guests alike.
    manager, library, history = SessionManager(), Library(), AskedHistory(sm)
    guest_solo = await manager.create_session(user_id="jana")
    assert await _start(manager, history, guest_solo, "jana", library) == "q1"

    room = await manager.create_session(user_id="host")
    room.mode = "multiplayer"
    room.room_game = RoomGame()
    room.participants = [
        Participant(
            participant_id="p1", user_id="host", display_name="H", is_host=True
        ),
        Participant(participant_id="p2", user_id="jana", display_name="J"),
    ]
    await manager.update_session(room)
    # The host has never played, only the guest knows q1.
    assert await _start(manager, history, room, "host", library) == "q2"

    # The guest's own phone was never asked, yet the room's question is now on
    # their record too: their next game skips both q1 and q2. The host only
    # heard q2, so q1 is still fresh for them.
    jana_later = await manager.create_session(user_id="jana")
    assert await _start(manager, history, jana_later, "jana", library) == "q3"
    host_later = await manager.create_session(user_id="host")
    assert await _start(manager, history, host_later, "host", library) == "q1"


@pytest.mark.parametrize(
    "field,value",
    [
        ("pack_id", "e5b8c1a2-0000-4000-8000-000000000abc"),
        ("daily_challenge_date", "2026-12-01"),
        ("shared_quiz_id", "sq1"),
    ],
)
async def test_packs_daily_and_shared_games_leave_no_history(sm, field, value):
    # Those are replayed on purpose or identical for everyone: counting them as
    # "heard" would empty the library for the player's normal games.
    manager, library, history = SessionManager(), Library(), AskedHistory(sm)
    session = await manager.create_session(user_id="u1")
    setattr(session, field, value)
    await manager.update_session(session)
    await _start(manager, history, session, "u1", library)

    assert await history.excluded_for(["u1"]) == []


async def test_history_follows_the_account_after_sign_in(sm):
    # An anonymous player who signs in with Apple must not hear the questions
    # again; a question both identities heard keeps the newer time.
    async with sm() as db:
        db.add_all(
            [
                AskedQuestion(subject_id="anon", question_id="q1", asked_at=T0),
                AskedQuestion(
                    subject_id="anon",
                    question_id="q2",
                    asked_at=T0 + timedelta(hours=2),
                ),
                AskedQuestion(
                    subject_id="acct",
                    question_id="q2",
                    asked_at=T0 + timedelta(hours=1),
                ),
                AnonymousIdentity(anon_id="anon", upgraded_to_user_id="acct"),
            ]
        )
        await db.commit()
    async with sm() as db:
        await fold_asked_history(db, "anon", "acct")
        await db.commit()

    async with sm() as db:
        rows = (await db.execute(select(AskedQuestion))).scalars().all()
    assert {(r.subject_id, r.question_id) for r in rows} == {
        ("acct", "q1"),
        ("acct", "q2"),
    }
    newer = next(r for r in rows if r.question_id == "q2")
    assert newer.asked_at.replace(tzinfo=timezone.utc) == T0 + timedelta(hours=2)
    assert set(await AskedHistory(sm).excluded_for(["acct"])) == {"q1", "q2"}


async def test_sign_in_fold_is_part_of_the_account_merge(db_sessionmaker):
    # The fold only matters if sign-in really runs it (Postgres-only: the merge
    # touches usage, subscription and pack tables).
    from app.usage.account_merge import merge_anonymous_identity

    async with db_sessionmaker() as db:
        db.add_all(
            [
                AnonymousIdentity(anon_id="anon"),
                AskedQuestion(subject_id="anon", question_id="q9", asked_at=T0),
            ]
        )
        await db.commit()
    async with db_sessionmaker() as db:
        await merge_anonymous_identity(db, "anon", "acct")
        await db.commit()

    assert await AskedHistory(db_sessionmaker).excluded_for(["acct"]) == ["q9"]


async def test_history_is_found_under_every_identity_of_the_person(sm):
    # A device that signed out returns to its anon id; its account's history
    # (written on another phone) must still keep questions away from it.
    async with sm() as db:
        db.add_all(
            [
                AnonymousIdentity(anon_id="anon", upgraded_to_user_id="acct"),
                AskedQuestion(subject_id="acct", question_id="q4", asked_at=T0),
            ]
        )
        await db.commit()

    assert await AskedHistory(sm).excluded_for(["anon"]) == ["q4"]


async def test_only_the_newest_questions_count_and_a_repeat_refreshes_the_time(sm):
    # Same window as the phone's own store, newest first; asking a question again
    # moves it back to the front instead of adding a second row.
    async with sm() as db:
        db.add_all(
            AskedQuestion(
                subject_id="u1", question_id=f"q{i}", asked_at=T0 + timedelta(seconds=i)
            )
            for i in range(HISTORY_CAP + 3)
        )
        await db.commit()
    history = AskedHistory(sm)
    ids = await history.excluded_for(["u1"])
    assert len(ids) == HISTORY_CAP and ids[0] == f"q{HISTORY_CAP + 2}"
    assert "q0" not in ids

    session = SimpleNamespace(user_id="u1", participants=[], is_quota_exempt=False)
    await history.record(session, "q5")
    async with sm() as db:
        rows = (
            (
                await db.execute(
                    select(AskedQuestion).where(AskedQuestion.question_id == "q5")
                )
            )
            .scalars()
            .all()
        )
    assert len(rows) == 1
    assert (await history.excluded_for(["u1"]))[0] == "q5"


async def test_a_failing_database_never_stops_a_question_being_served():
    # The player is waiting for the question; losing one history row only means
    # it may repeat once, so write and read errors are swallowed (and logged).
    broken = MagicMock(side_effect=RuntimeError("db down"))
    history = AskedHistory(broken)
    session = SimpleNamespace(user_id="u1", participants=[], is_quota_exempt=False)

    await history.record(session, "q1")
    assert await history.excluded_for(["u1"]) == []
