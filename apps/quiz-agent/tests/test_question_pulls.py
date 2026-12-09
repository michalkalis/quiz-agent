"""#255 255.4 — three different players pull a question from new draws.

What these tests guard, and why:

* The founder's rule counts PEOPLE (plan, 2026-12-02): the third different
  account pulls the question. One account reporting twice is one person, and
  a fourth report must not write a second record or a second founder issue.
* A question the founder returned was judged fine with the reports it had;
  those same reports (even re-sent) must not pull it again, and one new
  complaint is not enough either: only three accounts that had not reported
  it before the return pull it again (founder, 2026-12-09).
* GitHub or the mail server failing must never fail the player's report: the
  pull is already stored, the issue and the mail are extra signals.
* The triage repo is outside production: the payload carries the question and
  the counts, never a player's text, answer or account id.
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from app import question_pulls
from app.analytics.recorder import AnalyticsRecorder
from app.api import deps
from app.api.routes import question_reports as routes
from app.db.models import QuestionPull
from app.question_pulls import set_pull_status
from app.rate_limit import limiter
from app.session.manager import SessionManager
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from quiz_shared.models.question import Question
from sqlalchemy import select

from tests.test_question_reports import _bearer, _quiz, _tokens, _url

pytestmark = pytest.mark.asyncio

QUESTION = Question(
    id="q2",
    question="Z ktorého prvku je diamant?",
    type="text",
    correct_answer="Uhlík",
    topic="chémia",
    category="science",
    difficulty="easy",
    language="sk",
    source="generated",
)


class _Store:
    async def get(self, question_id):
        return QUESTION if question_id == QUESTION.id else None


@pytest.fixture
def manager() -> SessionManager:
    return SessionManager()


@pytest.fixture
def sent(monkeypatch):
    """Stands in for GitHub and the mail server: nothing leaves the machine."""
    calls = {"dispatch": AsyncMock(return_value=True), "mail": AsyncMock()}
    monkeypatch.setattr(question_pulls.triage, "dispatch", calls["dispatch"])
    monkeypatch.setattr(question_pulls.ops_alerts, "send_email_async", calls["mail"])
    return calls


@pytest_asyncio.fixture
async def client(db_sessionmaker, manager, monkeypatch, sent):
    monkeypatch.setenv("LEGACY_USER_ID_GRACE", "off")
    monkeypatch.setattr(limiter, "enabled", False)
    app = FastAPI()
    app.state.limiter = limiter
    app.include_router(routes.router, prefix="/api/v1")
    app.state.token_service = _tokens()
    app.state.auth_sessionmaker = db_sessionmaker
    app.state.analytics = AnalyticsRecorder(db_sessionmaker)
    app.state.question_store = _Store()
    app.dependency_overrides[deps.get_session_manager] = lambda: manager
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


async def _report(client, manager, account, reasons=("wrong_fact",), text=None):
    session = await _quiz(manager, owner=account)
    resp = await client.post(
        _url(session.session_id),
        json={"reasons": list(reasons), "text": text, "screen": "question"},
        headers=_bearer(account),
    )
    assert resp.status_code == 200, resp.text


async def _pulls(db_sessionmaker) -> list[QuestionPull]:
    async with db_sessionmaker() as db:
        rows = await db.execute(select(QuestionPull).order_by(QuestionPull.pulled_at))
        return list(rows.scalars())


async def test_third_different_account_pulls_once(
    client, manager, db_sessionmaker, sent
):
    await _report(client, manager, "acc-a")
    await _report(client, manager, "acc-a", reasons=["unclear"])  # same person
    await _report(client, manager, "acc-b", reasons=[])
    assert await _pulls(db_sessionmaker) == []
    sent["dispatch"].assert_not_called()

    await _report(client, manager, "acc-c", reasons=["wrong_fact", "source"])
    [pull] = await _pulls(db_sessionmaker)
    assert (pull.question_id, pull.status, pull.reporter_count) == ("q2", "pulled", 3)
    # acc-a's second report replaced its first: "unclear", not "wrong_fact".
    assert pull.reason_counts == {
        "none": 1,
        "source": 1,
        "unclear": 1,
        "wrong_fact": 1,
    }
    assert sent["dispatch"].await_count == 1
    assert sent["mail"].await_count == 1

    await _report(client, manager, "acc-d")
    assert len(await _pulls(db_sessionmaker)) == 1
    assert sent["dispatch"].await_count == 1


async def test_returned_question_needs_three_new_reporters_to_be_pulled_again(
    client, manager, db_sessionmaker
):
    for account in ("acc-a", "acc-b", "acc-c"):
        await _report(client, manager, account)
    assert await set_pull_status(db_sessionmaker, "q2", "returned")

    # The same people again (a changed report from an earlier reporter).
    await _report(client, manager, "acc-a", reasons=["language"])
    assert [p.status for p in await _pulls(db_sessionmaker)] == ["returned"]

    # Two new players are still below the founder's three.
    await _report(client, manager, "acc-new-1")
    await _report(client, manager, "acc-new-2")
    assert [p.status for p in await _pulls(db_sessionmaker)] == ["returned"]

    await _report(client, manager, "acc-new-3")
    pulls = await _pulls(db_sessionmaker)
    assert [p.status for p in pulls] == ["returned", "pulled"]
    assert pulls[1].reporter_count == 6


async def test_set_pull_status_decides_only_a_pulled_question(db_sessionmaker):
    assert not await set_pull_status(db_sessionmaker, "nothing", "retired")
    with pytest.raises(ValueError):
        await set_pull_status(db_sessionmaker, "q2", "pulled")


async def test_failed_issue_and_mail_do_not_fail_the_report(
    client, manager, db_sessionmaker, sent
):
    """The background step runs inside the request under test; an exception
    escaping it would reach this client as an error."""
    sent["dispatch"].side_effect = RuntimeError("GitHub down")
    sent["mail"].side_effect = OSError("SMTP down")
    for account in ("acc-a", "acc-b", "acc-c"):
        await _report(client, manager, account)
    assert [p.status for p in await _pulls(db_sessionmaker)] == ["pulled"]


async def test_payload_carries_the_question_not_the_players(
    client, manager, db_sessionmaker, sent
):
    for account in ("acc-a", "acc-b", "acc-c"):
        await _report(client, manager, account, text="Diamant je uhlík, nie?")

    (event_type, payload, _), _ = sent["dispatch"].await_args
    assert event_type == "question_pulled"
    dumped = json.dumps(payload, ensure_ascii=False)
    for private in ("acc-a", "acc-b", "acc-c", "Diamant je uhlík, nie?"):
        assert private not in dumped
    # Nothing per player at all (answer, verdict, account): only these keys.
    assert set(payload) == {
        "id",
        "question_id",
        "question_text",
        "language",
        "reason_counts",
        "reporter_count",
        "pulled_at",
        "label",
        "title",
        "body",
    }
    assert payload["question_id"] == "q2"
    assert payload["question_text"] == QUESTION.question
    assert payload["language"] == "sk"
    assert payload["reason_counts"] == {"wrong_fact": 3}
    assert payload["label"] == "question-pulled"
    assert QUESTION.question in payload["body"]

    subject, body = sent["mail"].await_args.args
    assert QUESTION.question in subject + body
    assert "acc-a" not in subject + body
