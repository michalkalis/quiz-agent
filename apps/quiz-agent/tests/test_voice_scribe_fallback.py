"""ElevenLabs Scribe as a fallback for an EMPTY answer transcript (2026-12-07).

Measured on 79 founder-labelled recordings: the primary recogniser returned
nothing on 7, Scribe heard 5 of them; as the main recogniser Scribe lost
(51/79 vs 61/79). So it may only ever rescue an empty clip, and it must never
make things worse than today: a slow or failing Scribe leaves the player with
exactly the old "please repeat" path, and a heard answer never costs a Scribe call.
"""

from __future__ import annotations

import io
from unittest.mock import AsyncMock

import httpx
import openai
import pytest
from app.voice import transcriber as transcriber_module
from app.voice.transcriber import VoiceTranscriber

pytestmark = pytest.mark.asyncio


class _Http:
    """Stand-in for httpx.AsyncClient; records posts, never touches the network."""

    def __init__(self, post):
        self.post = post

    def __call__(self, *a, **kw):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


def _response(status, body):
    return type("R", (), {"status_code": status, "json": lambda self: body})()


def _ok(text):
    return AsyncMock(return_value=_response(200, {"text": text}))


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("LLM_GATEWAY", "direct")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "el-test")
    monkeypatch.setattr(transcriber_module, "TRANSIENT_RETRY_BACKOFF_S", 0)
    yield


def _transcriber(primary_text, post, monkeypatch):
    t = VoiceTranscriber()
    create = AsyncMock(return_value=type("Resp", (), {"text": primary_text})())
    t.client = type(
        "C",
        (),
        {
            "audio": type(
                "A", (), {"transcriptions": type("T", (), {"create": create})()}
            )()
        },
    )()
    monkeypatch.setattr(transcriber_module.httpx, "AsyncClient", _Http(post))
    return t


async def _run(t):
    return await t.transcribe(io.BytesIO(b"x"), "a.wav", language="sk")


async def test_empty_primary_is_rescued_by_scribe(monkeypatch):
    """The point of the feature: 5 of 7 empty clips were heard correctly."""
    post = _ok("Harper's Bazaar")
    result = await _run(_transcriber("", post, monkeypatch))
    assert result.text == "Harper's Bazaar"
    assert post.await_args.kwargs["data"]["language_code"] == "sk"


@pytest.mark.parametrize("scribe", ["empty", "error", "timeout", "http500"])
async def test_scribe_failing_leaves_todays_empty_result(monkeypatch, scribe):
    """A fallback must never be worse than no fallback: the player is just
    asked to repeat, and nothing raises into the route."""
    if scribe == "empty":
        post = _ok("  ")
    elif scribe == "error":
        post = AsyncMock(side_effect=RuntimeError("boom"))
    elif scribe == "timeout":
        post = AsyncMock(side_effect=TimeoutError())
    else:
        post = AsyncMock(return_value=_response(500, {}))
    result = await _run(_transcriber("", post, monkeypatch))
    assert result.text == ""
    assert not result.is_valid()


async def test_a_heard_answer_never_calls_scribe(monkeypatch):
    """Scribe costs ElevenLabs credits and latency; only empty clips earn it."""
    post = _ok("other")
    result = await _run(_transcriber("Váh", post, monkeypatch))
    assert result.text == "Váh"
    post.assert_not_awaited()


async def test_kill_switch_off_never_calls_scribe(monkeypatch):
    monkeypatch.setenv("STT_EMPTY_FALLBACK_ENABLED", "false")
    post = _ok("rescued")
    result = await _run(_transcriber("", post, monkeypatch))
    assert result.text == ""
    post.assert_not_awaited()


async def test_exhausted_elevenlabs_budget_skips_scribe(monkeypatch):
    """Scribe draws on the same daily credit pool as question speech."""
    post = _ok("rescued")
    t = _transcriber("", post, monkeypatch)
    t.scribe_budget = type("B", (), {"exhausted_now": lambda self: True})()
    assert (await _run(t)).text == ""
    post.assert_not_awaited()


# 2026-12-10: OpenAI ran out of credit and every spoken answer 500'd.
# A failing primary must reach Scribe once before the player sees an error.


def _exhausted():
    body = {"error": {"code": "credit_balance_exhausted", "type": "insufficient_quota"}}
    return openai.RateLimitError(
        "no credit",
        response=httpx.Response(429, request=httpx.Request("POST", "https://x")),
        body=body["error"],
    )


def _down():
    return openai.APIConnectionError(request=httpx.Request("POST", "https://x"))


def _failing(error, post, monkeypatch):
    t = _transcriber("", post, monkeypatch)
    create = AsyncMock(side_effect=error)
    t.client.audio.transcriptions.create = create
    return t, create


async def test_exhausted_credit_goes_straight_to_scribe_without_retry(monkeypatch):
    """Waiting 0.3 s cannot refill an account; the player's answer must still count."""
    slept = AsyncMock()
    monkeypatch.setattr(transcriber_module.asyncio, "sleep", slept)
    post = _ok("Harper's Bazaar")
    t, create = _failing(_exhausted(), post, monkeypatch)
    result = await _run(t)
    assert result.text == "Harper's Bazaar"
    assert create.await_count == 1
    slept.assert_not_awaited()


async def test_openai_down_twice_is_rescued_by_scribe(monkeypatch):
    post = _ok("Váh")
    t, create = _failing(_down(), post, monkeypatch)
    assert (await _run(t)).text == "Váh"
    assert create.await_count == 2


@pytest.mark.parametrize("why", ["disabled", "over_budget", "scribe_fails"])
async def test_failed_primary_and_no_scribe_raises_the_openai_error(monkeypatch, why):
    """No rescue means the same error path as before, carrying the OpenAI reason."""
    post = _ok("rescued")
    if why == "disabled":
        monkeypatch.setenv("STT_EMPTY_FALLBACK_ENABLED", "false")
    if why == "scribe_fails":
        post = AsyncMock(side_effect=RuntimeError("boom"))
    t, _ = _failing(_exhausted(), post, monkeypatch)
    if why == "over_budget":
        t.scribe_budget = type("B", (), {"exhausted_now": lambda self: True})()
    with pytest.raises(RuntimeError, match="Transcription failed: .*no credit"):
        await _run(t)
    if why != "scribe_fails":
        post.assert_not_awaited()
