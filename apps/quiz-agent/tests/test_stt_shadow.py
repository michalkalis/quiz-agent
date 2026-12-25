"""Beta shadow comparison of OpenAI and ElevenLabs answer recognition
(founder, 2026-12-10).

Why these tests: the shadow exists only to collect evidence; it must never
cost a player anything. A slow or broken Scribe may not delay, change or fail
the answer, nothing may run outside TestFlight or with a switch off, and it
may never eat the ElevenLabs credit that question audio and the gameplay
fallback live on. No wall-clock waiting: the worker step is run by hand.
"""

from __future__ import annotations

import asyncio
import os

os.environ.setdefault("OPENAI_API_KEY", "sk-test")

import pytest
import pytest_asyncio
from app import app_switches
from app.config import get_settings
from app.db.models import SttShadowPair
from app.voice.scribe import ScribeResult
from app.voice.stt_shadow import QUEUE_MAX, ShadowJob, SttShadow
from sqlalchemy import select

from tests import test_answer_retry_contract as base
from tests.test_voice_submit_stages import _harness, _submit

client_for = base.client_for  # the fixture, re-exported for pytest

pytestmark = pytest.mark.asyncio


def _settings(**over):
    values = {
        "stt_shadow_enabled": True,
        "stt_shadow_sample_rate": 1.0,
        "stt_shadow_timeout_s": 8.0,
    }
    values.update(over)
    return get_settings().model_copy(update=values)


class _Scribe:
    """Records calls; ``hang`` never answers, ``fail`` raises."""

    def __init__(self, text="Jupiter", hang=False, fail=False):
        self.calls = 0
        self.text, self.hang, self.fail = text, hang, fail

    async def __call__(self, audio, language, keyterms, model_id, timeout, filename):
        self.calls += 1
        if self.hang:
            await asyncio.Event().wait()
        if self.fail:
            raise RuntimeError("provider down")
        return ScribeResult(text=self.text, language="en")


class _Budget:
    def __init__(self, exhausted: bool):
        self._exhausted = exhausted

    async def exhausted(self) -> bool:
        return self._exhausted


def _job(**over) -> ShadowJob:
    values = {
        "session_id": "s1", "user_id": "u1", "question_id": "q1", "language": "en",
        "app_version": "1.4", "build_channel": "testflight", "audio": b"RIFF",
        "filename": "a.wav", "audio_s": 5, "openai_text": "Jupiter", "openai_ms": 900,
        "openai_correct": True,
    }  # fmt: skip
    values.update(over)
    return ShadowJob(**values)


async def _rows(db) -> list[SttShadowPair]:
    async with db() as s:
        return list((await s.execute(select(SttShadowPair))).scalars().all())


@pytest_asyncio.fixture
async def switch_on(db_sessionmaker):
    app_switches.reset_cache()
    await app_switches.write(db_sessionmaker, {"stt_shadow_enabled": True}, [])
    yield
    app_switches.reset_cache()


# ── the answer itself never waits for or depends on Scribe ──────────────────


async def _shadowed_submit(client_for, db, scribe, **settings):
    h = _harness()
    h.manager.stored.build_channel = "testflight"
    shadow = SttShadow(db, scribe=scribe, settings=lambda: _settings(**settings))
    h.app.state.stt_shadow = shadow
    resp = await _submit(h, await client_for(h))
    return resp, shadow


async def test_hanging_scribe_answer_is_immediate_and_identical(
    client_for, db_sessionmaker, switch_on
):
    plain = await _submit(h := _harness(), await client_for(h))
    scribe = _Scribe(hang=True)

    resp, shadow = await _shadowed_submit(
        client_for, db_sessionmaker, scribe, stt_shadow_timeout_s=0.01
    )

    assert resp.status_code == 200
    assert resp.json()["evaluation"] == plain.json()["evaluation"]
    assert scribe.calls == 0, "the response never waited for Scribe"
    await shadow.process(shadow.queue.get_nowait())  # the worker, later
    [row] = await _rows(db_sessionmaker)
    assert (row.scribe_status, row.openai_text, row.openai_correct) == (
        "timeout", "curling", True,
    )  # fmt: skip


async def test_scribe_error_answer_still_200_row_says_error(
    client_for, db_sessionmaker, switch_on
):
    resp, shadow = await _shadowed_submit(
        client_for, db_sessionmaker, _Scribe(fail=True)
    )
    assert resp.status_code == 200
    await shadow.process(shadow.queue.get_nowait())
    [row] = await _rows(db_sessionmaker)
    assert row.scribe_status == "error" and row.scribe_text is None


async def test_ok_pair_stores_both_texts(client_for, db_sessionmaker, switch_on):
    _, shadow = await _shadowed_submit(client_for, db_sessionmaker, _Scribe("Curling."))
    await shadow.process(shadow.queue.get_nowait())
    [row] = await _rows(db_sessionmaker)
    assert (row.scribe_status, row.scribe_source, row.scribe_text) == (
        "ok", "shadow", "Curling.",
    )  # fmt: skip
    assert row.build_channel == "testflight" and row.openai_empty is False


async def test_full_queue_drops_without_raising():
    shadow = SttShadow(None)
    accepted = [shadow.offer(_job()) for _ in range(QUEUE_MAX + 1)]
    assert accepted.count(True) == QUEUE_MAX and accepted[-1] is False
    assert shadow.dropped == 1
    await shadow.stop()
    assert shadow.queue.empty(), "shutdown drops what is still waiting"


# ── the gate: TestFlight only, both switches, sampling ──────────────────────


async def _wanted(db, channel="testflight", **settings) -> bool:
    session = base._session()
    session.build_channel = channel
    shadow = SttShadow(db, settings=lambda: _settings(**settings), rng=lambda: 0.5)
    return await shadow.wanted(session)


async def test_gate_passes_for_a_testflight_answer(db_sessionmaker, switch_on):
    assert await _wanted(db_sessionmaker)


async def test_app_store_answer_is_never_shadowed(db_sessionmaker, switch_on):
    assert not await _wanted(db_sessionmaker, channel=None)


async def test_env_off_means_no_job(db_sessionmaker, switch_on):
    assert not await _wanted(db_sessionmaker, stt_shadow_enabled=False)


async def test_switch_off_means_no_job(db_sessionmaker):
    app_switches.reset_cache()
    assert not await _wanted(db_sessionmaker)


async def test_sample_rate_zero_means_no_job(db_sessionmaker, switch_on):
    assert not await _wanted(db_sessionmaker, stt_shadow_sample_rate=0.0)


async def test_no_job_reaches_the_queue_when_the_gate_fails(
    client_for, db_sessionmaker
):
    app_switches.reset_cache()  # switch off
    resp, shadow = await _shadowed_submit(client_for, db_sessionmaker, _Scribe())
    assert resp.status_code == 200 and shadow.queue.empty()


# ── credit: never starve TTS or the gameplay fallback ───────────────────────


async def test_shadow_cap_reached_no_scribe_call(db_sessionmaker):
    scribe = _Scribe()
    shadow = SttShadow(
        db_sessionmaker, scribe=scribe,
        settings=lambda: _settings(stt_shadow_daily_credits=7),
    )  # fmt: skip
    await shadow.process(_job(audio_s=5))  # 5 of 7
    await shadow.process(_job(audio_s=5))  # would be 10 > 7
    statuses = sorted(r.scribe_status for r in await _rows(db_sessionmaker))
    assert statuses == ["budget_shadow", "ok"] and scribe.calls == 1


async def test_global_budget_exhausted_no_scribe_call(db_sessionmaker):
    scribe = _Scribe()
    shadow = SttShadow(
        db_sessionmaker, _Budget(exhausted=True), scribe=scribe, settings=_settings
    )
    await shadow.process(_job())
    [row] = await _rows(db_sessionmaker)
    assert row.scribe_status == "budget_global" and scribe.calls == 0


async def test_fallback_already_used_scribe_no_second_call(db_sessionmaker):
    scribe = _Scribe()
    shadow = SttShadow(db_sessionmaker, scribe=scribe, settings=_settings)
    await shadow.process(
        _job(openai_text="", openai_correct=None, fallback_text="Jupiter",
             fallback_correct=True, audio=b"")
    )  # fmt: skip
    [row] = await _rows(db_sessionmaker)
    assert scribe.calls == 0
    assert (row.scribe_source, row.scribe_status, row.scribe_correct) == (
        "fallback", "ok", True,
    )  # fmt: skip
    assert row.openai_empty is True
