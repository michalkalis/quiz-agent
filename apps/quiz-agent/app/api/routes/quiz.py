"""Quiz game flow endpoints: start, submit input, get question, rate."""

import logging
from fastapi import APIRouter, Depends, HTTPException, Request

from ..deps import (
    StartQuizRequest,
    SubmitInputRequest,
    InputResponse,
    CurrentQuestionResponse,
    RateQuestionRequest,
    FlagQuestionRequest,
    get_session_manager,
    get_question_retriever,
    get_usage_tracker,
    get_usage_caps,
    get_feedback_service,
    get_quiz_flow,
    get_analytics,
    get_asked_history,
    get_translation_service,
    get_tts_service,
    require_auth_or_grace,
    session_to_response,
    question_to_dict,
    flow_to_response,
)
from ..session_auth import require_session_ownership
from ..submit_errors import phase_guard_error, retry_answer_error, submit_http_error
from ...analytics.session_kind import game_kind, session_build_channel
from ...auth.identity import AuthSubject
from ...review_badge import apply_review_badge
from ...serializers import (
    apply_question_translation,
    session_translation,
    translated_question_payload,
)
from ...session.manager import SessionManager
from ...retrieval.question_retriever import QuestionRetriever
from ...rating.feedback import FeedbackService
from ...usage import voice_only as voice_only_model
from ...usage.tracker import UsageTracker
from ...usage.ai_grading_cap import bind_ai_grading
from ...usage.caps import UsageCaps, answer_attempts
from ...config import get_settings
from ...extra_categories import exhausted_error, only_extra
from ...family.rounds import start_family_round
from ...tts.service import TTSService
from ...quiz.flow import QuizFlowService, prefetch_question_audio
from ...quiz.resubmission import reanswers_finished_session
from ...tts.spoken_text import spoken_question_text
from ...asked_history import server_exclusions
from ...rate_limit import limiter
from ...rooms.rounds import open_round
from quiz_shared.models.phase import SessionPhase
from quiz_shared.models.submit import AudioInfo

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/sessions/{session_id}/start", response_model=InputResponse)
@limiter.limit("10/minute")
async def start_quiz(
    request: Request,
    session_id: str,
    body: StartQuizRequest,
    session_manager: SessionManager = Depends(get_session_manager),
    question_retriever: QuestionRetriever = Depends(get_question_retriever),
    usage_tracker: UsageTracker = Depends(get_usage_tracker),
    translation_service=Depends(get_translation_service),
    tts_service: TTSService = Depends(get_tts_service),
    audio: bool = False,
    subject: AuthSubject = Depends(require_auth_or_grace),
):
    """Start the quiz and get first question."""
    # Resolved here rather than as a Depends param: several tests call this
    # route function directly and pass only the params they care about.
    analytics = get_analytics(request)
    asked_history = get_asked_history(request)
    # Serialized like the submit routes: two overlapping /start calls would
    # both see IDLE and the later write would replace the question the
    # first client is showing. The second now waits and gets the normal
    # "already started" answer (#207.20, any machine).
    async with session_manager.session_lock(session_id):
        try:
            session = await session_manager.get_session(session_id)
            # #144: the session id alone is not a credential — the bearer's subject
            # must own this session (404, never 403; see require_session_ownership).
            require_session_ownership(session, subject, session_id=session_id)

            if session.phase != SessionPhase.IDLE:
                raise HTTPException(status_code=400, detail="Quiz already started")

            # Check usage limit (freemium). #95: custom-pack sessions are paid,
            # curated content — they bypass the free monthly quota entirely, and so
            # does the daily challenge (#205). #256 task 256.5b: a build on the
            # voice-only model has no question limit. #256 task 256.5c: nor
            # does a game together whose host is on it (only the session
            # owner, the host, starts a room: checked above).
            voice_only = await voice_only_model.applies(
                usage_tracker, session, room_host=True
            )
            if (
                usage_tracker
                and session.user_id
                and not session.is_quota_exempt
                and not voice_only
            ):
                allowed, remaining, resets_at = await usage_tracker.check_limit(
                    session.user_id
                )
                if not allowed:
                    usage = await usage_tracker.get_usage(session.user_id)
                    analytics.emit(
                        "quota_hit",
                        subject_id=session.user_id,
                        session_id=session_id,
                        properties={
                            "stage": "start",
                            "questions_used": usage["questions_used"],
                            "questions_limit": usage["questions_limit"],
                            "plan": usage["plan"],
                        },
                    )
                    raise HTTPException(
                        status_code=429,
                        detail={
                            "error": "quota_limit_reached",
                            "questions_used": usage["questions_used"],
                            "questions_limit": usage["questions_limit"],
                            "resets_at": usage["resets_at"],
                            # Trubbo Plus is the only plan: a subscriber at the wall
                            # has nothing to upgrade to (packs are the way on).
                            "upgrade_available": usage["plan"] == "free",
                        },
                    )

            client_excluded_ids = body.excluded_question_ids or []
            # #256: what the server remembers serving to this player (and, in a
            # game together, every guest) is a soft preference on top of the
            # phone's list: the retriever drops it when it would leave nothing.
            session.server_excluded_ids = await server_exclusions(
                asked_history, session
            )
            logger.debug("Client excluded %d questions", len(client_excluded_ids))
            # Persist on the session so every subsequent question (voice.py's
            # get_next_question has no client history of its own) keeps excluding
            # cross-session history, not just the first one.
            session.client_excluded_ids = client_excluded_ids

            # Phase transition is deferred to just before update_session() — if
            # question retrieval below fails, the stored session stays in IDLE
            # so the user can retry /start. (Mutating here would be lost since
            # get_session() returns a deep copy.)
            session.asked_question_ids = []

            # #236: a family round is picked in full here and then played as a
            # fixed list; an empty pool is its only 409 (family_topic_empty).
            repeats = None
            if session.age_band:
                repeats = await start_family_round(
                    question_retriever, session, client_excluded_ids
                )

            # Get first question
            logger.debug(
                "Getting next question for session %s, difficulty: %s",
                session_id,
                session.current_difficulty,
            )
            try:
                # #151: awaited end to end (pgvector + embedding), so concurrent
                # /start calls overlap instead of serializing on one bridge thread.
                question = await question_retriever.get_next_question(
                    session,
                    client_excluded_ids=client_excluded_ids,
                )
            except Exception as e:
                logger.error("Exception in get_next_question: %s", e, exc_info=True)
                raise HTTPException(
                    status_code=500, detail="Failed to retrieve question"
                )

            if (
                not question
                and session.pack_id
                and await question_retriever.pack_is_generating(session.pack_id)
            ):
                # #182: the pack exists but every persisted question is already in
                # the client's history (a second run on a still-filling pack).
                # Park the session; the client polls /next-question.
                session.current_question_id = None
                session.transition(
                    to=SessionPhase.ASKING, caller="routes.start_quiz:awaiting"
                )
                await session_manager.update_session(session)
                return InputResponse(
                    success=True,
                    message="Next question is being prepared",
                    session=session_to_response(session),
                    current_question=None,
                    feedback_received=[],
                    awaiting_question=True,
                )

            if not question and session.pack_id:
                # #200: a closed pack whose every question is already in the
                # client's history (the player has heard the whole pack across
                # shorter sets). An expected end state, not a server fault — the
                # corpus diagnostics below would count the shared library and
                # answer a misleading 500. Coded like the other client-recognisable
                # errors ({"code": …}); a build that does not know the code still
                # gets a plain non-retryable 4xx.
                logger.info(
                    "Pack %s has no unplayed questions for session %s",
                    session.pack_id,
                    session_id,
                )
                raise HTTPException(
                    status_code=409,
                    detail={
                        "code": "pack_exhausted",
                        "message": "Every question in this pack has been played",
                        "pack_id": session.pack_id,
                    },
                )

            if not question and only_extra(session.preferred_categories):
                # #242: an extra category the player has played through ends
                # here, never in the history-reset offer below (the player did
                # not run out of the library, only of this category).
                raise exhausted_error()

            if not question:
                logger.error(
                    "get_next_question returned None for session %s", session_id
                )
                total_count = await question_retriever.count(
                    filters={"review_status": "approved"}
                )
                client_seen_count = len(client_excluded_ids)

                if total_count > 0 and client_seen_count >= total_count * 0.8:
                    raise HTTPException(
                        status_code=409,
                        detail={
                            "message": "You've seen most available questions",
                            "total_questions": total_count,
                            "questions_seen": client_seen_count,
                            "suggestion": "reset_history",
                        },
                    )

                if total_count == 0:
                    error_detail = (
                        "The question database is empty. "
                        "Please generate or import questions first."
                    )
                else:
                    filter_lines = [
                        f"- Difficulty: {session.current_difficulty}",
                        "- Type: text",
                        "- Review status: approved",
                    ]
                    if session.language and session.language != "en":
                        filter_lines.append(
                            f"- Language-dependent: excluded (session language: {session.language})"
                        )
                    if session.preferred_categories:
                        filter_lines.append(
                            f"- Categories: {session.preferred_categories}"
                        )
                    error_detail = (
                        f"No questions match the criteria. "
                        f"Database has {total_count} approved questions, but none match:\n"
                        + "\n".join(filter_lines)
                    )
                raise HTTPException(status_code=500, detail=error_detail)

            session.current_question_id = question.id
            session.asked_question_ids.append(question.id)

            if usage_tracker and session.user_id and not session.is_quota_exempt:
                if voice_only:
                    await usage_tracker.count_question(session.user_id)
                else:
                    await usage_tracker.record_question(session.user_id)
            if asked_history:
                await asked_history.record(session, question.id)

            (
                translated_question_dict,
                translation_record,
            ) = await translated_question_payload(
                question,
                session.language,
                translation_service,
                session_id=session_id,
                question_store=question_retriever,
                build_channel=session.build_channel,
            )
            session.current_question_text = translated_question_dict["question"]
            session.current_question_translation = translation_record
            open_round(session, translated_question_dict)  # #212.2: rooms only
            session.transition(to=SessionPhase.ASKING, caller="routes.start_quiz")
            await session_manager.update_session(session)
            analytics.emit(
                "quiz_started",
                subject_id=session.user_id,
                session_id=session_id,
                properties={
                    "category": session.category,
                    "language": session.language,
                    "difficulty": session.current_difficulty,
                    "mode": session.mode,
                    "is_pack": bool(session.pack_id),
                    "max_questions": session.max_questions,
                    "age_band": session.age_band,
                    "repeats": repeats,
                    "game_kind": game_kind(session),
                    "build_channel": session_build_channel(session),
                },
            )
            if session.room_game is not None:
                # #240.9: a game together started (players incl. the host).
                analytics.emit(
                    "room_started",
                    subject_id=session.user_id,
                    session_id=session_id,
                    properties={
                        "room_id": session.room_code,
                        "players": len(session.participants),
                        "rematch": session.room_game.rematch,
                        **({"age_band": session.age_band} if session.age_band else {}),
                    },
                )

            audio_info = None
            if audio:
                audio_info = AudioInfo(
                    question_url=f"/api/v1/sessions/{session_id}/question/audio",
                )
                # Warm TTS cache while iOS is still rendering the question UI.
                # Best-effort: if iOS requests audio before this finishes, both calls
                # run in parallel and the second wins (cache write is idempotent).
                prefetch_question_audio(
                    tts_service,
                    spoken_question_text(
                        translated_question_dict["question"],
                        translated_question_dict.get("possible_answers"),
                        session,
                        translated_question_dict.get("media_url"),
                    ),
                    session.language,
                )

            return InputResponse(
                success=True,
                message="Quiz started",
                session=session_to_response(session),
                current_question=translated_question_dict,
                feedback_received=[],
                audio=audio_info,
                repeats=repeats,
            )
        except HTTPException:
            raise
        except Exception as e:
            logger.error("Unexpected exception in start_quiz: %s", e, exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to start quiz")


@router.post("/sessions/{session_id}/input", response_model=InputResponse)
@limiter.limit("30/minute")
async def submit_input(
    request: Request,
    session_id: str,
    body: SubmitInputRequest,
    session_manager: SessionManager = Depends(get_session_manager),
    quiz_flow: QuizFlowService = Depends(get_quiz_flow),
    audio: bool = False,
    subject: AuthSubject = Depends(require_auth_or_grace),
    usage_caps: UsageCaps = Depends(get_usage_caps),
):
    """Submit user input (AI-powered natural language parsing)."""
    # The whole read→process→write is serialized per session: the flow mutates a
    # deep copy across several awaits and writes it back wholesale, so overlapping
    # submits would lose one another's advance (see SessionManager.session_lock).
    async with session_manager.session_lock(session_id):
        session = await session_manager.get_session(session_id)
        require_session_ownership(session, subject, session_id=session_id)  # #144

        if session.phase not in (
            SessionPhase.ASKING,
            SessionPhase.AWAITING_ANSWER,
        ) and not reanswers_finished_session(session, body.question_id, body.input):
            raise phase_guard_error(session)
        if session.pack_id and session.current_question_id is None:
            # #182: parked between questions while the pack fills — there is
            # nothing to grade; the client should be polling /next-question.
            raise HTTPException(status_code=409, detail="Waiting for the next question")

        try:
            # #207.13: an id the session cannot grade is refused (409) before it
            # can open a counter row; then the per-question daily cap, before
            # the paid parse/judge calls.
            quiz_flow.classify_submission(session, body.question_id)
            await usage_caps.consume(
                subject.subject_id or session.user_id,
                answer_attempts(body.question_id or session.current_question_id),
                1,
                get_settings().daily_cap_answer_attempts,
            )
            bind_ai_grading(usage_caps, subject.subject_id or session.user_id)
            flow_result = await quiz_flow.process_answer(
                session=session,
                answer_text=body.input,
                participant_id=body.participant_id,
                include_audio=audio,
                submitted_question_id=body.question_id,
                route="text",
            )
        except Exception as e:
            # #148: one mapping for both submit routes — the same flow condition
            # must yield the same status, Sentry behaviour and retryability on
            # /input and /voice/submit.
            raise submit_http_error(
                e,
                session_id=session_id,
                fallback_detail="Failed to process your answer",
                session=session,
            ) from e

        # Ghost-question guard (#66): a non-answer intent leaves the session
        # untouched (no current_question_id advance, no question recorded). Surface
        # it as a 400 instead of silently returning an empty response.
        if flow_result.evaluation is None:
            raise retry_answer_error(
                session,
                "no_answer",
                "Could not understand your answer. Please try again.",
            )

        if flow_result.usage_limit_error:
            raise HTTPException(status_code=429, detail=flow_result.usage_limit_error)

        return flow_to_response(flow_result, session)


@router.get("/sessions/{session_id}/question", response_model=CurrentQuestionResponse)
async def get_current_question(
    session_id: str,
    session_manager: SessionManager = Depends(get_session_manager),
    question_retriever: QuestionRetriever = Depends(get_question_retriever),
    translation_service=Depends(get_translation_service),
    subject: AuthSubject = Depends(require_auth_or_grace),
):
    """Get current question without submitting input."""
    session = await session_manager.get_session(session_id)
    require_session_ownership(session, subject, session_id=session_id)  # #144

    if not session.current_question_id:
        raise HTTPException(status_code=400, detail="No active question")

    translated_question = await _current_question_payload(
        session, question_retriever, translation_service
    )
    return {
        "question": translated_question,
        "progress": {
            "current": len(session.asked_question_ids),
            "total": session.max_questions,
        },
    }


async def _current_question_payload(session, question_retriever, translation_service):
    """The exact payload the player was served for `session.current_question_id`
    (shared by GET /question and the #182 /next-question idempotent replay)."""
    session_id = session.session_id
    question = await question_retriever.get(session.current_question_id)
    if not question:
        raise HTTPException(status_code=500, detail="Question not found")

    record = session_translation(session, question.id)
    if record:
        # Serve the exact payload the player was already shown — never re-resolve.
        translated_question = apply_question_translation(
            question_to_dict(question), record
        )
    elif session.current_question_text:
        # Pre-#132 session (or a fallback-to-English serve): stem only.
        question_dict = question_to_dict(question)
        question_dict["question"] = session.current_question_text
        translated_question = question_dict
    else:
        translated_question, record = await translated_question_payload(
            question,
            session.language,
            translation_service,
            session_id=session_id,
            question_store=question_retriever,
            build_channel=session.build_channel,
        )

    # #176: the same badge the question was served with. Idempotent, so the
    # branch that already stamped it inside the payload builder is unharmed.
    return apply_review_badge(
        translated_question,
        question,
        record,
        language=session.language,
        build_channel=session.build_channel,
    )


# #182: bounded server-side wait so a client polling for the next pack
# question makes one request per ~8 s instead of one per second.
NEXT_QUESTION_WAIT_SECONDS = 8.0


@router.post("/sessions/{session_id}/next-question", response_model=InputResponse)
@limiter.limit("30/minute")
async def next_question(
    request: Request,
    session_id: str,
    session_manager: SessionManager = Depends(get_session_manager),
    quiz_flow: QuizFlowService = Depends(get_quiz_flow),
    question_retriever: QuestionRetriever = Depends(get_question_retriever),
    translation_service=Depends(get_translation_service),
    audio: bool = False,
    subject: AuthSubject = Depends(require_auth_or_grace),
):
    """#182: fetch the next question of a custom pack that was still
    generating when the previous answer was graded (`awaiting_question`).

    Long-polls up to `NEXT_QUESTION_WAIT_SECONDS`. Returns the question
    (same shape as /start), `awaiting_question=true` again, or a finished
    session when the pack closed with nothing left. Idempotent: if a
    question is already active it is returned instead of skipped.
    """
    async with session_manager.session_lock(session_id):
        session = await session_manager.get_session(session_id)
        require_session_ownership(session, subject, session_id=session_id)  # #144

        if session.phase != SessionPhase.ASKING:
            raise HTTPException(status_code=400, detail="Not waiting for a question")

        if session.current_question_id:
            translated_question = await _current_question_payload(
                session, question_retriever, translation_service
            )
            return InputResponse(
                success=True,
                message="Question already active",
                session=session_to_response(session),
                current_question=translated_question,
                feedback_received=[],
                audio=(
                    AudioInfo(
                        question_url=f"/api/v1/sessions/{session_id}/question/audio"
                    )
                    if audio
                    else None
                ),
            )

        try:
            flow_result = await quiz_flow.resume_after_wait(
                session, include_audio=audio, wait_seconds=NEXT_QUESTION_WAIT_SECONDS
            )
        except Exception as e:
            raise submit_http_error(
                e,
                session_id=session_id,
                fallback_detail="Failed to fetch next question",
            ) from e
        return flow_to_response(flow_result, session)


@router.post("/sessions/{session_id}/rate")
async def rate_question(
    session_id: str,
    request: RateQuestionRequest,
    session_manager: SessionManager = Depends(get_session_manager),
    feedback_service: FeedbackService = Depends(get_feedback_service),
    subject: AuthSubject = Depends(require_auth_or_grace),
):
    """Rate the current or last question."""
    session = await session_manager.get_session(session_id)
    require_session_ownership(session, subject, session_id=session_id)  # #144

    if not session.current_question_id:
        raise HTTPException(status_code=400, detail="No question to rate")

    user_id = session.user_id
    if request.participant_id:
        for p in session.participants:
            if p.participant_id == request.participant_id:
                user_id = p.user_id or p.participant_id
                break

    user_id = user_id or "anonymous"

    success, message = await feedback_service.submit_rating(
        question_id=session.current_question_id,
        user_id=user_id,
        rating=request.rating,
        feedback_text=request.feedback_text,
        session_id=session_id,
    )

    if not success:
        raise HTTPException(status_code=500, detail=message)

    return {"success": True, "message": message}


@router.post("/sessions/{session_id}/flag")
@limiter.limit("10/minute")
async def flag_question(
    request: Request,
    session_id: str,
    body: FlagQuestionRequest,
    session_manager: SessionManager = Depends(get_session_manager),
    feedback_service: FeedbackService = Depends(get_feedback_service),
    subject: AuthSubject = Depends(require_auth_or_grace),
):
    """Flag the current question as potentially incorrect."""
    session = await session_manager.get_session(session_id)
    require_session_ownership(session, subject, session_id=session_id)  # #144

    if not session.current_question_id:
        raise HTTPException(status_code=400, detail="No question to flag")

    user_id = session.user_id
    if body.participant_id:
        for p in session.participants:
            if p.participant_id == body.participant_id:
                user_id = p.user_id or p.participant_id
                break

    user_id = user_id or "anonymous"

    success, message = await feedback_service.flag_question(
        question_id=session.current_question_id,
        user_id=user_id,
        reason=body.reason,
    )

    if not success:
        raise HTTPException(status_code=500, detail=message)

    return {"success": True, "message": message}
