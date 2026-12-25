"""The server's memory of asked questions is a soft preference (#256 — server
remembers asked questions).

Why: the released app's "reset question history" only empties the phone's list.
If the server's memory were a hard exclusion, a player who had heard everything
and pressed reset would be locked out for good. So the memory applies while
unseen questions remain and is dropped when it would leave nothing; a player
who really has seen everything behaves exactly as before the server remembered.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from quiz_shared.models.question import Question
from quiz_shared.models.session import QuizSession

from app.retrieval.question_retriever import QuestionRetriever

pytestmark = pytest.mark.asyncio


def _q(qid: str) -> Question:
    return Question(
        id=qid,
        question=f"Question {qid}?",
        type="text",
        correct_answer="a",
        topic="t",
        category="general",
        difficulty="medium",
        review_status="approved",
    )


def _retriever(ids=("q1", "q2", "q3")) -> QuestionRetriever:
    """A library that honours exclusions like the real store does."""
    library = [_q(i) for i in ids]
    store = MagicMock()

    async def search(**kw):
        skip = set(kw.get("excluded_ids") or [])
        return [q for q in library if q.id not in skip]

    async def count(filters=None, excluded_ids=None, **_):
        return len([q for q in library if q.id not in set(excluded_ids or [])])

    store.search = AsyncMock(side_effect=search)
    store.count = AsyncMock(side_effect=count)
    retriever = QuestionRetriever(question_store=store)
    retriever._select_with_semantic_diversity = AsyncMock(
        side_effect=lambda candidates, session: candidates[0]
    )
    return retriever


def _session(server=(), client=()) -> QuizSession:
    s = QuizSession(session_id="s", current_difficulty="medium", language="en")
    s.server_excluded_ids = list(server)
    s.client_excluded_ids = list(client)
    return s


async def test_player_who_heard_everything_and_reset_the_phone_still_gets_a_question():
    # Server remembers all three, phone was reset (empty list): the question
    # still comes, otherwise "reset history" would be broken for good.
    session = _session(server=["q1", "q2", "q3"])
    question = await _retriever().get_next_question(session, client_excluded_ids=[])
    assert question is not None


async def test_player_who_really_saw_everything_gets_nothing_as_before():
    # The phone's own list still excludes everything: fallback must not invent
    # questions, so today's "seen most" handling stays in charge.
    session = _session(server=["q1"], client=["q1", "q2", "q3"])
    assert await _retriever().get_next_question(session) is None


async def test_server_memory_is_respected_while_unseen_questions_remain():
    session = _session(server=["q1", "q2"])
    question = await _retriever().get_next_question(session, client_excluded_ids=[])
    assert question.id == "q3"


async def test_availability_counts_past_the_server_memory_when_it_leaves_too_few():
    probe = _session(server=["q1", "q2", "q3"])
    retriever = _retriever()
    assert await retriever.count_available(probe, requested_count=1) == 3
    # Enough unseen questions left: the memory still narrows the count.
    probe = _session(server=["q1"])
    assert await retriever.count_available(probe, requested_count=2) == 2


async def test_availability_route_does_not_say_nothing_left_because_of_server_history(
    monkeypatch,
):
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient
    from slowapi import _rate_limit_exceeded_handler
    from slowapi.errors import RateLimitExceeded

    from app.api import deps
    from app.api.routes import misc as misc_routes
    from app.rate_limit import limiter

    class Tokens:
        def decode_access_token(self, token):
            return {"sub": token}

    history = MagicMock()
    history.excluded_for = AsyncMock(return_value=["q1", "q2", "q3"])
    app = FastAPI()
    app.state.limiter = limiter
    app.state.usage_tracker = None
    app.state.asked_history = history
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(misc_routes.router, prefix="/api/v1")
    app.dependency_overrides.update(
        {deps.get_question_retriever: _retriever, deps.get_token_service: Tokens}
    )
    monkeypatch.setattr(limiter, "enabled", False)
    if True:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as c:
            r = await c.post(
                "/api/v1/questions/availability",
                json={"requested_count": 2, "difficulty": "medium", "language": "en"},
                headers={"Authorization": "Bearer u1"},
            )
    assert r.status_code == 200, r.text
    assert r.json()["available"] == 3
