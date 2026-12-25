"""The personal-data trail for the GDPR export (Art. 15/20, #193 — beta hardening).

Reads what ``erase_account`` / ``erase_anonymous`` remove or unlink — in-app
feedback, analytics events, custom pack orders, daily challenge plays and shared
quizzes with their results — for every subject id the
person used (the account plus its linked anonymous ids, or just the anon). Sign-in
does not re-key these rows, so pre-sign-in data only shows up under the anon ids.

Binary attachments (screenshot, dictation audio) are never embedded: each one is
listed by kind and content type under its feedback entry, which carries the id
and timestamp. Pack orders live in quiz-pack-api's tables in the same Postgres
and are read with Core ``text()``, the same path the erasure uses, so quiz-agent
never imports pack-api models. Rows are returned as dicts shaped like the export
response records.
"""

from __future__ import annotations

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import (
    AnalyticsEvent,
    DailyChallengeAnswer,
    DailyChallengePlay,
    Feedback,
    PlayerRecap,
    QuestionReport,
    SharedQuiz,
    SharedQuizResult,
    SttShadowPair,
    VoiceSample,
)


async def export_trail(session: AsyncSession, subject_ids: list[str]) -> dict:
    return {
        "feedback": await _feedback(session, subject_ids),
        "analytics_events": await _analytics_events(session, subject_ids),
        "pack_orders": await _pack_orders(session, subject_ids),
        "voice_samples": await _voice_samples(session, subject_ids),
        "answer_recognition_pairs": await _stt_shadow_pairs(session, subject_ids),
        "daily_challenges": await _daily_challenges(session, subject_ids),
        "player_recaps": await _player_recaps(session, subject_ids),
        "shared_quizzes": await _shared_quizzes(session, subject_ids),
        "shared_quiz_results": await _shared_quiz_results(session, subject_ids),
        "question_reports": await _question_reports(session, subject_ids),
    }


async def _question_reports(
    session: AsyncSession, subject_ids: list[str]
) -> list[dict]:
    """#255 problems the person reported, with their own words and answer."""
    rows = (
        (
            await session.execute(
                select(QuestionReport)
                .where(QuestionReport.subject_id.in_(subject_ids))
                .order_by(QuestionReport.created_at)
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "question_id": r.question_id,
            "session_id": r.session_id,
            "reasons": r.reasons,
            "text": r.text,
            "screen": r.screen,
            "player_answer": r.player_answer,
            "verdict": r.verdict,
            "created_at": r.created_at,
            "updated_at": r.updated_at,
        }
        for r in rows
    ]


async def _shared_quizzes(session: AsyncSession, subject_ids: list[str]) -> list[dict]:
    """#232 quizzes the person sent by link, with their own result. Friends'
    results on them are the friends' data and stay out."""
    rows = (
        (
            await session.execute(
                select(SharedQuiz)
                .where(SharedQuiz.sender_subject_id.in_(subject_ids))
                .order_by(SharedQuiz.created_at)
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "token": r.token,
            "kind": r.kind,
            "language": r.language,
            "title": r.title,
            "question_count": len(r.question_ids),
            "created_at": r.created_at,
            "display_name": r.sender_name,
            "score": r.sender_score,
            "total": r.sender_total,
        }
        for r in rows
    ]


async def _shared_quiz_results(
    session: AsyncSession, subject_ids: list[str]
) -> list[dict]:
    """#232 the person's own plays of quizzes friends sent them."""
    rows = (
        await session.execute(
            select(SharedQuizResult, SharedQuiz.kind, SharedQuiz.language)
            .join(SharedQuiz, SharedQuizResult.shared_quiz_id == SharedQuiz.id)
            .where(SharedQuizResult.subject_id.in_(subject_ids))
            .order_by(SharedQuizResult.started_at)
        )
    ).all()
    return [
        {
            "kind": kind,
            "language": language,
            "display_name": r.display_name,
            "score": r.score,
            "total": r.total,
            "started_at": r.started_at,
            "finished_at": r.finished_at,
        }
        for r, kind, language in rows
    ]


async def _player_recaps(session: AsyncSession, subject_ids: list[str]) -> list[dict]:
    """#213.3 stored recap snapshots (their payload is derived from the events)."""
    rows = (
        (
            await session.execute(
                select(PlayerRecap)
                .where(PlayerRecap.subject_id.in_(subject_ids))
                .order_by(PlayerRecap.created_at)
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "kind": r.kind,
            "period_start": r.period_start,
            "created_at": r.created_at,
            "seen_at": r.seen_at,
            "schema_version": r.schema_version,
            "payload": r.payload,
        }
        for r in rows
    ]


async def _daily_challenges(
    session: AsyncSession, subject_ids: list[str]
) -> list[dict]:
    """#205: each play with its graded verdicts (no answer text is stored)."""
    plays = (
        (
            await session.execute(
                select(DailyChallengePlay)
                .where(DailyChallengePlay.subject_id.in_(subject_ids))
                .order_by(DailyChallengePlay.started_at)
            )
        )
        .scalars()
        .all()
    )
    out = []
    for p in plays:
        answers = (
            (
                await session.execute(
                    select(DailyChallengeAnswer)
                    .where(DailyChallengeAnswer.play_id == p.id)
                    .order_by(DailyChallengeAnswer.answered_at)
                )
            )
            .scalars()
            .all()
        )
        out.append(
            {
                "challenge_date": p.challenge_date,
                "language": p.language,
                "started_at": p.started_at,
                "finished_at": p.finished_at,
                "score": p.score,
                "answers": [
                    {
                        "question_id": a.question_id,
                        "result": a.result,
                        "answered_at": a.answered_at,
                    }
                    for a in answers
                ],
            }
        )
    return out


async def _voice_samples(session: AsyncSession, subject_ids: list[str]) -> list[dict]:
    """#197 car answer recordings: metadata + sidecar (incl. what was heard);
    the audio is listed, not embedded — it sits in private storage."""
    rows = (
        (
            await session.execute(
                select(VoiceSample)
                .where(VoiceSample.user_id.in_(subject_ids))
                .order_by(VoiceSample.created_at)
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": r.id,
            "created_at": r.created_at,
            "session_id": r.session_id,
            "question_id": r.question_id,
            "language": r.language,
            "sidecar": r.sidecar,
            "label": r.label,
            "audio": {"content_type": "audio/wav", "bytes": r.audio_bytes},
        }
        for r in rows
    ]


async def _stt_shadow_pairs(
    session: AsyncSession, subject_ids: list[str]
) -> list[dict]:
    """Beta shadow comparison (2026-12-10): each spoken answer as OpenAI and
    ElevenLabs heard it (texts kept 30 days), with verdicts and timings."""
    rows = (
        (
            await session.execute(
                select(SttShadowPair)
                .where(SttShadowPair.user_id.in_(subject_ids))
                .order_by(SttShadowPair.created_at)
            )
        )
        .scalars()
        .all()
    )
    keep = ("id", "created_at", "session_id", "question_id", "language")
    keep += ("openai_text", "openai_correct", "scribe_model", "scribe_status")
    keep += ("scribe_text", "scribe_correct")
    return [{k: getattr(r, k) for k in keep} for r in rows]


async def _feedback(session: AsyncSession, subject_ids: list[str]) -> list[dict]:
    rows = (
        await session.execute(
            select(
                Feedback.id,
                Feedback.created_at,
                Feedback.message,
                Feedback.metadata_,
                Feedback.app_version,
                Feedback.logs,
                Feedback.screenshot.is_not(None).label("has_screenshot"),
                Feedback.screenshot_content_type,
                Feedback.audio.is_not(None).label("has_audio"),
                Feedback.audio_content_type,
            )
            .where(Feedback.user_id.in_(subject_ids))
            .order_by(Feedback.created_at)
        )
    ).all()
    return [
        {
            "id": r.id,
            "created_at": r.created_at,
            "message": r.message,
            "metadata": r.metadata_,
            "app_version": r.app_version,
            "logs": r.logs,
            "attachments": [
                {"kind": kind, "content_type": content_type}
                for kind, present, content_type in (
                    ("screenshot", r.has_screenshot, r.screenshot_content_type),
                    ("audio", r.has_audio, r.audio_content_type),
                )
                if present
            ],
        }
        for r in rows
    ]


async def _analytics_events(
    session: AsyncSession, subject_ids: list[str]
) -> list[dict]:
    rows = (
        (
            await session.execute(
                select(AnalyticsEvent)
                .where(AnalyticsEvent.subject_id.in_(subject_ids))
                .order_by(AnalyticsEvent.occurred_at)
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "name": e.name,
            "occurred_at": e.occurred_at,
            "session_id": e.session_id,
            "source": e.source,
            "app_version": e.app_version,
            "properties": e.properties,
        }
        for e in rows
    ]


async def _pack_orders(session: AsyncSession, subject_ids: list[str]) -> list[dict]:
    orders: list[dict] = []
    for subject_id in subject_ids:
        rows = await session.execute(
            text(
                "SELECT id, created_at, product_id, prompt, category, theme, "
                "language, target_count, status, delivered_at, pack_id "
                "FROM generation_orders WHERE user_id = :uid"
            ),
            {"uid": subject_id},
        )
        orders.extend(dict(r._mapping) for r in rows)
    return sorted(orders, key=lambda o: o["created_at"])
