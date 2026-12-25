"""Beta shadow comparison of OpenAI and ElevenLabs answer recognition
(founder, 2026-12-10).

For TestFlight players, a spoken answer the game already graded with OpenAI
also goes to ElevenLabs Scribe, in the background, and the pair is stored in
``stt_shadow_pairs``; a later script decides whether Scribe could replace
OpenAI. Nothing here can change, delay or fail an answer: the route only
enqueues (a full queue drops), ONE worker task calls Scribe one answer at a
time, and every failure ends up as ``scribe_status`` on the row, never raised,
retried or alerted.

On only when env ``STT_SHADOW_ENABLED`` AND the app switch
``stt_shadow_enabled`` are on. Draws on its own daily credit cap and stops
whenever the global ElevenLabs budget is spent, so it never starves question
audio or the gameplay fallback. Logs carry lengths and status only (#193).
"""

from __future__ import annotations

import asyncio
import logging
import random
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from .. import app_switches
from ..analytics.session_kind import game_kind, session_build_channel
from ..config import Settings, get_settings
from ..db.models import SttShadowPair, UsageCounter
from .scribe import scribe_transcribe

logger = logging.getLogger(__name__)

QUEUE_MAX = 50
SWITCH = "stt_shadow_enabled"
# Assumption (unverified against ElevenLabs billing): one credit per started
# second of audio. Only bounds this experiment's own daily cap.
CREDITS_PER_SECOND = 1
_SUBJECT = "__service__"  # same service row owner as the ElevenLabs budget
CLEANUP_EVERY_S = 3600.0


def _metric(day: date) -> str:
    return f"stt_shadow_credits:{day.isoformat()}"


@dataclass
class ShadowJob:
    session_id: str
    user_id: str
    question_id: str | None
    language: str | None
    app_version: str | None
    build_channel: str
    audio: bytes
    filename: str
    audio_s: int
    openai_text: str
    openai_ms: int | None
    openai_correct: bool | None
    keyterms: list[str] | None = None
    # Set when the gameplay fallback already asked Scribe on this answer.
    fallback_text: str | None = None
    fallback_correct: bool | None = None


async def enqueue_answer(
    shadow: SttShadow | None,
    session,
    *,
    audio_file,
    filename: str,
    question_id: str | None,
    app_version: str | None,
    transcription,
    openai_ms: int | None,
    openai_correct: bool | None,
    keyterms: list[str] | None,
) -> None:
    """Called by the voice route once the verdict exists. Never raises; reads
    the audio only when the gate passes."""
    if shadow is None:
        return
    try:
        if not await shadow.wanted(session):
            return
        from ..usage.caps import recording_seconds  # lazy: keeps imports light

        audio_s = recording_seconds(audio_file)
        audio_file.seek(0)
        by_fallback = getattr(transcription, "provider", "openai") != "openai"
        shadow.offer(
            ShadowJob(
                session_id=session.session_id,
                user_id=session.user_id,
                question_id=question_id,
                language=session.language,
                app_version=(app_version or "")[:32] or None,
                build_channel=session_build_channel(session),
                audio=b"" if by_fallback else audio_file.read(),
                filename=filename,
                audio_s=audio_s,
                openai_text="" if by_fallback else transcription.text,
                openai_ms=openai_ms,
                # On a fallback answer the game's verdict is Scribe's.
                openai_correct=None if by_fallback else openai_correct,
                keyterms=keyterms,
                fallback_correct=openai_correct if by_fallback else None,
                fallback_text=transcription.text if by_fallback else None,
            )
        )
    except Exception as exc:  # noqa: BLE001 — the answer never pays for this
        logger.warning("stt_shadow not enqueued: %s", type(exc).__name__)


class SttShadow:
    def __init__(
        self,
        sessionmaker,
        budget=None,
        scribe: Callable[..., Awaitable[Any]] = scribe_transcribe,
        settings: Callable[[], Settings] = get_settings,
        rng: Callable[[], float] = random.random,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._sessionmaker = sessionmaker
        self._budget = budget  # ElevenLabsBudget, shared with TTS and fallback
        self._scribe = scribe
        self._settings = settings
        self._rng = rng
        self._now = now
        self.queue: asyncio.Queue[ShadowJob] = asyncio.Queue(maxsize=QUEUE_MAX)
        self.dropped = 0
        self._task: asyncio.Task[None] | None = None

    # ── request side ────────────────────────────────────────────────────────
    async def wanted(self, session) -> bool:
        """Cheap checks first; the switch read is cached and fails open to off."""
        s = self._settings()
        if not s.stt_shadow_enabled or self._sessionmaker is None:
            return False
        if game_kind(session) == "together":  # rooms are out of scope
            return False
        if session_build_channel(session) != "testflight":
            return False
        if self._rng() >= s.stt_shadow_sample_rate:
            return False
        return await app_switches.is_on(s, self._sessionmaker, SWITCH)

    def offer(self, job: ShadowJob) -> bool:
        try:
            self.queue.put_nowait(job)
            return True
        except asyncio.QueueFull:
            self.dropped += 1
            logger.info("stt_shadow status=dropped queue_full dropped=%d", self.dropped)
            return False

    # ── worker ──────────────────────────────────────────────────────────────
    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.get_running_loop().create_task(self.run())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass  # the expected end of a cancelled worker
            self._task = None
        while not self.queue.empty():  # shutdown drops what is still waiting
            self.queue.get_nowait()

    async def run(self) -> None:
        last_cleanup = 0.0
        while True:
            if time.monotonic() - last_cleanup >= CLEANUP_EVERY_S:
                last_cleanup = time.monotonic()
                try:
                    await self.cleanup()
                except Exception as exc:  # noqa: BLE001 — retried next hour
                    logger.warning("stt_shadow cleanup failed: %s", type(exc).__name__)
            try:
                job = await asyncio.wait_for(self.queue.get(), CLEANUP_EVERY_S)
            except TimeoutError:
                continue
            try:
                await self.process(job)
            except Exception as exc:  # noqa: BLE001 — the row is lost, never the game
                logger.warning("stt_shadow row not stored: %s", type(exc).__name__)

    async def process(self, job: ShadowJob) -> None:
        s = self._settings()
        row = SttShadowPair(
            session_id=job.session_id,
            user_id=job.user_id,
            question_id=job.question_id,
            language=job.language,
            app_version=job.app_version,
            build_channel=job.build_channel,
            audio_ms=job.audio_s * 1000,
            openai_text=job.openai_text,
            openai_ms=job.openai_ms,
            openai_empty=not job.openai_text.strip(),
            openai_correct=job.openai_correct,
            scribe_model=s.stt_shadow_model_id,
            scribe_source="shadow",
        )
        if job.fallback_text is not None:
            row.scribe_source = "fallback"
            self._fill(row, job.fallback_text, None, None)
            row.scribe_correct = job.fallback_correct
            row.scribe_judge = "game"
        elif self._budget is not None and await self._budget.exhausted():
            row.scribe_status = "budget_global"
        elif not await self._take_credits(job.audio_s * CREDITS_PER_SECOND, s):
            row.scribe_status = "budget_shadow"
        else:
            await self._call(row, job, s)
        async with self._sessionmaker() as db:
            db.add(row)
            await db.commit()
        logger.info(
            "stt_shadow status=%s source=%s latency_ms=%s openai_chars=%d scribe_chars=%d",
            row.scribe_status,
            row.scribe_source,
            row.scribe_ms,
            len(job.openai_text),
            len(row.scribe_text or ""),
        )

    async def _call(self, row: SttShadowPair, job: ShadowJob, s: Settings) -> None:
        started = time.monotonic()
        try:
            result = await asyncio.wait_for(
                self._scribe(
                    job.audio,
                    job.language,
                    job.keyterms if s.stt_shadow_keyterms else None,
                    s.stt_shadow_model_id,
                    s.stt_shadow_timeout_s,
                    filename=job.filename,
                ),
                s.stt_shadow_timeout_s,
            )
        except TimeoutError:
            row.scribe_status = "timeout"
            return
        except Exception:  # noqa: BLE001 — stored as status, never raised
            row.scribe_status = "error"
            return
        finally:
            row.scribe_ms = int((time.monotonic() - started) * 1000)
        if result is None:  # Scribe answered with a non-200 status
            row.scribe_status = "error"
            return
        self._fill(row, result.text, result.language, row.scribe_ms)

    @staticmethod
    def _fill(row, text: str, language: str | None, ms: int | None) -> None:
        row.scribe_text = text
        row.scribe_language = language
        row.scribe_ms = ms
        row.scribe_empty = not text.strip()
        row.scribe_status = "empty" if row.scribe_empty else "ok"

    async def _take_credits(self, credits: int, s: Settings) -> bool:
        """Count ``credits`` against today's shadow cap; False = cap reached."""
        today = self._now().date()
        key = {"subject_id": _SUBJECT, "usage_date": today, "metric": _metric(today)}
        async with self._sessionmaker() as db:
            spent = (
                await db.execute(select(UsageCounter.amount).filter_by(**key))
            ).scalar_one_or_none() or 0
            if spent + credits > s.stt_shadow_daily_credits:
                return False
            stmt = pg_insert(UsageCounter).values(**key, amount=credits)
            await db.execute(
                stmt.on_conflict_do_update(
                    index_elements=["subject_id", "usage_date", "metric"],
                    set_={"amount": UsageCounter.amount + credits},
                )
            )
            await db.commit()
        return True

    async def cleanup(self) -> int:
        """Null both texts on rows past the retention days; verdicts stay."""
        days = self._settings().stt_shadow_text_retention_days
        cutoff = self._now() - timedelta(days=days)
        async with self._sessionmaker() as db:
            result = await db.execute(
                update(SttShadowPair)
                .where(
                    SttShadowPair.created_at < cutoff,
                    (SttShadowPair.openai_text.is_not(None))
                    | (SttShadowPair.scribe_text.is_not(None)),
                )
                .values(openai_text=None, scribe_text=None)
            )
            await db.commit()
        return result.rowcount or 0
