"""The voice-only limit for new builds (#256 task 256.5b, first slice).

Founder 2026-12-03: playing without voice becomes unlimited, only voice
answers are counted against a monthly limit (free 100, Plus 1,000). Released
builds (App Store 1.3 b95, TestFlight up to b96, 1.2) speak of questions on
their screens, so they must keep today's rules in every case: the new model is
chosen per request by the build in ``X-App-Version`` and only behind two
switches, off by default. These tests pin both halves: the money rules of
today are untouched for old builds and with the switch off, and a new build
past the old question limit is neither refused nor charged a bonus or a pack
credit for a question (only the count grows).
"""

from __future__ import annotations

from datetime import timedelta
from typing import ClassVar
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from app import app_switches
from app.analytics.recorder import AppVersionMiddleware, app_version_var
from app.api import deps
from app.api.deps import StartQuizRequest
from app.api.routes import misc as misc_routes
from app.api.routes.quiz import start_quiz
from app.auth.identity import AuthSubject
from app.db.base import utcnow
from app.db.models import (
    CreditLedger,
    DailyChallengePlay,
    DailyUsage,
    Product,
    Subscription,
)
from app.rate_limit import limiter
from app.retrieval.question_retriever import QuestionRetriever
from app.session.manager import SessionManager
from app.usage import voice_only
from app.usage.tracker import UsageTracker
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from quiz_shared.models.question import Question
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import func, select

from tests import test_answer_retry_contract as contract
from tests.test_answer_retry_contract import _SUBJECT
from tests.test_voice_allowance import NEW_BUILD, _harness, _seed

client_for = contract.client_for

pytestmark = pytest.mark.asyncio

NEW = "1.4 (120)"
OLD_HEADERS = ["1.3 (95)", "1.2 (89)", None, "garbage", "1.4"]
FREE_LIMIT = 150


@pytest.fixture(autouse=True)
def _isolate(monkeypatch):
    monkeypatch.setenv("RC_ALLOWED_ENVIRONMENT", "PRODUCTION")
    monkeypatch.setattr(limiter, "enabled", False)
    app_switches.reset_cache()
    yield
    app_switches.reset_cache()


@pytest.fixture
def header():
    """Set ``X-App-Version`` as the middleware does, for direct calls (the
    test runs in its own context copy; the teardown clears it regardless)."""
    yield app_version_var.set
    app_version_var.set(None)


async def _switch_on(db, min_build="100"):
    await app_switches.write(
        db, {"voice_only_limit": True, "voice_only_min_build": min_build}, []
    )


async def _questions(db) -> int:
    async with db() as s:
        return int(
            (
                await s.execute(
                    select(
                        func.coalesce(func.sum(DailyUsage.questions_count), 0)
                    ).where(DailyUsage.subject_id == _SUBJECT)
                )
            ).scalar_one()
        )


async def _credits(db) -> int:
    async with db() as s:
        return int(
            (
                await s.execute(
                    select(func.coalesce(func.sum(CreditLedger.delta), 0)).where(
                        CreditLedger.account_id == _SUBJECT
                    )
                )
            ).scalar_one()
        )


async def _grant_credits(db, n=5):
    async with db() as s:
        s.add(CreditLedger(account_id=_SUBJECT, delta=n, kind="grant", reason="t"))
        await s.commit()


async def _grant_bonus(db) -> None:
    """A finished daily challenge today: bonus questions usable until midnight."""
    async with db() as s:
        s.add(
            DailyChallengePlay(
                subject_id=_SUBJECT,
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


async def _plus(db):
    async with db() as s:
        s.add(Product(product_id="plus", kind="subscription", tier="unlimited"))
        s.add(
            Subscription(
                account_id=_SUBJECT,
                product_id="plus",
                status="active",
                expires_at=utcnow() + timedelta(days=10),
                rc_original_txn_id="t1",
                last_event_ts_ms=1,
                environment="PRODUCTION",
            )
        )
        await s.commit()


def _question() -> Question:
    return Question(
        id="q-1",
        question="What is it?",
        type="text",
        correct_answer="answer",
        topic="General",
        category="general",
        difficulty="medium",
        review_status="approved",
    )


class _Req:
    class url:
        path = "/api/v1/sessions/x/start"

    headers: ClassVar[dict] = {}


async def _start(tracker):
    manager = SessionManager()
    session = await manager.create_session(user_id=_SUBJECT)
    retriever = MagicMock()
    retriever.get_next_question = AsyncMock(return_value=_question())
    return await start_quiz(
        request=_Req(),
        session_id=session.session_id,
        body=StartQuizRequest(),
        session_manager=manager,
        question_retriever=retriever,
        usage_tracker=tracker,
        translation_service=None,
        tts_service=MagicMock(),
        audio=False,
        subject=AuthSubject(subject_id=_SUBJECT, is_legacy=False, authenticated=True),
    )


async def _over_the_limit_with_bonus_and_credits(db):
    await _seed(db, questions=FREE_LIMIT)
    await _grant_credits(db, 5)
    await _grant_bonus(db)


# ── The build number ────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "value, build",
    [
        ("1.3 (95)", 95),
        ("1.4 (120)", 120),
        ("1.4", None),
        (None, None),
        ("x (y)", None),
    ],
)
async def test_build_number_is_read_from_the_app_version_header(value, build):
    """The app sends "<version> (<build>)"; anything else must mean old rules."""
    assert voice_only.build_number(value) == build


# ── (a) switch off / (b) old builds: exactly today ──────────────────────────


@pytest.mark.parametrize("value", OLD_HEADERS)
async def test_old_builds_keep_the_question_limit_and_spend_as_today(
    db_sessionmaker, header, value
):
    """Store 1.3 b95 and 1.2 show question counts and the paywall at the
    quota: with the switch on they must still be refused at the limit, and a
    served question past the monthly count still spends the bonus first."""
    await _switch_on(db_sessionmaker)
    await _over_the_limit_with_bonus_and_credits(db_sessionmaker)
    header(value)
    tracker = UsageTracker(db_sessionmaker)

    assert await voice_only.applies(tracker) is False
    await _start(tracker)
    assert await _bonus_used(db_sessionmaker) == 1  # bonus spent, as today
    assert await _credits(db_sessionmaker) == 5


async def test_switch_off_a_new_build_is_refused_at_the_limit_as_today(
    db_sessionmaker, header
):
    """Off by default: even a new build meets the 429 quota wall, and past the
    monthly count a question still debits a pack credit."""
    await _seed(db_sessionmaker, questions=FREE_LIMIT)
    header(NEW)
    tracker = UsageTracker(db_sessionmaker)

    with pytest.raises(Exception) as refused:
        await _start(tracker)
    assert refused.value.status_code == 429
    assert refused.value.detail["error"] == "quota_limit_reached"

    await _grant_credits(db_sessionmaker, 5)
    await _start(tracker)
    assert await _credits(db_sessionmaker) == 4  # debited, as today


async def test_min_build_alone_or_switch_alone_does_nothing(db_sessionmaker, header):
    """Both switches must be set: a half-configured rollout stays on today."""
    header(NEW)
    tracker = UsageTracker(db_sessionmaker)
    await app_switches.write(db_sessionmaker, {"voice_only_limit": True}, [])
    assert await voice_only.applies(tracker) is False
    await app_switches.write(
        db_sessionmaker,
        {"voice_only_limit": False, "voice_only_min_build": "100"},
        [],
    )
    assert await voice_only.applies(tracker) is False


# ── (c) new build: no question limit, counted, nothing spent ────────────────


async def test_new_build_plays_past_the_limit_and_spends_no_bonus_or_credit(
    db_sessionmaker, header
):
    """Without voice the game is unlimited, but a question must never cost a
    pack credit (bought for voice) or the daily bonus — only the count grows."""
    await _switch_on(db_sessionmaker)
    await _over_the_limit_with_bonus_and_credits(db_sessionmaker)
    header(NEW)
    tracker = UsageTracker(db_sessionmaker)

    await _start(tracker)
    await _start(tracker)

    assert await _questions(db_sessionmaker) == FREE_LIMIT + 2
    assert await _credits(db_sessionmaker) == 5
    assert await _bonus_used(db_sessionmaker) == 0


async def test_new_build_mid_quiz_is_not_cut_off_and_is_counted(
    client_for, db_sessionmaker
):
    """The next question after an answer is served past the old limit."""
    await _switch_on(db_sessionmaker)
    await _seed(db_sessionmaker, questions=FREE_LIMIT)
    await _grant_credits(db_sessionmaker, 5)
    h = _harness(db_sessionmaker, NEW_BUILD)
    h.app.add_middleware(AppVersionMiddleware)
    c = await client_for(h)
    c.headers["X-App-Version"] = NEW

    resp = await h.text(c, "curling")

    assert resp.status_code == 200
    assert h.manager.stored.current_question_id == "q_next"
    assert await _questions(db_sessionmaker) == FREE_LIMIT + 1
    assert await _credits(db_sessionmaker) == 5


async def test_old_build_mid_quiz_still_meets_the_quota_wall(
    client_for, db_sessionmaker
):
    """The contrast: the same answer from store 1.3 b95 ends the round."""
    await _switch_on(db_sessionmaker)
    await _seed(db_sessionmaker, questions=FREE_LIMIT)
    h = _harness(db_sessionmaker, NEW_BUILD)
    h.app.add_middleware(AppVersionMiddleware)
    c = await client_for(h)
    c.headers["X-App-Version"] = "1.3 (95)"

    resp = await h.text(c, "curling")

    assert resp.status_code == 429
    assert resp.json()["detail"]["error"] == "quota_limit_reached"


async def test_family_round_and_packs_stay_off_the_new_model(db_sessionmaker, header):
    """Exempt sessions and family rounds keep today's rules (the room is the
    next task): the helper says no for them even on a new build."""
    await _switch_on(db_sessionmaker)
    header(NEW)
    tracker = UsageTracker(db_sessionmaker)
    session = await SessionManager().create_session(user_id=_SUBJECT)
    assert await voice_only.applies(tracker, session) is True
    for field, value in (
        ("age_band", "kids_7_9"),
        ("pack_id", "e5b8c1a2-0000-4000-8000-000000000abc"),
        ("daily_challenge_date", utcnow().date()),
    ):
        probe = session.model_copy(update={field: value})
        assert await voice_only.applies(tracker, probe) is False, field


# ── (d) Plus and (e) free: the voice limit ──────────────────────────────────


async def test_plus_on_a_new_build_is_refused_voice_at_its_limit_and_can_type(
    client_for, db_sessionmaker
):
    """Plus pays for 1,000 voice answers a month on the new model, not for
    unlimited voice; past them typing still answers the question."""
    await _switch_on(db_sessionmaker)
    await _plus(db_sessionmaker)
    await _seed(db_sessionmaker, voice=1000)
    h = _harness(db_sessionmaker, NEW_BUILD)
    h.app.add_middleware(AppVersionMiddleware)
    c = await client_for(h)
    c.headers["X-App-Version"] = NEW

    resp = await h.voice(c, "curling")
    assert resp.status_code == 429
    detail = resp.json()["detail"]
    assert detail["code"] == "voice_limit_reached"
    assert detail["voice_answers_limit"] == 1000

    typed = await h.text(c, "curling")
    assert typed.status_code == 200


async def test_plus_on_an_old_build_keeps_unlimited_voice(client_for, db_sessionmaker):
    """Released builds tell Plus players voice is unlimited."""
    await _switch_on(db_sessionmaker)
    await _plus(db_sessionmaker)
    await _seed(db_sessionmaker, voice=1000)
    h = _harness(db_sessionmaker, NEW_BUILD)
    h.app.add_middleware(AppVersionMiddleware)
    c = await client_for(h)
    c.headers["X-App-Version"] = "1.3 (95)"

    assert (await h.voice(c, "curling")).status_code == 200


async def test_free_player_on_a_new_build_is_refused_at_the_free_voice_limit(
    client_for, db_sessionmaker
):
    """The free voice allowance binds on the new model, past any question count."""
    await _switch_on(db_sessionmaker)
    await _seed(db_sessionmaker, questions=FREE_LIMIT + 50, voice=30)
    h = _harness(db_sessionmaker, NEW_BUILD, voice_limit=30)
    h.app.add_middleware(AppVersionMiddleware)
    c = await client_for(h)
    c.headers["X-App-Version"] = NEW

    resp = await h.voice(c, "curling")
    assert resp.status_code == 429
    assert resp.json()["detail"]["voice_answers_limit"] == 30


# ── (f) /usage/me and the availability probe ────────────────────────────────


class _Tokens:
    def decode_access_token(self, token: str) -> dict:
        return {"sub": token}


@pytest_asyncio.fixture
async def misc_client(db_sessionmaker):
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.add_middleware(AppVersionMiddleware)
    app.include_router(misc_routes.router, prefix="/api/v1")
    store = MagicMock()
    store.count = AsyncMock(return_value=50)
    tracker = UsageTracker(db_sessionmaker)
    app.dependency_overrides.update(
        {
            deps.get_question_retriever: lambda: QuestionRetriever(
                question_store=store
            ),
            deps.get_token_service: _Tokens,
            deps.get_usage_tracker: lambda: tracker,
        }
    )
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        c.headers["Authorization"] = f"Bearer {_SUBJECT}"
        yield c


NEW_FIELDS = {
    "voice_only",
    "monthly_voice_limit",
    "monthly_voice_used",
    "monthly_voice_remaining",
}


async def test_usage_me_old_fields_unchanged_new_fields_only_on_new_builds(
    misc_client, db_sessionmaker
):
    """Released builds decode the old fields with today's meaning; the next
    app version reads its voice units from the new ones, absent elsewhere."""
    await _switch_on(db_sessionmaker)
    await _plus(db_sessionmaker)
    await _seed(db_sessionmaker, questions=40, voice=12)

    old = (
        await misc_client.get("/api/v1/usage/me", headers={"X-App-Version": "1.3 (95)"})
    ).json()
    new = (
        await misc_client.get("/api/v1/usage/me", headers={"X-App-Version": NEW})
    ).json()

    assert not NEW_FIELDS & set(old)
    assert {k: new[k] for k in old} == old  # every old field, today's value
    assert (old["questions_limit"], old["voice_answers_limit"]) == (1000, None)
    assert {k: new[k] for k in NEW_FIELDS} == {
        "voice_only": True,
        "monthly_voice_limit": 1000,
        "monthly_voice_used": 12,
        "monthly_voice_remaining": 988,
    }


async def test_availability_probe_is_not_quota_bounded_on_a_new_build(
    misc_client, db_sessionmaker
):
    """A new build at the old limit must not be offered "0 questions left"."""
    await _switch_on(db_sessionmaker)
    await _seed(db_sessionmaker, questions=FREE_LIMIT)
    body = {"requested_count": 10, "difficulty": "medium", "language": "en"}

    old = await misc_client.post(
        "/api/v1/questions/availability",
        json=body,
        headers={"X-App-Version": "1.3 (95)"},
    )
    new = await misc_client.post(
        "/api/v1/questions/availability", json=body, headers={"X-App-Version": NEW}
    )

    assert old.json()["limited_by"] == "quota"
    assert (new.json()["available"], new.json()["limited_by"]) == (50, None)


# ── (g) beta window: max build and own free voice allowance ─────────────────


async def test_max_build_holds_the_model_to_the_beta_builds(db_sessionmaker, header):
    """App Store builds (100, 101) are numbered above the beta (97-99): with
    ``voice_only_max_build`` 99 they must stay on today's rules."""
    await _switch_on(db_sessionmaker, min_build="97")
    await app_switches.write(db_sessionmaker, {"voice_only_max_build": "99"}, [])
    tracker = UsageTracker(db_sessionmaker)
    for build, expected in [(97, True), (99, True), (100, False), (101, False)]:
        header(f"1.5 ({build})")
        assert await voice_only.applies(tracker) is expected, build


async def test_no_max_build_keeps_every_build_from_the_minimum_on(
    db_sessionmaker, header
):
    await _switch_on(db_sessionmaker, min_build="97")
    tracker = UsageTracker(db_sessionmaker)
    header("1.5 (500)")
    assert await voice_only.applies(tracker) is True


async def test_own_free_voice_allowance_only_on_the_model(
    misc_client, db_sessionmaker
):
    """Beta players get 100 free voice answers; a build-100 request on the same
    account is not on the model and keeps the general 30. The number reported
    equals the number the gate enforces."""
    await _switch_on(db_sessionmaker, min_build="97")
    await app_switches.write(
        db_sessionmaker,
        {"voice_only_max_build": "99", "voice_only_free_voice_answers": 100},
        [],
    )
    await _seed(db_sessionmaker, questions=10, voice=40)

    beta = (
        await misc_client.get(
            "/api/v1/usage/me", headers={"X-App-Version": "1.5 (99)"}
        )
    ).json()
    store = (
        await misc_client.get(
            "/api/v1/usage/me", headers={"X-App-Version": "1.5 (100)"}
        )
    ).json()
    assert beta["monthly_voice_limit"] == 100
    assert "monthly_voice_limit" not in store
    assert store["voice_answers_limit"] == 30

    tracker = UsageTracker(db_sessionmaker)
    on_model = await tracker.check_voice_answer(_SUBJECT, "k1", voice_only=True)
    off_model = await tracker.check_voice_answer(_SUBJECT, "k2", voice_only=False)
    assert (on_model.allowed, on_model.limit) == (True, 100)
    assert (off_model.allowed, off_model.limit) == (False, 30)


def test_new_switches_are_accepted_and_validated():
    assert app_switches.encode("voice_only_max_build", "99") == "99"
    assert app_switches.encode("voice_only_free_voice_answers", 100) == "100"
    with pytest.raises(ValueError):
        app_switches.encode("voice_only_max_build", "beta")
    with pytest.raises(ValueError):
        app_switches.encode("voice_only_free_voice_answers", "100")
