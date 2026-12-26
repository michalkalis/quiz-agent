"""#51: first-party product analytics — what may be stored, and that it is.

Why these tests exist:
- The allowlist IS the privacy guarantee: an event or property key not in
  ``app.analytics.taxonomy`` must never reach the table (no transcript, no
  free text can ride in on an ad-hoc key), and long strings are cut.
- Analytics must never cost the player anything: a server emit with no DB, an
  unknown name or a failing write is silent, never an exception.
- The founder's metrics come from these rows (completion rate, wrong-answer
  rate, quota pressure), so the flow must emit them at the real transitions.
- GDPR erase must take the subject's events with it.
"""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, timedelta, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock

os.environ.setdefault("OPENAI_API_KEY", "sk-test")

import pytest  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from slowapi import _rate_limit_exceeded_handler  # noqa: E402
from slowapi.errors import RateLimitExceeded  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.analytics.recorder import (  # noqa: E402
    AnalyticsRecorder,
    ClientEvent,
    app_version_var,
    drain_pending,
)
from app.analytics.taxonomy import (  # noqa: E402
    CLIENT_EVENTS,
    MAX_STRING_LEN,
    clean_properties,
)
from app.api import deps  # noqa: E402
from app.api.routes import analytics as analytics_routes  # noqa: E402
from app.auth.identity import AuthSubject  # noqa: E402
from app.db.models import AnalyticsEvent  # noqa: E402
from app.evaluation.evaluator import AnswerEvaluator  # noqa: E402
from app.quiz.flow import QuizFlowService  # noqa: E402
from app.rate_limit import limiter  # noqa: E402
from quiz_shared.models.participant import Participant  # noqa: E402
from quiz_shared.models.phase import SessionPhase  # noqa: E402
from quiz_shared.models.question import Question  # noqa: E402
from quiz_shared.models.session import QuizSession  # noqa: E402

pytestmark = pytest.mark.asyncio


class _SpyRecorder(AnalyticsRecorder):
    """Captures server emits (after the same allowlist cleaning) in memory."""

    def __init__(self):
        super().__init__(None)
        self.events: list[tuple[str, dict[str, Any]]] = []

    def emit(self, name, *, subject_id=None, session_id=None, properties=None):
        from app.analytics.taxonomy import SERVER_EVENTS

        assert name in SERVER_EVENTS, f"{name} is not in the taxonomy"
        self.events.append(
            (name, clean_properties(SERVER_EVENTS[name], properties or {}))
        )

    def named(self, name):
        return [props for n, props in self.events if n == name]


async def _rows(sessionmaker) -> list[AnalyticsEvent]:
    async with sessionmaker() as s:
        return list((await s.execute(select(AnalyticsEvent))).scalars())


# ── Allowlist (no DB) ────────────────────────────────────────────────────────


async def test_only_allowlisted_scalar_properties_survive():
    cleaned = clean_properties(
        frozenset({"source", "count", "flag"}),
        {
            "source": "x" * 500,
            "count": 3,
            "flag": True,
            "transcript": "my home address is…",  # not allowlisted
            "source_list": ["a"],
        },
    )
    assert cleaned == {"source": "x" * MAX_STRING_LEN, "count": 3, "flag": True}


async def test_recap_telemetry_keys_are_kept_and_unlisted_ones_still_dropped():
    # #213.1: the recap needs the player's local time of day and answer speed;
    # without these keys the server would silently drop them.
    ctx = clean_properties(
        CLIENT_EVENTS["quiz_context"],
        {"timezone": "Europe/Bratislava", "city": "Bratislava"},
    )
    assert ctx == {"timezone": "Europe/Bratislava"}
    sub = clean_properties(
        CLIENT_EVENTS["answer_submitted"], {"latency_ms": 4200, "transcript": "x"}
    )
    assert sub == {"latency_ms": 4200}


async def test_profile_opened_keeps_only_the_account_flag():
    # #213.4: measures whether players open the new Profile tab, split by
    # signed in or not; nothing else about the player may ride along.
    cleaned = clean_properties(
        CLIENT_EVENTS["profile_opened"], {"has_account": True, "name": "Michal"}
    )
    assert cleaned == {"has_account": True}


async def test_together_opened_is_accepted_and_carries_nothing():
    # #216.2: counts how many open the Together tab, to compare with the
    # games created and joined; an unknown name would be dropped silently.
    assert "together_opened" in CLIENT_EVENTS
    cleaned = clean_properties(
        CLIENT_EVENTS["together_opened"], {"name": "Michal", "wifi": "home"}
    )
    assert cleaned == {}


async def test_app_and_server_agree_on_the_client_event_list():
    # The app keeps its own copy of this allowlist and tests against it. When
    # the two drift, the server silently drops what the app sends and the
    # numbers just never show up (#233: every topic-check event was lost).
    import re
    from pathlib import Path

    swift = (
        Path(__file__).resolve().parents[3]
        / "apps/ios-app/Hangs/HangsTests/AnalyticsEventsTests.swift"
    )
    if not swift.exists():
        pytest.skip("iOS sources not in this checkout")
    table = swift.read_text().split("backendClientEvents", 1)[1].split("\n]\n", 1)[0]
    app_copy = {
        name: frozenset(re.findall(r'"([a-z_]+)"', keys))
        for name, keys in re.findall(
            r'^    "([a-z_]+)": \[(.*?)\],?$', table, re.M | re.S
        )
    }
    assert app_copy, "could not read the app's copy of the list"
    for name, keys in app_copy.items():
        assert name in CLIENT_EVENTS, f"the app sends {name}, the server drops it"
        assert keys <= CLIENT_EVENTS[name], (
            f"{name}: the server drops {keys - CLIENT_EVENTS[name]}"
        )


async def test_family_mode_events_carry_the_content_setting_and_nothing_personal():
    # #236: the mode's events tell how families use it (which band, which
    # topic). The band is a content setting; nothing about the child or the
    # player may ride along, and an unlisted event would be dropped silently.
    for name in (
        "family_mode_changed",
        "family_band_selected",
        "family_topic_selected",
        "family_topic_empty",
        "extra_category_quiz_started",
        "family_round_end_action",
    ):
        assert name in CLIENT_EVENTS
    cleaned = clean_properties(
        CLIENT_EVENTS["family_band_selected"],
        {"band": "kids_7_9", "first_time": True, "child_name": "Ema", "age": 8},
    )
    assert cleaned == {"band": "kids_7_9", "first_time": True}


async def test_recap_events_keep_only_progress_and_kind():
    # #213.5: tells whether players watch their recap to the end and share
    # it; the recap's contents (cards, player type) must not leak into events.
    viewed = clean_properties(
        CLIENT_EVENTS["recap_viewed"],
        {"kind": "month", "slides_seen": 4, "slides_total": 7, "player_type": "x"},
    )
    assert viewed == {"kind": "month", "slides_seen": 4, "slides_total": 7}
    shared = clean_properties(
        CLIENT_EVENTS["recap_shared"], {"kind": "first", "cards": "x"}
    )
    assert shared == {"kind": "first"}


async def test_room_settings_changed_keeps_only_which_rule_and_where():
    # #213.8: shows which game-together rules hosts change and whether from the
    # lobby or mid-game; the room and its players must not ride along.
    cleaned = clean_properties(
        CLIENT_EVENTS["room_settings_changed"],
        {
            "setting": "thinking_seconds",
            "value": "45",
            "surface": "in_game",
            "room_id": "r_1",
        },
    )
    assert cleaned == {
        "setting": "thinking_seconds",
        "value": "45",
        "surface": "in_game",
    }


async def test_home_category_events_keep_only_the_step_and_the_entry_point():
    # #224.6: shows whether players flip through categories on the deck or open
    # the picker instead, and from where; nothing about the player rides along.
    stepped = clean_properties(
        CLIENT_EVENTS["home_category_stepped"],
        {"direction": "next", "input": "tap", "to": "history", "name": "Michal"},
    )
    assert stepped == {"direction": "next", "input": "tap", "to": "history"}
    opened = clean_properties(
        CLIENT_EVENTS["home_category_picker_opened"],
        {"source": "deck_button", "selection": ["a", "b"]},
    )
    assert opened == {"source": "deck_button"}


async def test_result_question_opened_keeps_only_kind_and_verdict():
    # TF build 90 (C1): the result no longer prints the question; this counts
    # how often players still open it, per question type and verdict, and
    # nothing about the question or the player rides along.
    opened = clean_properties(
        CLIENT_EVENTS["result_question_opened"],
        {"kind": "mcq", "verdict": "incorrect", "question_id": "q1", "answer": "x"},
    )
    assert opened == {"kind": "mcq", "verdict": "incorrect"}


async def test_home_settings_events_keep_only_the_round_length():
    # TestFlight build 90 feedback (Home A1): how often Home's own gear and
    # round-length row get used; the count is the only property that rides.
    opened = clean_properties(CLIENT_EVENTS["home_settings_opened"], {"name": "x"})
    assert opened == {}
    changed = clean_properties(
        CLIENT_EVENTS["home_round_length_changed"], {"questions": 8, "name": "x"}
    )
    assert changed == {"questions": 8}


async def test_start_setup_events_keep_only_the_picks():
    # #253: how often the start setup comes up and why, and what players pick
    # in it (the founder's question: which ways of playing people choose);
    # nothing about the player rides along.
    shown = clean_properties(
        CLIENT_EVENTS["start_setup_shown"], {"trigger": "away", "name": "x"}
    )
    assert shown == {"trigger": "away"}
    completed = clean_properties(
        CLIENT_EVENTS["start_setup_completed"],
        {"who": "this_phone", "pace": "fast", "sound": "quiet", "name": "x"},
    )
    assert completed == {"who": "this_phone", "pace": "fast", "sound": "quiet"}
    opened = clean_properties(CLIENT_EVENTS["home_play_settings_opened"], {"name": "x"})
    assert opened == {}
    # 2026-12-02: skips, back-off and the lazy microphone ask.
    assert clean_properties(
        CLIENT_EVENTS["start_setup_skipped"], {"step": "pace", "name": "x"}
    ) == {"step": "pace"}
    assert clean_properties(
        CLIENT_EVENTS["start_setup_auto_show_changed"],
        {"enabled": False, "source": "never_again", "name": "x"},
    ) == {"enabled": False, "source": "never_again"}
    assert clean_properties(
        CLIENT_EVENTS["mic_permission_asked"],
        {"source": "setup", "granted": True, "name": "x"},
    ) == {"source": "setup", "granted": True}


async def test_home_voice_explanation_keeps_only_the_outcome():
    # #257.4: how often the explanation before the permissions is read through
    # or left with "Not now"; nothing about the player rides along.
    assert clean_properties(
        CLIENT_EVENTS["home_voice_explanation"], {"outcome": "not_now", "name": "x"}
    ) == {"outcome": "not_now"}


async def test_home_voice_start_carries_nothing():
    # #257.5: only the count of quizzes started by the spoken word matters;
    # nothing about the player rides along.
    assert clean_properties(CLIENT_EVENTS["home_voice_start"], {"name": "x"}) == {}


async def test_readout_auto_recording_keeps_only_the_quiz_number():
    # #263.8: counts the TestFlight quizzes that recorded the read-out on their
    # own (the 3rd and 4th recordable quiz of a build); without the allowlist
    # entry the server would drop every one and the schedule would look dead.
    assert clean_properties(
        CLIENT_EVENTS["readout_auto_recording"], {"quiz": 3, "route": "car"}
    ) == {"quiz": 3}


async def test_quick_game_events_keep_only_the_mode():
    # #224.8: compares skipping and finishing in the quick quiz with the
    # normal flow, and whether the switch gets used; nothing else rides along.
    skipped = clean_properties(
        CLIENT_EVENTS["question_skipped"], {"quick": True, "question_id": "q1"}
    )
    assert skipped == {"quick": True}
    changed = clean_properties(
        CLIENT_EVENTS["quick_game_changed"], {"enabled": False, "name": "x"}
    )
    assert changed == {"enabled": False}
    ctx = clean_properties(
        CLIENT_EVENTS["quiz_context"], {"quick_game": True, "city": "Bratislava"}
    )
    assert ctx == {"quick_game": True}


async def test_answer_retry_events_keep_the_miss_and_what_followed():
    # #263.7 — beta feedback 2026-12-14: whether the quick game's one re-ask
    # saves answers the app did not capture; a dropped key would leave the
    # founder's decision unmeasurable. Nothing about the answer rides along.
    retry = clean_properties(
        CLIENT_EVENTS["answer_retry"],
        {
            "quick": True,
            "code": "silence",
            "heard_speech": False,
            "outcome": "retry",
            "transcript": "x",
        },
    )
    assert retry == {
        "quick": True,
        "code": "silence",
        "heard_speech": False,
        "outcome": "retry",
    }
    timed_out = clean_properties(
        CLIENT_EVENTS["quick_answer_timed_out"],
        {"mode": "voice", "kind": "open", "draft_sent": False, "retried": True},
    )
    assert timed_out["retried"] is True


async def test_silent_mode_events_keep_only_the_mode():
    # 2026-11-22: how many players turn sound off, and how many quizzes run
    # silent; a dropped key would leave both unanswerable.
    changed = clean_properties(
        CLIENT_EVENTS["silent_mode_changed"], {"enabled": True, "name": "x"}
    )
    assert changed == {"enabled": True}
    ctx = clean_properties(
        CLIENT_EVENTS["quiz_context"], {"silent_mode": True, "city": "Bratislava"}
    )
    assert ctx == {"silent_mode": True}


async def test_voice_commands_turned_on_keeps_only_where_and_the_answer():
    # #237: how many players turn commands on, from the onboarding or the quiz
    # listen bar, and how many then refuse speech recognition; nothing about
    # the device or the quiz rides along.
    cleaned = clean_properties(
        CLIENT_EVENTS["voice_commands_turned_on"],
        {"source": "listen_bar", "result": "denied", "language": "sk"},
    )
    assert cleaned == {"source": "listen_bar", "result": "denied"}


async def test_voice_command_window_keeps_counts_and_never_text():
    # One report per listening window decides whether sk / cs / uk stay on the
    # on-device recognizer: counts and one latency per language and engine.
    # What was heard must never be stored, whatever key a build sends it under.
    cleaned = clean_properties(
        CLIENT_EVENTS["voice_command_window"],
        {
            "engine": "dictation",
            "language": "sk",
            "screen": "question",
            "transcripts": 0,
            "matched": 0,
            "unmatched": 0,
            "late": 1,
            "cut_off": 0,
            "first_transcript_ms": None,
            "transcript": "zopakuj otázku",
            "heard": "zopakuj",
        },
    )
    assert cleaned == {
        "engine": "dictation",
        "language": "sk",
        "screen": "question",
        "transcripts": 0,
        "matched": 0,
        "unmatched": 0,
        "late": 1,
        "cut_off": 0,
    }


async def test_voice_command_keeps_language_path_and_latency_never_text():
    # Founder 2026-11-22: fired commands per command and language, next to the
    # windows per language, answer "are sk and cs recognised worse than en?";
    # speech_end_ms is how long a command took after the word. What was heard
    # must never be stored.
    cleaned = clean_properties(
        CLIENT_EVENTS["voice_command"],
        {
            "command": "next",
            "phase": "question",
            "language": "cs",
            "path": "final",
            "speech_end_ms": 640,
            "text": "další",
        },
    )
    assert cleaned == {
        "command": "next",
        "phase": "question",
        "language": "cs",
        "path": "final",
        "speech_end_ms": 640,
    }


async def test_sign_in_prompt_events_keep_only_kind_and_outcome():
    # #217.4: how many buyers of each kind (Plus, credit, custom pack) save their
    # purchase by signing in; nothing about the purchase or the account rides along.
    shown = clean_properties(
        CLIENT_EVENTS["sign_in_prompt_shown"], {"kind": "custom_pack", "pack": "x"}
    )
    assert shown == {"kind": "custom_pack"}
    result = clean_properties(
        CLIENT_EVENTS["sign_in_prompt_result"],
        {"kind": "credit", "outcome": "signed_in", "email": "a@b.c"},
    )
    assert result == {"kind": "credit", "outcome": "signed_in"}


async def test_server_emit_never_raises_without_db_or_for_unknown_names():
    recorder = AnalyticsRecorder(None)
    recorder.emit("quiz_started", subject_id="u", properties={"language": "sk"})
    recorder.emit("not_an_event")  # logged, dropped
    await drain_pending()


async def test_a_failing_write_is_swallowed():
    def _broken():
        raise RuntimeError("db down")

    recorder = AnalyticsRecorder(_broken)
    recorder.emit("quiz_started", subject_id="u")
    await drain_pending()  # would raise if the failure escaped the task


# ── Persistence (DB) ─────────────────────────────────────────────────────────


async def test_server_emit_persists_cleaned_row_with_app_version(db_sessionmaker):
    recorder = AnalyticsRecorder(db_sessionmaker)
    token = app_version_var.set("1.4 (77)")
    try:
        recorder.emit(
            "quota_hit",
            subject_id="anon-1",
            session_id="s1",
            properties={"stage": "start", "questions_used": 30, "email": "x@y"},
        )
    finally:
        app_version_var.reset(token)
    await drain_pending()

    (row,) = await _rows(db_sessionmaker)
    assert (row.name, row.subject_id, row.session_id, row.source) == (
        "quota_hit",
        "anon-1",
        "s1",
        "server",
    )
    assert row.app_version == "1.4 (77)"
    assert row.properties == {"stage": "start", "questions_used": 30}


async def test_client_batch_drops_unknown_events_and_clamps_future_clock(
    db_sessionmaker,
):
    recorder = AnalyticsRecorder(db_sessionmaker)
    future = datetime.now(timezone.utc) + timedelta(days=3)
    accepted, dropped = await recorder.record_client_batch(
        [
            ClientEvent("paywall_viewed", future, None, {"source": "quota"}),
            ClientEvent("quiz_started", None, "s1", {}),  # server-only name
            ClientEvent("made_up", None, None, {}),
            # Offset-less device timestamp: stored as UTC, never a 500.
            ClientEvent("app_opened", datetime(2026, 10, 1, 12, 0), None, {}),
        ],
        subject_id="anon-2",
        app_version="1.4",
    )
    assert (accepted, dropped) == (2, 2)
    rows = {r.name: r for r in await _rows(db_sessionmaker)}
    assert rows["paywall_viewed"].source == "ios"
    assert rows["paywall_viewed"].occurred_at <= datetime.now(timezone.utc)
    assert rows["app_opened"].occurred_at == datetime(
        2026, 10, 1, 12, 0, tzinfo=timezone.utc
    )


async def test_ingest_route_takes_subject_from_bearer_not_body(db_sessionmaker):
    limiter.reset()
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(analytics_routes.router, prefix="/api/v1")
    app.state.analytics = AnalyticsRecorder(db_sessionmaker)
    app.dependency_overrides[deps.require_auth_or_grace] = lambda: AuthSubject(
        subject_id="anon-bearer", is_legacy=False, authenticated=True
    )
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        ok = await client.post(
            "/api/v1/analytics/events",
            headers={"X-App-Version": "1.5"},
            json={
                "subject_id": "someone-else",
                "events": [
                    {
                        "name": "voice_command",
                        "properties": {"command": "skip", "phase": "asking"},
                    }
                ],
            },
        )
        too_big = await client.post(
            "/api/v1/analytics/events",
            json={"events": [{"name": "app_opened"}] * 51},
        )

    assert ok.status_code == 200 and ok.json() == {"accepted": 1, "dropped": 0}
    assert too_big.status_code == 422
    (row,) = await _rows(db_sessionmaker)
    assert row.subject_id == "anon-bearer"
    assert row.app_version == "1.5"


async def test_account_erase_deletes_the_subjects_events(db_sessionmaker):
    import uuid

    from app.auth.account_service import erase_account
    from app.db.models import User

    user_id = uuid.uuid4()
    async with db_sessionmaker() as s:
        s.add(User(id=user_id, apple_sub="apple-sub-51"))
        await s.commit()
    recorder = AnalyticsRecorder(db_sessionmaker)
    await recorder.record_client_batch(
        [ClientEvent("app_opened", None, None, {})],
        subject_id=str(user_id),
        app_version=None,
    )
    await recorder.record_client_batch(
        [ClientEvent("app_opened", None, None, {})],
        subject_id="someone-else",
        app_version=None,
    )
    async with db_sessionmaker() as s:
        user = await s.get(User, user_id)
        await erase_account(s, user)
        await s.commit()

    assert [r.subject_id for r in await _rows(db_sessionmaker)] == ["someone-else"]


# ── Flow emits at the real transitions (no DB) ───────────────────────────────


def _mcq(qid: str) -> Question:
    # MCQ so the real evaluator grades deterministically (no LLM call).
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


class _Manager:
    async def update_session(self, session):
        return True


def _flow(spy, *, allowed=True, next_question=None) -> QuizFlowService:
    async def _parse(user_input, current_question, phase):
        return [{"intent_type": "answer", "extracted_data": {"answer": user_input}}]

    parser = MagicMock()
    parser.parse = AsyncMock(side_effect=_parse)
    retriever = MagicMock()
    retriever.get = AsyncMock(side_effect=_mcq)
    retriever.get_next_question = AsyncMock(return_value=next_question)
    retriever.pack_is_generating = AsyncMock(return_value=False)
    usage = MagicMock()
    usage.check_limit = AsyncMock(return_value=(allowed, 0, None))
    usage.get_usage = AsyncMock(
        return_value={
            "questions_used": 30,
            "questions_limit": 30,
            "resets_at": "x",
            "plan": "free",
        }
    )
    usage.record_question = AsyncMock()
    return QuizFlowService(
        session_manager=_Manager(),
        input_parser=parser,
        question_retriever=retriever,
        answer_evaluator=AnswerEvaluator(),
        tts_service=None,
        usage_tracker=usage,
        translation_service=None,
        analytics=spy,
    )


def _session(max_questions: int) -> QuizSession:
    return QuizSession(
        session_id="s51",
        user_id="anon-51",
        phase=SessionPhase.ASKING,
        current_question_id="q1",
        asked_question_ids=["q1"],
        max_questions=max_questions,
        participants=[Participant(participant_id="p1", display_name="Driver")],
    )


async def test_last_answer_emits_graded_answer_and_completion():
    """Completion rate + wrong-answer rate both come from this one path."""
    spy = _SpyRecorder()
    await _flow(spy).process_answer(_session(1), "Neptune", route="voice")

    (answer,) = spy.named("answer_evaluated")
    assert answer["result"] == "correct"
    assert answer["route"] == "voice"
    assert answer["question_type"] == "text_multichoice"
    assert answer["category"] == "science"
    (done,) = spy.named("quiz_completed")
    assert done == {
        "reason": "max_questions",
        "questions_asked": 1,
        "score": 1.0,
        "is_pack": False,
        "game_kind": "solo",
        "build_channel": "app_store",
    }


async def test_running_out_of_free_questions_mid_quiz_emits_quota_hit():
    """Quota pressure is the upgrade-funnel signal (#93)."""
    spy = _SpyRecorder()
    await _flow(spy, allowed=False).process_answer(_session(10), "Mars", route="text")

    assert spy.named("quota_hit") == [
        {
            "stage": "mid_quiz",
            "questions_used": 30,
            "questions_limit": 30,
            "plan": "free",
        }
    ]
    assert spy.named("quiz_completed")[0]["reason"] == "usage_limit"
    assert spy.named("answer_evaluated")[0]["result"] == "incorrect"


async def test_a_mid_quiz_answer_does_not_claim_completion():
    spy = _SpyRecorder()
    flow = _flow(spy, next_question=_mcq("q2"))
    flow._advance_to_question = AsyncMock(side_effect=lambda s, q, r, a: r)
    await flow.process_answer(_session(10), "Neptune", route="text")

    assert len(spy.named("answer_evaluated")) == 1
    assert spy.named("quiz_completed") == []
    await asyncio.sleep(0)
