"""Game kind and build channel on the quiz funnel events (2026-12-02).

Why these tests exist:
- Before this, a daily challenge or a friend's shared quiz started and
  finished exactly like a plain solo round (``quiz_started`` said nothing
  else), so "which modes do people play and finish" had no answer. Each kind
  must reach the table under its own name, and a plain round must stay solo
  or every old query that reads solo rounds would shift.
- Store players must be read apart from testers. The server knows the channel
  only from the session (the app's exact ``X-Build-Channel: testflight``), so
  it records testflight | app_store and nothing it would have to guess.
- The allowlist is the privacy guarantee: the new keys must not open the door
  to any other key.
"""

from __future__ import annotations

import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

os.environ.setdefault("OPENAI_API_KEY", "sk-test")

import pytest  # noqa: E402

from app.analytics.taxonomy import (  # noqa: E402
    CLIENT_EVENTS,
    SERVER_EVENTS,
    clean_properties,
)
from app.api.deps import StartQuizRequest  # noqa: E402
from app.api.routes.quiz import start_quiz  # noqa: E402
from app.auth.identity import AuthSubject  # noqa: E402
from app.evaluation.evaluator import AnswerEvaluator  # noqa: E402
from app.quiz.flow import QuizFlowService  # noqa: E402
from app.session.manager import SessionManager  # noqa: E402
from quiz_shared.models.participant import Participant  # noqa: E402
from quiz_shared.models.phase import SessionPhase  # noqa: E402
from quiz_shared.models.question import Question  # noqa: E402

pytestmark = pytest.mark.asyncio


class _Spy:
    """Records server emits after the real allowlist cleaning, so a key the
    taxonomy does not list fails the test exactly as it would vanish in prod."""

    def __init__(self):
        self.events: list[tuple[str, dict]] = []

    def emit(self, name, *, subject_id=None, session_id=None, properties=None):
        self.events.append((name, clean_properties(SERVER_EVENTS[name], properties)))

    def named(self, name):
        return [props for n, props in self.events if n == name]


@pytest.fixture(autouse=True)
def _no_rate_limit(monkeypatch):
    from app import rate_limit

    monkeypatch.setattr(rate_limit.limiter, "enabled", False)


def _mcq(qid: str = "q1") -> Question:
    return Question(
        id=qid,
        question="Which planet is the farthest from the Sun?",
        type="text_multichoice",
        possible_answers={"a": "Mars", "b": "Venus", "c": "Neptune", "d": "Saturn"},
        correct_answer="c",
        topic="Space",
        category="science",
        difficulty="easy",
    )


async def _start(**session_fields) -> dict:
    """Start a real session through the /start route; return quiz_started."""
    spy = _Spy()
    manager = SessionManager()
    session = await manager.create_session(max_questions=5, user_id="u1")
    for key, value in session_fields.items():
        setattr(session, key, value)
    await manager.update_session(session)
    retriever = MagicMock()
    retriever.get_next_question = AsyncMock(return_value=_mcq())
    retriever.pack_is_generating = AsyncMock(return_value=False)
    request = SimpleNamespace(
        headers={},
        url=SimpleNamespace(path="/api/v1/sessions/x/start"),
        app=SimpleNamespace(state=SimpleNamespace(analytics=spy)),
    )
    await start_quiz(
        request=request,
        session_id=session.session_id,
        body=StartQuizRequest(),
        session_manager=manager,
        question_retriever=retriever,
        usage_tracker=None,
        translation_service=None,
        tts_service=MagicMock(),
        audio=False,
        subject=AuthSubject(subject_id="u1", is_legacy=False, authenticated=True),
    )
    (started,) = spy.named("quiz_started")
    return started


async def _finish(**session_fields) -> dict:
    """Answer the last question of a session; return quiz_completed."""
    spy = _Spy()

    async def _parse(user_input, current_question, phase):
        return [{"intent_type": "answer", "extracted_data": {"answer": user_input}}]

    parser = MagicMock()
    parser.parse = AsyncMock(side_effect=_parse)
    retriever = MagicMock()
    retriever.get = AsyncMock(side_effect=_mcq)
    usage = MagicMock()
    usage.check_limit = AsyncMock(return_value=(True, 10, None))
    usage.record_question = AsyncMock()
    manager = MagicMock()
    manager.update_session = AsyncMock(return_value=True)
    flow = QuizFlowService(
        session_manager=manager,
        input_parser=parser,
        question_retriever=retriever,
        answer_evaluator=AnswerEvaluator(),
        tts_service=None,
        usage_tracker=usage,
        translation_service=None,
        analytics=spy,
    )
    session = (await SessionManager().create_session(max_questions=1, user_id="u1"))
    session.phase = SessionPhase.ASKING
    session.current_question_id = "q1"
    session.asked_question_ids = ["q1"]
    session.participants = [Participant(participant_id="p1", display_name="Ana")]
    for key, value in session_fields.items():
        setattr(session, key, value)
    await flow.process_answer(session, "Neptune", route="text")
    (done,) = spy.named("quiz_completed")
    return done


# ── quiz_started (the /start route) ──────────────────────────────────────────


async def test_a_plain_round_starts_as_solo_from_the_store():
    started = await _start()
    assert started["game_kind"] == "solo"
    assert started["build_channel"] == "app_store"


async def test_a_daily_challenge_starts_as_daily_not_solo():
    started = await _start(daily_challenge_date="2026-12-02")
    assert started["game_kind"] == "daily"


async def test_a_shared_quiz_starts_as_shared_not_solo():
    started = await _start(shared_quiz_id="share-1")
    assert started["game_kind"] == "shared"


async def test_a_tester_session_starts_as_testflight():
    # Set only when the app sent the exact X-Build-Channel: testflight header.
    started = await _start(build_channel="testflight")
    assert started["build_channel"] == "testflight"


# ── quiz_completed (the flow) ────────────────────────────────────────────────


async def test_a_finished_daily_challenge_is_recorded_as_daily():
    done = await _finish(daily_challenge_date="2026-12-02")
    assert (done["game_kind"], done["build_channel"]) == ("daily", "app_store")


async def test_a_finished_shared_quiz_is_recorded_as_shared():
    done = await _finish(shared_quiz_id="share-1", build_channel="testflight")
    assert (done["game_kind"], done["build_channel"]) == ("shared", "testflight")


async def test_a_finished_plain_round_is_still_solo():
    done = await _finish()
    assert done["game_kind"] == "solo"


# ── Allowlist ────────────────────────────────────────────────────────────────


async def test_unknown_keys_are_still_dropped_next_to_the_new_ones():
    for name in ("quiz_started", "quiz_completed"):
        cleaned = clean_properties(
            SERVER_EVENTS[name],
            {"game_kind": "daily", "build_channel": "app_store", "player": "Ana"},
        )
        assert cleaned == {"game_kind": "daily", "build_channel": "app_store"}, name


async def test_app_opened_keeps_the_language_and_nothing_else_new():
    # The app sends the quiz language from a later build; the allowlist must be
    # ready first or the first rows are dropped silently.
    cleaned = clean_properties(
        CLIENT_EVENTS["app_opened"],
        {"launch": "cold", "language": "sk", "locale": "sk_SK", "region": "SK"},
    )
    assert cleaned == {"launch": "cold", "language": "sk"}
