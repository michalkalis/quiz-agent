"""Beta shadow comparison (2026-12-10): what is kept about a tester's answers.

Why: the pairs hold what testers said. The texts may live only for the
retention days, never in logs (#193), go with the account on deletion and
show up in the person's data export, like the voice recordings do.
"""

from __future__ import annotations

import io
import logging
from datetime import UTC, datetime, timedelta

import pytest
from app.db.models import SttShadowPair
from app.voice.scribe import ScribeResult
from app.voice.stt_shadow import SttShadow, enqueue_answer
from app.voice.transcriber import TranscriptionResult
from sqlalchemy import select

from tests import test_answer_retry_contract as base
from tests.test_auth_me_endpoints import (
    _asgi,
    _auth,
    _make_account,
    _make_app,
    _rows,
)
from tests.test_auth_me_erase_unlinks import _delete
from tests.test_auth_me_voice_samples import FakeStorage
from tests.test_stt_shadow import _job, _settings

pytestmark = pytest.mark.asyncio

NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)


def _pair(user_id: str, age_days: int = 0) -> SttShadowPair:
    return SttShadowPair(
        session_id="s1", user_id=user_id, build_channel="testflight",
        created_at=NOW - timedelta(days=age_days), openai_text="Mars",
        openai_empty=False, openai_correct=False, scribe_model="scribe_v3",
        scribe_source="shadow", scribe_status="ok", scribe_text="Jupiter",
        scribe_ms=700,
    )  # fmt: skip


async def test_retention_nulls_texts_after_n_days_keeps_the_rest(db_sessionmaker):
    async with db_sessionmaker() as s:
        s.add_all([_pair("old", age_days=31), _pair("new", age_days=29)])
        await s.commit()
    shadow = SttShadow(db_sessionmaker, settings=_settings, now=lambda: NOW)

    assert await shadow.cleanup() == 1

    async with db_sessionmaker() as s:
        rows = {
            r.user_id: r for r in (await s.execute(select(SttShadowPair))).scalars()
        }
    old, new = rows["old"], rows["new"]
    assert (old.openai_text, old.scribe_text) == (None, None)
    assert (old.openai_correct, old.scribe_status, old.scribe_ms) == (False, "ok", 700)
    assert (new.openai_text, new.scribe_text) == ("Mars", "Jupiter")


async def test_logs_carry_lengths_and_status_never_the_words(db_sessionmaker, caplog):
    async def scribe(*args, **kwargs):
        return ScribeResult(text="Secret Scribe Words", language="en")

    shadow = SttShadow(db_sessionmaker, scribe=scribe, settings=_settings)
    caplog.set_level(logging.DEBUG)
    await shadow.process(_job(openai_text="Secret OpenAI Words"))
    shadow.offer(_job(openai_text="Secret OpenAI Words"))

    assert "status=ok" in caplog.text
    assert "Secret" not in caplog.text


async def test_fallback_answer_is_enqueued_without_reading_the_audio(db_sessionmaker):
    shadow = SttShadow(db_sessionmaker, settings=_settings, rng=lambda: 0.0)

    async def _on(session):
        return True

    shadow.wanted = _on
    result = TranscriptionResult("Jupiter", "en", 0.0, 0.0, 1.0, provider="elevenlabs")
    await enqueue_answer(
        shadow, base._session(), audio_file=io.BytesIO(b"RIFF-not-sent-again"), filename="a.wav",
        question_id="q1", app_version="1.4", transcription=result,
        openai_ms=900, openai_correct=True, keyterms=None,
    )  # fmt: skip
    job = shadow.queue.get_nowait()
    assert (job.fallback_text, job.fallback_correct, job.openai_correct) == (
        "Jupiter", True, None,
    )  # fmt: skip
    assert job.audio == b"", "Scribe already ran: no audio is kept for it"


async def test_account_delete_removes_the_pairs(db_sessionmaker):
    app = _make_app(db_sessionmaker)
    app.state.voice_sample_storage = FakeStorage()
    user_id, bearer = await _make_account(db_sessionmaker, apple_sub="a.shadow")
    async with db_sessionmaker() as s:
        s.add_all([_pair(user_id), _pair("someone-else")])
        await s.commit()

    assert (await _delete(app, bearer)).status_code == 204

    remaining = await _rows(db_sessionmaker, SttShadowPair)
    assert [r.user_id for r in remaining] == ["someone-else"]


async def test_export_includes_the_pairs(db_sessionmaker):
    app = _make_app(db_sessionmaker)
    user_id, bearer = await _make_account(db_sessionmaker, apple_sub="a.shadow2")
    async with db_sessionmaker() as s:
        s.add_all([_pair(user_id), _pair("someone-else")])
        await s.commit()

    async with _asgi(app) as c:
        resp = await c.get("/api/v1/auth/me/export", headers=_auth(bearer))

    assert resp.status_code == 200, resp.text
    [pair] = resp.json()["answer_recognition_pairs"]
    assert (pair["openai_text"], pair["scribe_text"]) == ("Mars", "Jupiter")
