"""Text-to-Speech and audio feedback endpoints."""

import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response

from ..deps import (
    SynthesizeTTSRequest,
    get_session_manager,
    get_tts_service,
    get_usage_tracker,
    get_question_retriever,
    get_translation_service,
    require_auth_or_grace,
)
from ...serializers import session_translation, translated_question_payload
from ..session_auth import require_session_ownership
from ...auth.identity import AuthSubject
from ...session.manager import SessionBusy, SessionConflict, SessionManager
from ...retrieval.question_retriever import QuestionRetriever
from ...tts.number_normalization import normalize_numbers_for_tts
from ...emoji.library import spoken_pictures
from ...sounds.library import speech_with_clip
from ...tts.spoken_text import spoken_question_text
from ...config import get_settings
from ...tts.service import TTSBilling, TTSBudgetExceeded, TTSService
from ...usage.tracker import UsageTracker
from ...rate_limit import limiter

logger = logging.getLogger(__name__)
router = APIRouter()


async def synthesize_metered(
    tts_service: TTSService,
    usage_tracker: Optional[UsageTracker],
    subject_id: Optional[str],
    text: str,
    language: Optional[str] = None,
    voice: Optional[str] = None,
) -> bytes:
    """Client-chosen text to speech under the per-user daily budget (#193.13).

    Shared by ``POST /tts/synthesize`` and the answer read-back that
    ``/voice/submit`` synthesizes itself (#208.3): same text normalisation,
    voice and cache key, so either one's audio is the other's cache hit.
    """
    budget = get_settings().tts_synthesize_daily_char_budget
    metered = bool(budget and usage_tracker and subject_id)
    billing = TTSBilling()
    if metered:
        used = await usage_tracker.tts_chars_today(subject_id)
        billing.allow_primary = used < budget
    if language:
        text = normalize_numbers_for_tts(text, language)
    audio_data = await tts_service.synthesize(
        text=text, voice=voice, use_cache=True, billing=billing, language=language
    )
    if metered and billing.billed_chars:
        await usage_tracker.add_tts_chars(subject_id, billing.billed_chars)
    return audio_data


@router.post("/tts/synthesize")
@limiter.limit("60/minute")
async def synthesize_tts(
    request: Request,
    body: SynthesizeTTSRequest,
    tts_service: TTSService = Depends(get_tts_service),
    subject: AuthSubject = Depends(require_auth_or_grace),
    usage_tracker: Optional[UsageTracker] = Depends(get_usage_tracker),
):
    """Generate speech audio from text (generic TTS).

    #193.13: client text goes to a metered provider, so each user has a daily
    character budget for the billed primary. Over it, the free-to-us fallback
    speaks instead (cache hits cost nothing and are never counted).
    """
    try:
        audio_data = await synthesize_metered(
            tts_service,
            usage_tracker,
            subject.subject_id,
            body.text,
            language=body.language,
            voice=body.voice,
        )
        return Response(
            content=audio_data,
            media_type=f"audio/{body.format}",
            headers={
                "Content-Disposition": f'attachment; filename="speech.{body.format}"'
            },
        )
    except TTSBudgetExceeded:
        logger.warning(
            "TTS daily budget exhausted, no fallback: %s", subject.subject_id
        )
        raise HTTPException(
            status_code=429,
            detail="Daily TTS budget reached",
            headers={"Retry-After": "3600"},
        )
    except ValueError as e:
        # Constructed validation text ("Text cannot be empty") — client-safe.
        logger.warning("TTS synthesis rejected: %s", e)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("TTS synthesis failed: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="TTS synthesis failed")


async def _remember_question_text(
    session_manager: SessionManager, served, question_text, translation_record
) -> None:
    """Best-effort: keep the resolved text on the session so the next read
    reuses it. Never delays or fails the audio: when a submit holds the
    session (any machine) or it moved on, the write is skipped; writing the
    copy read before the await would undo that submit's advance (#207.20)."""
    try:
        async with session_manager.session_lock(served.session_id, wait=False):
            fresh = await session_manager.get_session(served.session_id)
            if (
                fresh is None
                or fresh.current_question_id != served.current_question_id
                or fresh.current_question_text
            ):
                return
            fresh.current_question_text = question_text
            fresh.current_question_translation = translation_record
            await session_manager.update_session(fresh)
    except (SessionBusy, SessionConflict):
        logger.info("Question text not cached on busy session %s", served.session_id)


async def question_audio_response(
    session,
    session_manager: SessionManager,
    tts_service: TTSService,
    question_retriever: QuestionRetriever,
    translation_service,
) -> Response:
    """The current question read aloud (cached). Callers authorize first:
    the solo route by session owner, the room route (#230.1) by membership."""
    if not session.current_question_id:
        raise HTTPException(status_code=400, detail="No active question in session")

    try:
        translation_record = session_translation(session, session.current_question_id)
        possible_answers = None
        if session.current_question_text and translation_record:
            question_text = session.current_question_text
            possible_answers = translation_record.get("possible_answers")
        else:
            current_question = await question_retriever.get(session.current_question_id)
            if not current_question:
                raise HTTPException(
                    status_code=404, detail="Current question not found"
                )

            if session.current_question_text:
                # English session (no translation record): stem cached, MCQ
                # options read from the source question.
                question_text = session.current_question_text
                possible_answers = current_question.possible_answers
            else:
                translated_dict, translation_record = await translated_question_payload(
                    current_question,
                    session.language,
                    translation_service,
                    session_id=session.session_id,
                    question_store=question_retriever,
                    build_channel=session.build_channel,
                )
                question_text = translated_dict["question"]
                possible_answers = translated_dict.get("possible_answers")

                session.current_question_text = question_text
                session.current_question_translation = translation_record
                await _remember_question_text(
                    session_manager, session, question_text, translation_record
                )

        # MCQ options are part of the spoken audio (founder 2026-08-03) but
        # never of the cached display text.
        speech_text = spoken_question_text(question_text, possible_answers, session)

        # #269: the voice names an emoji puzzle's pictures first, so it can be
        # played without looking. The text on screen stays just the question.
        if session.include_emoji:
            asked = await question_retriever.get(session.current_question_id)
            if asked and (pictures := spoken_pictures(asked.media_url)):
                speech_text = f"{pictures} {speech_text}"

        # Founder bug 2026-07-12: tts-1 reads embedded digits with English
        # pronunciation in Slovak text — spell them out for the TTS input only
        # (the cached display text keeps its numerals).
        tts_text = normalize_numbers_for_tts(speech_text, session.language)

        audio_data = await tts_service.synthesize_question(
            question_text=tts_text, language=session.language
        )

        if session.include_sounds:
            asked = await question_retriever.get(session.current_question_id)
            if asked and asked.type == "audio":
                audio_data = await speech_with_clip(audio_data, asked.media_url)

        return Response(
            content=audio_data,
            media_type="audio/opus",
            headers={
                "Content-Disposition": 'attachment; filename="question.opus"',
                "Cache-Control": "public, max-age=3600",
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "Audio generation failed for session %s: %s",
            session.session_id,
            e,
            exc_info=True,
        )
        raise HTTPException(status_code=500, detail="Audio generation failed")


@router.get("/sessions/{session_id}/question/audio")
@limiter.limit("60/minute")
async def get_question_audio(
    request: Request,
    session_id: str,
    session_manager: SessionManager = Depends(get_session_manager),
    tts_service: TTSService = Depends(get_tts_service),
    question_retriever: QuestionRetriever = Depends(get_question_retriever),
    translation_service=Depends(get_translation_service),
    subject: AuthSubject = Depends(require_auth_or_grace),
):
    """Get audio for current question in session (cached)."""
    session = await session_manager.get_session(session_id)
    # #144: this audio IS the question read aloud, so it leaks exactly what
    # /sessions/{id}/question leaks — same owner gate.
    require_session_ownership(session, subject, session_id=session_id)

    return await question_audio_response(
        session, session_manager, tts_service, question_retriever, translation_service
    )


@router.get("/tts/feedback/{result}")
async def get_feedback_audio(
    result: str,
    tts_service: TTSService = Depends(get_tts_service),
    variant: Optional[int] = None,
):
    """Get pre-cached feedback audio (instant response)."""
    valid_results = [
        "correct",
        "incorrect",
        "partially_correct",
        "partially_incorrect",
        "skipped",
    ]
    if result not in valid_results:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid result. Must be one of: {', '.join(valid_results)}",
        )

    try:
        audio_data = await tts_service.get_feedback_audio(result, variant)
        if not audio_data:
            raise HTTPException(
                status_code=404,
                detail=f"Feedback audio not found for result '{result}'.",
            )

        return Response(
            content=audio_data,
            media_type="audio/opus",
            headers={
                "Content-Disposition": f'attachment; filename="feedback_{result}.opus"',
                "Cache-Control": "public, max-age=86400",
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "Failed to retrieve feedback audio for '%s': %s", result, e, exc_info=True
        )
        raise HTTPException(status_code=500, detail="Failed to retrieve feedback audio")


@router.get("/sessions/{session_id}/feedback/{result}/audio")
async def get_session_feedback_audio(
    session_id: str,
    result: str,
    session_manager: SessionManager = Depends(get_session_manager),
    tts_service: TTSService = Depends(get_tts_service),
    translation_service=Depends(get_translation_service),
    subject: AuthSubject = Depends(require_auth_or_grace),
):
    """Get feedback audio in session's language."""
    session = await session_manager.get_session(session_id)
    require_session_ownership(session, subject, session_id=session_id)  # #144

    valid_results = [
        "correct",
        "incorrect",
        "partially_correct",
        "partially_incorrect",
        "skipped",
    ]
    if result not in valid_results:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid result. Must be one of: {', '.join(valid_results)}",
        )

    try:
        from ...translation import get_feedback_message

        feedback_text = get_feedback_message(result, session.language)
        audio_data = await tts_service.synthesize(
            feedback_text, use_cache=True, language=session.language
        )

        return Response(
            content=audio_data,
            media_type="audio/opus",
            headers={
                "Content-Disposition": f'attachment; filename="feedback_{result}_{session.language}.opus"',
                "Cache-Control": "public, max-age=3600",
            },
        )
    except Exception as e:
        logger.error(
            "Failed to generate feedback audio for session %s: %s",
            session_id,
            e,
            exc_info=True,
        )
        raise HTTPException(status_code=500, detail="Failed to generate feedback audio")
