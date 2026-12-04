"""POST /sessions/{id}/questions/{qid}/report — players report a bad question (#255).

What these tests guard, and why:

* The founder decides which questions to pull by how many *different people*
  reported them (3 pull a question, 255.4). So one account holds one report per
  question: a second report replaces the first, and a retry from the app's
  offline queue never makes a second row or spends a limit.
* A report must point at a question the player really got in their own quiz,
  or the counts could be pushed by anyone holding a session id or a question id.
* The player's answer and verdict are what the server recorded, so a report
  that says "my answer should have counted" can be checked against the truth.
* The analytics event never carries the player's free text.
* Every refusal is a clear 4xx (the app drops or retries on it); a database
  blip is the retryable 503 the app already knows from submitting answers.
"""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError

from app.analytics.recorder import AnalyticsRecorder, drain_pending
from app.api import deps
from app.api.routes import question_reports as routes
from app.auth.account_service import erase_anonymous
from app.auth.data_export import export_trail
from app.auth.tokens import TokenService
from app.db.base import utcnow
from app.db.models import AnalyticsEvent, QuestionReport
from app.rate_limit import limiter
from app.session.manager import SessionManager
from quiz_shared.models.submit import Evaluation
from quiz_shared.models.room import RoomAnswer, RoomGame, RoomRound
from quiz_shared.models.participant import Participant
from quiz_shared.models.session import LastEvaluation

pytestmark = pytest.mark.asyncio

_SECRET = "t" * 64
PLAYER = "player-a"
OTHER = "player-b"


def _tokens() -> TokenService:
    return TokenService(
        secret=_SECRET,
        issuer="quiz-agent",
        audience="quiz-agent-clients",
        access_ttl_seconds=900,
    )


def _bearer(subject: str = PLAYER) -> dict[str, str]:
    return {"Authorization": f"Bearer {_tokens().create_access_token(subject)}"}


@pytest.fixture
def manager() -> SessionManager:
    return SessionManager()


@pytest_asyncio.fixture
async def client(db_sessionmaker, manager, monkeypatch):
    monkeypatch.setenv("LEGACY_USER_ID_GRACE", "off")
    monkeypatch.setattr(limiter, "enabled", False)
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(routes.router, prefix="/api/v1")
    app.state.token_service = _tokens()
    app.state.auth_sessionmaker = db_sessionmaker
    app.state.analytics = AnalyticsRecorder(db_sessionmaker)
    app.dependency_overrides[deps.get_session_manager] = lambda: manager
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


async def _quiz(manager: SessionManager, owner: str = PLAYER, **fields):
    """A quiz that served q1 and q2; the player answered q2 with "Diamant"."""
    session = await manager.create_session(user_id=owner)
    session.language = "sk"
    session.asked_question_ids = ["q1", "q2"]
    session.current_question_id = "q2"
    session.question_results = {"q1": "correct", "q2": "incorrect"}
    session.last_evaluation = LastEvaluation(
        question_id="q2",
        submitted_text="Diamant",
        evaluation=Evaluation(
            user_answer="Diamant",
            result="incorrect",
            points=0.0,
            correct_answer="Uhlík",
            question_id="q2",
        ),
    )
    for key, value in fields.items():
        setattr(session, key, value)
    await manager.update_session(session)
    return session


def _url(session_id: str, question_id: str = "q2") -> str:
    return f"/api/v1/sessions/{session_id}/questions/{question_id}/report"


BODY = {"reasons": ["answer_rejected"], "text": "Diamant je uhlík", "screen": "result"}


async def _rows(db_sessionmaker) -> list[QuestionReport]:
    async with db_sessionmaker() as db:
        return list((await db.execute(select(QuestionReport))).scalars())


async def test_report_stores_server_answer_and_verdict(
    client, manager, db_sessionmaker
):
    """The answer and verdict come from the session, not the app: the app
    cannot even send them, and the stored row matches what was graded."""
    session = await _quiz(manager, build_channel="testflight")
    resp = await client.post(
        _url(session.session_id),
        json={**BODY, "player_answer": "forged", "verdict": "correct"},
        headers={**_bearer(), "X-App-Version": "1.3 (96)"},
    )
    assert resp.status_code == 200, resp.text
    assert set(resp.json()) == {"id"}

    [row] = await _rows(db_sessionmaker)
    assert str(row.id) == resp.json()["id"]
    assert (row.subject_id, row.question_id, row.session_id) == (
        PLAYER,
        "q2",
        session.session_id,
    )
    assert row.player_answer == "Diamant"
    assert row.verdict == "incorrect"
    assert row.reasons == ["answer_rejected"]
    assert row.text == "Diamant je uhlík"
    assert row.language == "sk"
    assert row.app_version == "1.3 (96)"
    # Tester reports must be separable from store players' (plan: filter).
    assert row.build_channel == "testflight"
    assert row.screen == "result"
    assert row.game_kind == "solo"


async def test_earlier_question_gets_verdict_without_answer_text(
    client, manager, db_sessionmaker
):
    """Only the latest answer's text is on record; an earlier question still
    carries its verdict, and a store build is marked as such."""
    session = await _quiz(manager)
    resp = await client.post(
        _url(session.session_id, "q1"),
        json={"reasons": ["wrong_fact"], "screen": "question"},
        headers=_bearer(),
    )
    assert resp.status_code == 200
    [row] = await _rows(db_sessionmaker)
    assert (row.player_answer, row.verdict) == (None, "correct")
    assert row.build_channel == "app_store"
    assert row.text is None


async def test_game_together_reads_the_hosts_own_answer(
    client, manager, db_sessionmaker
):
    """In a game together the verdict lives on the round, per player."""
    game = RoomGame(
        rounds=[
            RoomRound(
                question_id="q9",
                number=1,
                question={},
                is_open=True,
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
    session = await _quiz(
        manager,
        mode="multiplayer",
        room_game=game,
        participants=[
            Participant(participant_id="p-host", user_id=PLAYER, display_name="H"),
            Participant(participant_id="p-guest", user_id=None, display_name="G"),
        ],
    )
    resp = await client.post(
        _url(session.session_id, "q9"),
        json={"reasons": ["unclear"], "screen": "question"},
        headers=_bearer(),
    )
    assert resp.status_code == 200, resp.text
    [row] = await _rows(db_sessionmaker)
    assert (row.player_answer, row.verdict, row.game_kind) == (
        "Paríž",
        "correct",
        "together",
    )


async def test_someone_elses_quiz_is_refused_as_not_found(
    client, manager, db_sessionmaker
):
    """A leaked session id must not let a stranger add reports to it (#144:
    404, never 403, so the id's existence is not revealed)."""
    session = await _quiz(manager, owner=OTHER)
    resp = await client.post(_url(session.session_id), json=BODY, headers=_bearer())
    assert resp.status_code == 404
    assert await _rows(db_sessionmaker) == []


async def test_question_outside_the_quiz_is_refused(client, manager, db_sessionmaker):
    """Reports only count for questions the player was really served, so
    nobody can push a question's count from a quiz that never had it."""
    session = await _quiz(manager)
    resp = await client.post(
        _url(session.session_id, "q-never-served"), json=BODY, headers=_bearer()
    )
    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "question_not_in_quiz"
    assert await _rows(db_sessionmaker) == []


async def test_missing_auth_is_refused(client, manager):
    session = await _quiz(manager)
    resp = await client.post(_url(session.session_id), json=BODY)
    assert resp.status_code == 401


@pytest.mark.parametrize(
    "body", [{"reasons": [], "screen": "question"}, {"screen": "result"}]
)
async def test_a_report_without_a_reason_is_a_plain_flag(
    client, manager, db_sessionmaker, body
):
    """Founder, 2026-12-03: sending must not require a reason. A bare flag
    still counts as one player reporting the question."""
    session = await _quiz(manager)
    resp = await client.post(_url(session.session_id), json=body, headers=_bearer())
    assert resp.status_code == 200
    (row,) = await _rows(db_sessionmaker)
    assert row.reasons == []
    assert row.screen == body["screen"]


@pytest.mark.parametrize(
    "body",
    [
        {"reasons": ["boring"], "screen": "question"},  # not one of the eight
        {"reasons": ["unclear"], "screen": "elsewhere"},
        {"reasons": ["unclear"], "screen": "question", "text": "x" * 501},
    ],
)
async def test_invalid_body_is_a_clear_422(client, manager, db_sessionmaker, body):
    session = await _quiz(manager)
    resp = await client.post(_url(session.session_id), json=body, headers=_bearer())
    assert resp.status_code == 422
    assert await _rows(db_sessionmaker) == []


async def test_second_report_replaces_the_first(client, manager, db_sessionmaker):
    """One account = one report per question, so the counts per question
    count people, and the latest reasons are the ones kept."""
    session = await _quiz(manager)
    first = await client.post(_url(session.session_id), json=BODY, headers=_bearer())
    second = await client.post(
        _url(session.session_id),
        json={"reasons": ["wrong_fact", "source"], "screen": "result"},
        headers=_bearer(),
    )
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    [row] = await _rows(db_sessionmaker)
    assert row.reasons == ["wrong_fact", "source"]
    assert row.text is None


async def test_two_people_make_two_reports(client, manager, db_sessionmaker):
    mine = await _quiz(manager)
    theirs = await _quiz(manager, owner=OTHER)
    await client.post(_url(mine.session_id), json=BODY, headers=_bearer())
    await client.post(_url(theirs.session_id), json=BODY, headers=_bearer(OTHER))
    rows = await _rows(db_sessionmaker)
    assert sorted(r.subject_id for r in rows) == [PLAYER, OTHER]


async def test_retry_is_idempotent_and_spends_nothing(client, manager, db_sessionmaker):
    """The app resends from its queue when an answer is lost. The retry gets
    the same id, writes nothing new and fires no second event, so it can
    never be refused by the limits nor double a count."""
    session = await _quiz(manager)
    first = await client.post(_url(session.session_id), json=BODY, headers=_bearer())
    await drain_pending()
    async with db_sessionmaker() as db:
        stamp = (await db.execute(select(QuestionReport.updated_at))).scalar_one()

    # Even at the minute limit, the retry of a stored report goes through.
    with (
        patch.object(routes, "MINUTE_LIMIT", 0),
        patch.object(routes, "DAILY_LIMIT", 0),
    ):
        retry = await client.post(
            _url(session.session_id), json=BODY, headers=_bearer()
        )
    await drain_pending()
    assert retry.status_code == 200
    assert retry.json() == first.json()
    async with db_sessionmaker() as db:
        assert (
            await db.execute(select(QuestionReport.updated_at))
        ).scalar_one() == stamp
        events = list(
            (
                await db.execute(
                    select(AnalyticsEvent).where(
                        AnalyticsEvent.name == "question_reported"
                    )
                )
            ).scalars()
        )
    assert len(events) == 1


async def test_event_fired_without_the_text(client, manager, db_sessionmaker):
    """The founder reads the text on the reports page; analytics only learns
    that there was some (privacy allowlist, #51)."""
    session = await _quiz(manager)
    await client.post(_url(session.session_id), json=BODY, headers=_bearer())
    await drain_pending()
    async with db_sessionmaker() as db:
        [event] = list(
            (
                await db.execute(
                    select(AnalyticsEvent).where(
                        AnalyticsEvent.name == "question_reported"
                    )
                )
            ).scalars()
        )
    assert event.subject_id == PLAYER
    assert event.properties["reasons"] == "answer_rejected"
    assert event.properties["has_text"] is True
    assert event.properties["answered"] is True
    assert event.properties["replaced"] is False
    assert event.properties["question_id"] == "q2"
    assert "Diamant" not in str(event.properties)
    assert "text" not in event.properties


async def test_daily_limit_refuses_new_questions_only(client, manager, db_sessionmaker):
    """20 different questions a day per account; past that a clear 429, but
    changing a report already made that day is still allowed."""
    session = await _quiz(manager)
    with patch.object(routes, "DAILY_LIMIT", 1):
        ok = await client.post(_url(session.session_id), json=BODY, headers=_bearer())
        # Let the minute window pass so only the daily limit is in play.
        async with db_sessionmaker() as db:
            await db.execute(
                update(QuestionReport).values(
                    updated_at=utcnow() - timedelta(minutes=5)
                )
            )
            await db.commit()
        refused = await client.post(
            _url(session.session_id, "q1"), json=BODY, headers=_bearer()
        )
        changed = await client.post(
            _url(session.session_id),
            json={"reasons": ["unclear"], "screen": "result"},
            headers=_bearer(),
        )
    assert ok.status_code == 200
    assert refused.status_code == 429
    assert refused.json()["detail"]["code"] == "report_limit_daily"
    assert changed.status_code == 200
    assert len(await _rows(db_sessionmaker)) == 1


async def test_minute_limit_refuses_a_burst(client, manager, db_sessionmaker):
    """10 a minute per account stops a script; the app retries later."""
    session = await _quiz(manager)
    with patch.object(routes, "MINUTE_LIMIT", 1):
        ok = await client.post(_url(session.session_id), json=BODY, headers=_bearer())
        refused = await client.post(
            _url(session.session_id, "q1"), json=BODY, headers=_bearer()
        )
    assert ok.status_code == 200
    assert refused.status_code == 429
    assert refused.json()["detail"]["code"] == "report_limit_minute"


async def test_database_blip_is_a_retryable_503(client, manager):
    """A dropped connection must reach the app as the 503 it retries on,
    never a 500 that it would treat as final."""
    session = await _quiz(manager)
    blip = OperationalError("SELECT 1", {}, Exception("connection reset"))
    with patch.object(manager, "get_session", AsyncMock(side_effect=blip)):
        resp = await client.post(_url(session.session_id), json=BODY, headers=_bearer())
    assert resp.status_code == 503


async def _expire(manager: SessionManager, session) -> None:
    session.expires_at = utcnow() - timedelta(minutes=1)
    await manager.update_session(session)
    assert await manager.get_session(session.session_id) is None


async def test_report_after_the_quiz_expired_is_kept_and_checked(
    client, manager, db_sessionmaker
):
    """A report made offline is sent when the phone is back online, often
    after the 30-minute session ended. It must not be lost, and it is still
    checked against the ended quiz's record (owner, question, answer)."""
    session = await _quiz(manager)
    await _expire(manager, session)
    resp = await client.post(_url(session.session_id), json=BODY, headers=_bearer())
    assert resp.status_code == 200, resp.text
    [row] = await _rows(db_sessionmaker)
    assert row.late is True
    assert (row.player_answer, row.verdict, row.game_kind) == (
        "Diamant",
        "incorrect",
        "solo",
    )

    outside = await client.post(
        _url(session.session_id, "q-never-served"), json=BODY, headers=_bearer()
    )
    assert outside.status_code == 404


async def test_late_report_on_someone_elses_ended_quiz_is_refused(
    client, manager, db_sessionmaker
):
    """Ending does not loosen ownership: a stranger still gets the #144 404."""
    session = await _quiz(manager, owner=OTHER)
    await _expire(manager, session)
    resp = await client.post(_url(session.session_id), json=BODY, headers=_bearer())
    assert resp.status_code == 404
    assert await _rows(db_sessionmaker) == []


async def test_unknown_session_is_refused(client, db_sessionmaker):
    """Ended sessions stay on record, so an id with no record at all was
    never a quiz: nothing to check the report against."""
    resp = await client.post(_url("no-such-session"), json=BODY, headers=_bearer())
    assert resp.status_code == 404
    assert await _rows(db_sessionmaker) == []


async def test_reports_are_in_the_players_data_export(client, manager, db_sessionmaker):
    """GDPR Art. 15/20: the player's own words and answer are their data."""
    session = await _quiz(manager)
    await client.post(_url(session.session_id), json=BODY, headers=_bearer())
    async with db_sessionmaker() as db:
        trail = await export_trail(db, [PLAYER])
    [report] = trail["question_reports"]
    assert report["text"] == "Diamant je uhlík"
    assert report["player_answer"] == "Diamant"


async def test_erasing_the_player_deletes_their_reports(
    client, manager, db_sessionmaker
):
    """A report holds the player's own words and answer, so erasing their
    data (GDPR Art. 17) must take it too; others' reports stay."""
    mine = await _quiz(manager)
    theirs = await _quiz(manager, owner=OTHER)
    await client.post(_url(mine.session_id), json=BODY, headers=_bearer())
    await client.post(_url(theirs.session_id), json=BODY, headers=_bearer(OTHER))
    async with db_sessionmaker() as db:
        await erase_anonymous(db, PLAYER)
        await db.commit()
    assert [r.subject_id for r in await _rows(db_sessionmaker)] == [OTHER]
