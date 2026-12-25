"""POST /sessions/{sid}/questions/{qid}/accept-answer — a point for an answer
that was not accepted (#255, step 255.5).

What these tests guard, and why:

* The founder decided the player may take the point themselves, so it must
  count everywhere like a correct answer (score, answered count, the stored
  verdict the statistics read) and be recorded separately (row + event flag).
* No limit on how often a player may report, but ONE question is worth ONE
  point: a repeated tap (or a retry from the offline queue) changes nothing.
* It is only for the last graded question of a solo quiz, and only for an
  "incorrect" verdict: never a skip or an already correct answer (free
  points), never an earlier question, never the daily challenge (a shared,
  comparable score) and never someone else's quiz.
* It is quota-free and does not advance the quiz.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import select

from app.analytics.recorder import AnalyticsRecorder, drain_pending
from app.api import deps
from app.api.routes import accept_answer as routes
from app.auth.tokens import TokenService
from app.db.models import AnalyticsEvent, AnswerAcceptance
from app.rate_limit import limiter
from app.session.manager import SessionManager
from quiz_shared.models.session import LastEvaluation, SessionPhase
from quiz_shared.models.submit import Evaluation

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


@pytest.fixture
def usage_tracker() -> MagicMock:
    return MagicMock()


@pytest_asyncio.fixture
async def client(db_sessionmaker, manager, usage_tracker, monkeypatch):
    monkeypatch.setenv("LEGACY_USER_ID_GRACE", "off")
    monkeypatch.setattr(limiter, "enabled", False)
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(routes.router, prefix="/api/v1")
    app.state.token_service = _tokens()
    app.state.auth_sessionmaker = db_sessionmaker
    app.state.analytics = AnalyticsRecorder(db_sessionmaker)
    question = SimpleNamespace(category="science", type="text", difficulty="easy")

    class _Retriever:
        async def get(self, question_id):
            return question

    app.dependency_overrides[deps.get_session_manager] = lambda: manager
    app.dependency_overrides[deps.get_question_retriever] = lambda: _Retriever()
    app.dependency_overrides[deps.get_usage_tracker] = lambda: usage_tracker
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


async def _quiz(manager, verdict="incorrect", owner=PLAYER, **fields):
    """Solo quiz, q1 right (1 point), q2 graded `verdict`, 2 answers counted."""
    session = await manager.create_session(user_id=owner)
    session.asked_question_ids = ["q1", "q2"]
    session.current_question_id = "q2"
    session.question_results = {"q1": "correct", "q2": verdict}
    session.participants[0].score = 1.0
    session.participants[0].answered_count = 2
    skipped = verdict == "skipped"
    session.last_evaluation = LastEvaluation(
        question_id="q2",
        submitted_text="Diamant",
        evaluation=Evaluation(
            user_answer="Diamant",
            result=verdict,
            points=1.0 if verdict == "correct" else 0.0,
            correct_answer="Uhlík",
            question_id="q2",
        ),
        points_awarded=1.0 if verdict == "correct" else 0.0,
        answered_count_delta=0 if skipped else 1,
    )
    for key, value in fields.items():
        setattr(session, key, value)
    await manager.update_session(session)
    return session


def _url(session_id: str, question_id: str = "q2") -> str:
    return f"/api/v1/sessions/{session_id}/questions/{question_id}/accept-answer"


async def _rows(db_sessionmaker):
    async with db_sessionmaker() as db:
        return list((await db.execute(select(AnswerAcceptance))).scalars())


async def _events(db_sessionmaker):
    await drain_pending()
    async with db_sessionmaker() as db:
        return list(
            (
                await db.execute(
                    select(AnalyticsEvent).where(
                        AnalyticsEvent.name == "answer_evaluated"
                    )
                )
            ).scalars()
        )


async def test_incorrect_becomes_a_point_everywhere(client, manager, db_sessionmaker):
    """The point must count like a correct answer in the score, the answered
    count and the verdict the long-term statistics read, and leave a row."""
    session = await _quiz(manager)
    resp = await client.post(_url(session.session_id), headers=_bearer())
    assert resp.status_code == 200, resp.text
    assert resp.json() == {
        "result": "correct",
        "self_accepted": True,
        "score": 2.0,
        "answered_count": 2,
    }
    stored = await manager.get_session(session.session_id)
    assert stored.participants[0].score == 2.0
    assert stored.question_results["q2"] == "correct"
    assert stored.last_evaluation.evaluation.result == "correct"
    assert stored.last_evaluation.self_accepted is True
    assert stored.current_question_id == "q2"  # does not advance
    [row] = await _rows(db_sessionmaker)
    assert (row.account_id, row.question_id, row.submitted_text) == (
        PLAYER,
        "q2",
        "Diamant",
    )
    assert row.session_id == session.session_id


async def test_event_carries_the_self_accepted_flag(client, manager, db_sessionmaker):
    """Statistics keep the latest answer_evaluated row per question; the flag
    lets the founder tell hand-accepted points from graded ones."""
    session = await _quiz(manager)
    await client.post(_url(session.session_id), headers=_bearer())
    [event] = await _events(db_sessionmaker)
    assert event.properties["result"] == "correct"
    assert event.properties["is_regrade"] is True
    assert event.properties["self_accepted"] is True
    assert event.properties["category"] == "science"


async def test_second_call_changes_nothing(client, manager, db_sessionmaker):
    """One question is one point, however often the button is tapped or the
    request is retried."""
    session = await _quiz(manager)
    first = await client.post(_url(session.session_id), headers=_bearer())
    second = await client.post(_url(session.session_id), headers=_bearer())
    assert second.status_code == 200
    assert second.json() == first.json()
    stored = await manager.get_session(session.session_id)
    assert stored.participants[0].score == 2.0
    assert len(await _rows(db_sessionmaker)) == 1
    assert len(await _events(db_sessionmaker)) == 1


@pytest.mark.parametrize("verdict", ["correct", "skipped", "partially_incorrect"])
async def test_only_an_incorrect_verdict_can_be_accepted(
    client, manager, db_sessionmaker, verdict
):
    """A skip or an already correct answer must not be a source of free points."""
    session = await _quiz(manager, verdict=verdict)
    resp = await client.post(_url(session.session_id), headers=_bearer())
    assert resp.status_code == 409
    stored = await manager.get_session(session.session_id)
    assert stored.participants[0].score == 1.0
    assert await _rows(db_sessionmaker) == []


async def test_earlier_question_is_refused(client, manager):
    """Only the last graded question is stored with its verdict; accepting an
    older one would rewrite history the server no longer holds."""
    session = await _quiz(manager)
    resp = await client.post(_url(session.session_id, "q1"), headers=_bearer())
    assert resp.status_code == 409


async def test_daily_challenge_is_refused(client, manager, db_sessionmaker):
    """The daily challenge is a score everybody is compared on."""
    session = await _quiz(manager, daily_challenge_date="2026-12-09")
    resp = await client.post(_url(session.session_id), headers=_bearer())
    assert resp.status_code == 409
    assert await _rows(db_sessionmaker) == []


async def test_someone_elses_session_is_404(client, manager, db_sessionmaker):
    """Same answer as an unknown session: a leaked id must not give points."""
    session = await _quiz(manager, owner=OTHER)
    resp = await client.post(_url(session.session_id), headers=_bearer(PLAYER))
    assert resp.status_code == 404
    assert await _rows(db_sessionmaker) == []


async def test_finished_session_last_question_works(client, manager):
    """The last question's verdict is the last thing the player sees, after the
    quiz is already over."""
    session = await _quiz(manager, phase=SessionPhase.FINISHED)
    resp = await client.post(_url(session.session_id), headers=_bearer())
    assert resp.status_code == 200, resp.text
    assert resp.json()["score"] == 2.0


async def test_quota_is_not_charged(client, manager, usage_tracker):
    """Taking back a point must never cost the player a free question."""
    session = await _quiz(manager)
    await client.post(_url(session.session_id), headers=_bearer())
    assert usage_tracker.mock_calls == []
