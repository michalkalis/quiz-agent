"""``POST /api/v1/public/web-daily`` — anonymous counters of the web daily quiz (#220).

The door needs no login, so it must not become a way to store anything about a
visitor or arbitrary text: only the listed words get through, and the stored
row carries no player.
"""

from __future__ import annotations

import pytest
from app.analytics.taxonomy import SERVER_EVENTS
from app.api.deps import get_analytics
from app.api.routes import public_questions
from app.rate_limit import limiter
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

pytestmark = pytest.mark.asyncio


class Spy:
    def __init__(self):
        self.calls = []

    def emit(self, name, **kw):
        self.calls.append((name, kw))


@pytest.fixture(autouse=True)
def _reset_limiter():
    limiter.reset()


async def _post(query: str):
    spy = Spy()
    app = FastAPI()
    app.state.limiter = limiter
    app.include_router(public_questions.router, prefix="/api/v1")
    app.dependency_overrides[get_analytics] = lambda: spy
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        resp = await c.post(f"/api/v1/public/web-daily?{query}")
    return resp, spy


async def test_finished_is_counted_without_a_player():
    resp, spy = await _post("step=finished&language=sk&platform=ios&score=4")

    assert resp.status_code == 204
    [(name, kw)] = spy.calls
    assert name == "web_daily"
    assert set(kw) == {"properties"}  # no subject_id, no session_id
    assert kw["properties"] == {
        "step": "finished",
        "language": "sk",
        "platform": "ios",
        "score": 4,
        "question_id": None,
        "liked": None,
    }
    # The recorder drops keys outside the allowlist, so all of them must be on it.
    assert set(kw["properties"]) == SERVER_EVENTS["web_daily"]


async def test_a_rating_says_which_question_and_nothing_about_the_player():
    question = "7d0dafea-64f0-4ddf-a3a5-966fe7d54d33"
    resp, spy = await _post(
        f"step=rated&language=sk&platform=other&question_id={question}&liked=false"
    )

    assert resp.status_code == 204
    [(_, kw)] = spy.calls
    assert set(kw) == {"properties"}  # no subject_id, no session_id
    assert kw["properties"]["question_id"] == question
    assert kw["properties"]["liked"] is False  # a dislike must not get lost as "empty"


@pytest.mark.parametrize(
    "query",
    [
        "step=anything&language=sk&platform=ios",
        "step=opened&language=xx&platform=ios",
        "step=opened&language=sk&platform=Mozilla",
        "step=finished&language=sk&platform=ios&score=6",
        "language=sk&platform=ios",
        "step=rated&language=sk&platform=ios&question_id=free-text&liked=true",
    ],
)
async def test_free_text_is_refused_and_never_stored(query):
    resp, spy = await _post(query)

    assert resp.status_code == 422
    assert spy.calls == []
