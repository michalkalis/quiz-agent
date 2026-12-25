"""POST /rooms/{room_id}/questions/{qid}/report — a guest of a game together
reports a question (#255).

Why it exists: the guest's app knows the room id, not the host's session id,
so the session route is out of reach. What these tests guard:

* Only a current member of the room may report; the question must have been
  asked in that room's game, or counts could be pushed by outsiders.
* The stored answer and verdict are the member's own from the server's record
  of the round, never the host's and never the app's.
* One account, one report per question and one daily/minute budget, whichever
  route it came through, so the two routes cannot double the allowance.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import select

from app.analytics.recorder import AnalyticsRecorder, drain_pending
from app.api import deps
from app.api.routes import question_reports as routes
from app.auth.tokens import TokenService
from app.db.base import utcnow
from app.db.models import AnalyticsEvent, QuestionReport
from app.rate_limit import limiter
from app.rooms.network import NetTickets
from app.rooms.service import RoomService
from app.rooms.store import MemoryRoomStore, Room
from app.session.manager import SessionManager
from quiz_shared.models.participant import Participant
from quiz_shared.models.room import RoomAnswer, RoomGame, RoomRound

pytestmark = pytest.mark.asyncio

_SECRET = "t" * 64
HOST = "host-a"
GUEST = "guest-b"
OUTSIDER = "outsider-c"
ROOM = "room-1"


def _tokens() -> TokenService:
    return TokenService(
        secret=_SECRET,
        issuer="quiz-agent",
        audience="quiz-agent-clients",
        access_ttl_seconds=900,
    )


def _bearer(subject: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {_tokens().create_access_token(subject)}"}


@pytest.fixture
def manager() -> SessionManager:
    return SessionManager()


@pytest.fixture
def store() -> MemoryRoomStore:
    return MemoryRoomStore()


@pytest_asyncio.fixture
async def client(db_sessionmaker, manager, store, monkeypatch):
    monkeypatch.setenv("LEGACY_USER_ID_GRACE", "off")
    monkeypatch.setattr(limiter, "enabled", False)
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(routes.router, prefix="/api/v1")
    app.state.token_service = _tokens()
    app.state.auth_sessionmaker = db_sessionmaker
    app.state.analytics = AnalyticsRecorder(db_sessionmaker)
    app.state.rooms = RoomService(manager, store, NetTickets(_SECRET))
    app.dependency_overrides[deps.get_session_manager] = lambda: manager
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


async def _room(manager, store):
    """A game together: q1 asked, host right, guest wrong."""
    session = await manager.create_session(user_id=HOST)
    session.language = "sk"
    session.mode = "multiplayer"
    session.room_code = ROOM
    session.asked_question_ids = ["q1"]
    session.current_question_id = "q1"
    session.participants = [
        Participant(participant_id="p-host", user_id=HOST, display_name="H"),
        Participant(participant_id="p-guest", user_id=GUEST, display_name="G"),
    ]
    session.room_game = RoomGame(
        rounds=[
            RoomRound(
                question_id="q1",
                number=1,
                question={},
                is_open=False,
                served_at=utcnow(),
                answers={
                    "p-host": RoomAnswer(answer="Paríž", at=utcnow(), result="correct"),
                    "p-guest": RoomAnswer(
                        answer="Rím", at=utcnow(), result="incorrect"
                    ),
                },
            )
        ]
    )
    await manager.update_session(session)
    now = utcnow()
    await store.insert(
        Room(
            ROOM,
            session.session_id,
            HOST,
            "tok",
            None,
            None,
            now,
            now + timedelta(hours=2),
        )
    )
    return session


def _url(question_id: str = "q1", room_id: str = ROOM) -> str:
    return f"/api/v1/rooms/{room_id}/questions/{question_id}/report"


BODY = {"reasons": ["unclear"], "text": "hm", "screen": "result"}


async def _rows(db_sessionmaker) -> list[QuestionReport]:
    async with db_sessionmaker() as db:
        return list((await db.execute(select(QuestionReport))).scalars())


async def test_guest_report_stores_their_own_answer_as_together(
    client, manager, store, db_sessionmaker
):
    """The guest's own verdict, not the host's, lands on a together row."""
    session = await _room(manager, store)
    resp = await client.post(_url(), json=BODY, headers=_bearer(GUEST))
    assert resp.status_code == 200, resp.text
    [row] = await _rows(db_sessionmaker)
    assert (row.subject_id, row.session_id) == (GUEST, session.session_id)
    assert (row.player_answer, row.verdict, row.game_kind) == (
        "Rím",
        "incorrect",
        "together",
    )
    await drain_pending()
    async with db_sessionmaker() as db:
        events = (
            (
                await db.execute(
                    select(AnalyticsEvent).where(
                        AnalyticsEvent.name == "question_reported"
                    )
                )
            )
            .scalars()
            .all()
        )
    assert len(events) == 1
    assert events[0].properties["game_kind"] == "together"
    assert "hm" not in str(events[0].properties)


async def test_member_without_a_recorded_answer_gets_it_empty(
    client, manager, store, db_sessionmaker
):
    """A guest who did not answer has no record; nothing is taken from the app."""
    session = await _room(manager, store)
    session.room_game.rounds[0].answers.pop("p-guest")
    await manager.update_session(session)
    resp = await client.post(
        _url(), json={**BODY, "player_answer": "forged"}, headers=_bearer(GUEST)
    )
    assert resp.status_code == 200, resp.text
    [row] = await _rows(db_sessionmaker)
    assert (row.player_answer, row.verdict) == (None, None)


async def test_non_member_is_refused_and_nothing_stored(
    client, manager, store, db_sessionmaker
):
    """A stranger who knows the room id must not add to the counts."""
    await _room(manager, store)
    resp = await client.post(_url(), json=BODY, headers=_bearer(OUTSIDER))
    assert resp.status_code == 404
    assert await _rows(db_sessionmaker) == []


async def test_unknown_room_is_refused(client, manager, store, db_sessionmaker):
    await _room(manager, store)
    resp = await client.post(_url(room_id="nope"), json=BODY, headers=_bearer(GUEST))
    assert resp.status_code == 404


async def test_question_not_asked_in_this_game_is_refused(
    client, manager, store, db_sessionmaker
):
    """Counts must point at questions the room really got."""
    await _room(manager, store)
    resp = await client.post(_url("q-other"), json=BODY, headers=_bearer(GUEST))
    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "question_not_in_quiz"
    assert await _rows(db_sessionmaker) == []


async def test_second_report_overwrites_and_other_accounts_add_rows(
    client, manager, store, db_sessionmaker
):
    """One account, one report per question, even across the two routes."""
    session = await _room(manager, store)
    await client.post(_url(), json=BODY, headers=_bearer(GUEST))
    resp = await client.post(
        _url(),
        json={"reasons": ["language"], "screen": "question"},
        headers=_bearer(GUEST),
    )
    assert resp.status_code == 200
    [row] = await _rows(db_sessionmaker)
    assert row.reasons == ["language"]
    # The host reports via the session route: another account, a second row.
    r2 = await client.post(
        f"/api/v1/sessions/{session.session_id}/questions/q1/report",
        json=BODY,
        headers=_bearer(HOST),
    )
    assert r2.status_code == 200, r2.text
    assert len(await _rows(db_sessionmaker)) == 2


async def test_limits_are_shared_between_the_routes(
    client, manager, store, db_sessionmaker
):
    """Reports through the session route spend the same minute budget, so the
    room route cannot be used to double it."""
    await _room(manager, store)
    solo = await manager.create_session(user_id=GUEST)
    solo.asked_question_ids = [f"x{i}" for i in range(routes.MINUTE_LIMIT)]
    await manager.update_session(solo)
    for i in range(routes.MINUTE_LIMIT):
        r = await client.post(
            f"/api/v1/sessions/{solo.session_id}/questions/x{i}/report",
            json=BODY,
            headers=_bearer(GUEST),
        )
        assert r.status_code == 200, r.text
    resp = await client.post(_url(), json=BODY, headers=_bearer(GUEST))
    assert resp.status_code == 429
    assert resp.json()["detail"]["code"] == "report_limit_minute"
