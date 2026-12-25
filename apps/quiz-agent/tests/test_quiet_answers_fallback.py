"""#263 — beta feedback 2026-12-14: quiet answers from the back seat.

A correct quiet answer came back empty from OpenAI and was only recovered by
ElevenLabs when it got the option words. The app must also be told when the
text came from that fallback (to confirm it) and what was heard when it was
judged "not an answer" (to show it).
"""

from __future__ import annotations

import io
from unittest.mock import AsyncMock

import pytest
from app.analytics.taxonomy import SERVER_EVENTS, clean_properties
from app.api.deps import InputResponse
from app.voice import transcriber as transcriber_module
from app.voice.scribe import ScribeResult
from app.voice.transcriber import VoiceTranscriber

from tests import test_answer_retry_contract as contract
from tests.test_answer_retry_contract import _CODES, _Harness, _mcq, _open

client_for = contract.client_for

pytestmark = pytest.mark.asyncio


@pytest.fixture
def scribe(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("LLM_GATEWAY", "direct")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "el-test")
    monkeypatch.setattr(transcriber_module, "TRANSIENT_RETRY_BACKOFF_S", 0)
    mock = AsyncMock(return_value=ScribeResult(text="Дуріан", language="uk"))
    monkeypatch.setattr(transcriber_module, "scribe_transcribe", mock)
    return mock


def _primary_empty() -> VoiceTranscriber:
    t = VoiceTranscriber()
    create = AsyncMock(return_value=type("Resp", (), {"text": ""})())
    t.client = type(
        "C",
        (),
        {
            "audio": type(
                "A", (), {"transcriptions": type("T", (), {"create": create})()}
            )()
        },
    )()
    return t


async def test_option_words_reach_the_scribe_fallback(scribe):
    """Why: with the four option words Scribe recovers the quiet answer."""
    t = _primary_empty()
    result = await t.transcribe(
        io.BytesIO(b"x"), "a.wav", language="uk", keyterms=["Дуріан", "Манго"]
    )
    assert scribe.await_args.args[2] == ["Дуріан", "Манго"]
    assert result.text == "Дуріан"
    assert result.stt_fallback == "recovered"


async def test_open_question_gives_scribe_no_keyterms(scribe):
    """Why: feeding the expected answer would be cheating; open = no terms."""
    await _primary_empty().transcribe(io.BytesIO(b"x"), "a.wav", language="uk")
    assert scribe.await_args.args[2] is None


async def test_fallback_that_hears_nothing_is_marked_empty(scribe):
    scribe.return_value = ScribeResult(text="", language="uk")
    result = await _primary_empty().transcribe(io.BytesIO(b"x"), "a.wav")
    assert result.text == "" and result.stt_fallback == "empty"


async def test_primary_text_never_marks_fallback(scribe):
    t = _primary_empty()
    t.client.audio.transcriptions.create.return_value = type(
        "Resp", (), {"text": "Mango"}
    )()
    result = await t.transcribe(io.BytesIO(b"x"), "a.wav")
    assert result.stt_fallback == "none"
    scribe.assert_not_awaited()


async def test_answer_from_the_fallback_is_uncertain(client_for):
    h = _Harness(_open())
    h.transcriber.stt_fallback = "recovered"
    c = await client_for(h)
    resp = await h.voice(c, "curling")
    assert resp.status_code == 200
    assert resp.json()["answer_uncertain"] is True


async def test_normal_answer_is_not_uncertain(client_for):
    h = _Harness(_open())
    c = await client_for(h)
    resp = await h.voice(c, "curling")
    assert resp.json()["answer_uncertain"] is False


async def test_old_response_shape_still_valid():
    """Live builds omit the new key; the default must keep the shape additive."""
    assert InputResponse.model_fields["answer_uncertain"].default is False


async def test_unmatched_rejection_carries_what_was_heard(client_for):
    # 263.7 (founder 2026-12-15): "hmm what" is no longer rejected as "no_answer";
    # on a multiple-choice question it matches no option, and that rejection
    # carries ``heard`` for the app's confirmation screen.
    h = _Harness(_mcq(), capabilities=_CODES)
    c = await client_for(h)
    resp = await h.voice(c, "hmm what")
    detail = resp.json()["detail"]
    assert detail["code"] == "mcq_unmatched"
    assert detail["heard"] == "hmm what"


async def test_legacy_unclear_words_are_graded_not_rejected(client_for):
    h = _Harness(_mcq())
    c = await client_for(h)
    resp = await h.voice(c, "hmm what")
    assert resp.status_code == 200


async def test_stt_fallback_survives_the_analytics_allowlist():
    row = clean_properties(
        SERVER_EVENTS["transcription_failed"],
        {"reason": "no_answer", "stt_fallback": "recovered"},
    )
    assert row["stt_fallback"] == "recovered"
