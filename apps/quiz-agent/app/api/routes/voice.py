"""Voice transcription and submission endpoints."""

import asyncio
import base64
import json
import logging
import time
from difflib import SequenceMatcher
from typing import Optional
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)

from ..deps import (
    InputResponse,
    ReadBackAudio,
    get_auth_sessionmaker,
    get_session_manager,
    get_tts_service,
    get_usage_tracker,
    get_voice_transcriber,
    get_question_retriever,
    get_quiz_flow,
    get_usage_caps,
    flow_to_response,
    require_auth_or_grace,
)
from .tts import synthesize_metered
from ..session_auth import require_session_ownership
from ...serializers import session_translation
from ..submit_errors import phase_guard_error, retry_answer_error, submit_http_error
from ...auth.identity import AuthSubject
from ...client_capabilities import OPTION_LABELS, has_capability
from ...evaluation.mcq_matcher import (
    label_keyterms,
    label_scheme,
    match_option,
    option_labels,
)
from ...session.manager import SessionManager
from ...voice import stt_shadow
from ...voice.transcriber import VoiceTranscriber
from ...retrieval.question_retriever import QuestionRetriever
from ...quiz.errors import InvalidSubmission, QuestionUnavailable
from ...quiz.flow import QuizFlowService, elapsed_ms
from ...quiz.resubmission import reanswers_finished_session
from ...config import get_settings
from ...usage.ai_grading_cap import bind_ai_grading
from ...usage.voice_allowance import gate_voice_answer
from ...usage.caps import (
    STT_SECONDS,
    DailyCapExceeded,
    UsageCaps,
    answer_attempts,
    recording_seconds,
)
from ...rate_limit import limiter
from quiz_shared.utils.text_normalization import normalize_text
from quiz_shared.models.phase import SessionPhase
from quiz_shared.models.question import Question
from quiz_shared.sentry_privacy import user_text_log

logger = logging.getLogger(__name__)
router = APIRouter()

# #208.3: after grading, how long the response may wait for a read-back still
# being synthesized. Past it the field is left out and the synthesis carries
# on: the app's own /tts/synthesize request then joins it (same cache key).
READ_BACK_WAIT_S = 1.0


async def _await_read_back(task: "asyncio.Task[Optional[bytes]]") -> Optional[bytes]:
    try:
        return await asyncio.wait_for(asyncio.shield(task), READ_BACK_WAIT_S)
    except TimeoutError:
        logger.info(
            "Read-back not ready within %.1fs, left to the app", READ_BACK_WAIT_S
        )
        return None


def served_options(current_question, session) -> Optional[dict]:
    """The MCQ options exactly as this player heard them (None for open questions).

    Prefers the translated options when the stored translation is for THIS
    question and this session language.
    """
    options = getattr(current_question, "possible_answers", None)
    if not options:
        return None
    record = session_translation(session, current_question.id)
    if record and record.get("possible_answers"):
        options = record["possible_answers"]
    return dict(options)


def mcq_keyterms(current_question, session) -> list[str]:
    """Option texts and option labels to bias the recogniser toward, MCQ only.

    #184: in a noisy car the recogniser has to pick between four known strings,
    so handing it those strings is nearly free accuracy. #185 G adds the words
    the player says for the LABELS ("dva", "céčko") — the car test lost a spoken
    "C" entirely. For an open question there is no such set — feeding it the
    correct answer would bias the transcript toward the right word regardless
    of what the player said, which is cheating, so open questions get no
    keyterms at all.
    """
    options = served_options(current_question, session)
    if not options:
        return []
    if has_capability(session, OPTION_LABELS):
        labels = option_labels(options)
        ordinal = label_scheme(options) == "ordinals"
    else:
        # Builds before #185 show the key letters (A–D) whatever the options are.
        labels = {key: str(key).upper() for key in options}
        ordinal = False
    return [str(v) for v in options.values() if v] + label_keyterms(
        labels, session.language, ordinal
    )


REJECTED_MAX_ITEMS = 5
REJECTED_MAX_CHARS = 200


def parse_rejected_transcripts(raw: Optional[str]) -> set[str]:
    """Normalised transcripts the player already rejected for this question (#204.2).

    The field is optional (a 1.0 client never sends it), but a present-yet-
    malformed one is a client bug worth a typed 400 — before any STT is paid for.
    """
    if raw is None or not raw.strip():
        return set()
    try:
        items = json.loads(raw)
    except ValueError:
        items = None
    if (
        not isinstance(items, list)
        or len(items) > REJECTED_MAX_ITEMS
        or not all(isinstance(i, str) and len(i) <= REJECTED_MAX_CHARS for i in items)
    ):
        raise InvalidSubmission(
            "rejected_transcripts must be a JSON array of at most "
            f"{REJECTED_MAX_ITEMS} strings of at most {REJECTED_MAX_CHARS} characters"
        )
    return {n for n in (normalize_text(i) for i in items) if n}


# NOTE: a bare ``POST /voice/transcribe`` (transcribe-only, no session) used to
# live here. It was removed 2026-07-30 (#133 audit V6a): no client ever called it,
# yet it billed a Whisper transcription per request at 30/min on the same
# bearer-or-grace auth as the rest of the voice surface — spend with no product
# behind it. Transcription happens only as part of /voice/submit, where it is
# metered by the session it feeds.
@router.post("/voice/submit/{session_id}", response_model=InputResponse)
@limiter.limit("30/minute")
async def transcribe_and_submit(
    request: Request,
    session_id: str,
    session_manager: SessionManager = Depends(get_session_manager),
    voice_transcriber: VoiceTranscriber = Depends(get_voice_transcriber),
    question_retriever: QuestionRetriever = Depends(get_question_retriever),
    quiz_flow: QuizFlowService = Depends(get_quiz_flow),
    audio: UploadFile = File(..., description="Audio file with quiz answer"),
    participant_id: Optional[str] = None,
    question_id: Optional[str] = Query(
        default=None,
        description=(
            "The question this recording answers (#133). Send it on every submit: "
            "a retry of an already-graded submission is then replayed (or "
            "re-graded against that same question if the new transcript differs) "
            "instead of being scored against the next question and charging a "
            "second freemium question. An id the session cannot grade gets 409 "
            "`question_mismatch` before any transcription is paid for. Omit for "
            "the legacy behaviour."
        ),
    ),
    include_audio: bool = True,
    rejected_transcripts: Optional[str] = Form(
        default=None,
        description=(
            "#204.2, optional. JSON array (max 5 strings, each max 200 chars) of "
            "transcripts the player already rejected for this question. If the "
            "new transcript equals one (normalised), the server re-recognises "
            "with another decoding and returns a different hypothesis when it "
            "finds one. Missing = legacy behaviour."
        ),
    ),
    read_back: bool = Query(
        default=False,
        description=(
            "#208.3, optional. true = also synthesize the answer read-back while "
            "grading and return it as `read_back` (send it only when the app will "
            "play it, i.e. not muted). Missing = legacy behaviour."
        ),
    ),
    subject: AuthSubject = Depends(require_auth_or_grace),
    usage_caps: UsageCaps = Depends(get_usage_caps),
):
    """Transcribe audio and submit to quiz (one-step voice operation)."""
    started = time.perf_counter()
    # #208.3: per-stage durations, one log line per submit — counts only,
    # never the player's words. The flow adds parse/judge/feedback stages.
    stage_ms: dict[str, int] = {}
    status = 500
    next_question_task: Optional["asyncio.Task[Optional[Question]]"] = None
    read_back_task = None
    try:
        # The whole read→process→write is serialized per session: the flow mutates a
        # deep copy across several awaits and writes it back wholesale, so overlapping
        # submits would lose one another's advance (see SessionManager.session_lock).
        async with session_manager.session_lock(session_id):
            session = await session_manager.get_session(session_id)
            # #144: this route already carried the auth dependency but discarded the
            # subject — "is this *a* valid user", never "is this *the* session's user".
            require_session_ownership(session, subject, session_id=session_id)

            if session.phase not in (
                SessionPhase.ASKING,
                SessionPhase.AWAITING_ANSWER,
            ) and not reanswers_finished_session(session, question_id):
                raise phase_guard_error(session)
            if session.pack_id and session.current_question_id is None:
                # #182: parked between questions while the pack fills — there is
                # nothing to grade; the client should be polling /next-question.
                raise HTTPException(
                    status_code=409, detail="Waiting for the next question"
                )

            def record_rejection(
                reason: str,
                transcript_chars: Optional[int] = None,
                stt_fallback: str = "none",
            ) -> None:
                # #240: why a voice answer was turned away, and how long the
                # transcript was — a count, never the player's words.
                quiz_flow.analytics.emit(
                    "transcription_failed",
                    subject_id=session.user_id,
                    session_id=session_id,
                    properties={
                        "reason": reason,
                        "question_id": session.current_question_id,
                        "transcript_chars": transcript_chars,
                        "stt_fallback": stt_fallback,
                    },
                )

            try:
                if not voice_transcriber.is_supported_format(audio.filename):
                    raise InvalidSubmission(
                        "Unsupported audio format. Supported: "
                        f"{', '.join(VoiceTranscriber.SUPPORTED_FORMATS)}"
                    )

                # #133 1a: reject an out-of-step question_id here, before paying
                # OpenAI for a transcription the flow would refuse to grade anyway.
                is_resubmission = quiz_flow.classify_submission(session, question_id)

                # #207.13: daily caps, before transcription is paid for. A re-submit
                # or an answer nobody could hear is free to the caller, so only
                # these bound how much STT one account can buy.
                settings = get_settings()
                cap_subject = subject.subject_id or session.user_id
                try:
                    await usage_caps.consume(
                        cap_subject,
                        answer_attempts(question_id or session.current_question_id),
                        1,
                        settings.daily_cap_answer_attempts,
                    )
                    await usage_caps.consume(
                        cap_subject,
                        STT_SECONDS,
                        recording_seconds(audio.file),
                        settings.daily_cap_stt_seconds,
                    )
                except DailyCapExceeded:
                    record_rejection("daily_cap")
                    raise

                # The free voice allowance, also before transcription is paid
                # for; charged only once the transcript is usable (below).
                voice_charge = await gate_voice_answer(
                    quiz_flow,
                    session,
                    question_id or session.current_question_id,
                    is_resubmission,
                    get_auth_sessionmaker(request),
                    on_refused=lambda: record_rejection("voice_limit"),
                )

                # Transcribe against the question this recording is FOR: a retry of a
                # lost submit carries the already-graded id, and priming Whisper with
                # the question the session has since advanced to would transcribe the
                # same audio differently — turning a free replay into a paid re-grade.
                current_question = await question_retriever.get(
                    question_id or session.current_question_id
                )
                if not current_question:
                    # Server-side data fault, not bad input (#148): mapped to a 500
                    # + Sentry capture exactly as on the text route.
                    raise QuestionUnavailable(
                        question_id or session.current_question_id, stage="current"
                    )

                rejected = parse_rejected_transcripts(rejected_transcripts)

                # Next-question prefetch (#208.3: started BEFORE STT, so the pgvector
                # query and embedding call overlap STT and grading instead of adding
                # to them). Skipped for a re-submitted question (#133 1a): that path
                # never advances, so the retrieval would be paid for nothing.
                if (
                    not is_resubmission
                    and len(session.asked_question_ids) < session.max_questions
                ):
                    next_question_task = asyncio.create_task(
                        question_retriever.get_next_question(session)
                    )

                # Transcribe with quiz context
                stage_started = time.perf_counter()
                try:
                    transcription_result = (
                        await voice_transcriber.transcribe_with_quiz_context(
                            audio_file=audio.file,
                            filename=audio.filename,
                            current_question=current_question.question,
                            language=session.language,
                            keyterms=mcq_keyterms(current_question, session),
                        )
                    )
                except Exception:
                    record_rejection("stt_error")
                    raise
                stage_ms["stt_ms"] = elapsed_ms(stage_started)

                # #185 G: a one-character MCQ answer ("C", "3") is a whole answer
                # when it names an option — the 2-char floor exists for open answers.
                min_chars = 2
                if match_option(
                    transcription_result.text,
                    served_options(current_question, session),
                ):
                    min_chars = 1

                if not transcription_result.is_valid(min_chars=min_chars):
                    rejection_reason = transcription_result.get_rejection_reason(
                        min_chars=min_chars
                    )
                    logger.warning(
                        "Transcription rejected for session %s: %s (chars=%d, no_speech=%.3f, logprob=%.3f)",
                        session_id,
                        rejection_reason,
                        len(transcription_result.text),
                        transcription_result.no_speech_prob,
                        transcription_result.avg_logprob,
                    )
                    user_text_log.info(
                        "Rejected transcript session=%s: %r",
                        session_id,
                        transcription_result.text,
                    )
                    record_rejection(
                        transcription_result.rejection_code(min_chars),
                        len(transcription_result.text.strip()),
                        transcription_result.stt_fallback,
                    )
                    raise retry_answer_error(
                        session,
                        "no_speech",
                        "No clear speech detected. Please speak clearly and try again.",
                    )
                if voice_charge:
                    await quiz_flow.usage_tracker.record_voice_answer(
                        session.user_id,
                        voice_charge.key,
                        voice_only=voice_charge.voice_only,
                    )

                if rejected and get_settings().stt_retry_avoid_rejected:
                    (
                        transcription_result,
                        extra_calls,
                    ) = await voice_transcriber.transcribe_avoiding_rejected(
                        audio_file=audio.file,
                        filename=audio.filename,
                        first=transcription_result,
                        rejected=rejected,
                        language=session.language,
                        # Same terms as the first pass: MCQ options (unbiased among
                        # them), nothing for open questions. Never the expected
                        # answer, or mumble → reject → retry would hand it over.
                        keyterms=mcq_keyterms(current_question, session),
                        prompt=VoiceTranscriber.quiz_prompt(current_question.question),
                        min_chars=min_chars,
                    )
                    if extra_calls:
                        # #193: a flag and a count, never the player's words.
                        logger.info(
                            "Voice retry re-recognised session=%s extra_calls=%d",
                            session_id,
                            extra_calls,
                        )
                    stage_ms["stt_ms"] = elapsed_ms(stage_started)

                transcribed_text = transcription_result.text
                user_text_log.info(
                    "Transcribed: %r (no_speech=%.2f, logprob=%.2f)",
                    transcribed_text,
                    transcription_result.no_speech_prob,
                    transcription_result.avg_logprob,
                )

                # Contamination detection
                if len(transcribed_text) > 100:
                    logger.warning(
                        "Transcription unusually long (%d chars) - possible TTS leakage",
                        len(transcribed_text),
                    )
                similarity = SequenceMatcher(
                    None, transcribed_text.lower(), current_question.question.lower()
                ).ratio()
                if similarity > 0.5:
                    logger.warning(
                        "Transcription %.0f%% similar to question - possible TTS leakage",
                        similarity * 100,
                    )

                async def synthesize_read_back(text: str) -> Optional[bytes]:
                    # What the app's own read-back request sends (#184 track D):
                    # the trimmed answer, the session language, the default voice.
                    try:
                        return await synthesize_metered(
                            get_tts_service(request),
                            get_usage_tracker(request),
                            subject.subject_id,
                            text.strip(),
                            language=session.language,
                        )
                    except Exception as e:  # the app falls back to its own request
                        logger.warning(
                            "Read-back synthesis failed: %s", type(e).__name__
                        )
                        return None

                # Delegate to shared quiz flow
                bind_ai_grading(usage_caps, cap_subject)
                flow_result = await quiz_flow.process_answer(
                    session=session,
                    answer_text=transcribed_text,
                    participant_id=participant_id,
                    include_audio=include_audio,
                    submitted_question_id=question_id,
                    route="voice",
                    next_question_task=next_question_task,
                    stage_ms=stage_ms,
                    read_back=synthesize_read_back if read_back else None,
                    heard_is_answer=True,
                )

                # 263.7 (founder 2026-12-15): heard words are graded like any other
                # answer, so this is unreachable for a non-empty transcript (empty
                # ones end as "no_speech" above). Kept as a guard: the "no_answer"
                # code and its ``heard`` field stay in the contract for builds
                # that still handle them.
                if flow_result.evaluation is None:
                    logger.warning(
                        "No answer intent detected in transcription (chars=%d)",
                        len(transcribed_text),
                    )
                    user_text_log.info(
                        "No answer intent in transcription: %r", transcribed_text
                    )
                    record_rejection(
                        "no_answer",
                        len(transcribed_text.strip()),
                        transcription_result.stt_fallback,
                    )
                    raise retry_answer_error(
                        session,
                        "no_answer",
                        "Could not understand your answer. Please speak clearly and try again.",
                        heard=transcribed_text.strip(),
                    )

                flow_result.feedback_received.insert(
                    0, f"voice_input: {transcribed_text}"
                )
                flow_result.message = "Voice input processed"

                if flow_result.usage_limit_error:
                    raise HTTPException(
                        status_code=429, detail=flow_result.usage_limit_error
                    )

                response = flow_to_response(flow_result, session)
                response.answer_uncertain = (
                    transcription_result.stt_fallback == "recovered"
                )
                read_back_task = flow_result.read_back_task

                # Beta shadow comparison (2026-12-10): enqueue only, never waits
                # for Scribe and never changes or fails this answer.
                await stt_shadow.enqueue_answer(
                    getattr(request.app.state, "stt_shadow", None),
                    session,
                    audio_file=audio.file,
                    filename=audio.filename,
                    question_id=question_id or current_question.id,
                    app_version=request.headers.get("X-App-Version"),
                    transcription=transcription_result,
                    openai_ms=stage_ms.get("stt_ms"),
                    openai_correct=(
                        None
                        if response.evaluation is None
                        else response.evaluation.result == "correct"
                    ),
                    keyterms=mcq_keyterms(current_question, session),
                )

            except HTTPException:
                raise
            except Exception as e:
                # #148: the shared submit mapping — no bare ``ValueError`` catch here
                # any more. A server-side data fault pages on this route too, and a
                # transient DB error now reaches iOS as the retryable 503 the text
                # route has answered with since #131 Track A.
                raise submit_http_error(
                    e,
                    session_id=session_id,
                    fallback_detail="Voice submission failed",
                    session=session,
                ) from e

        # Outside the session lock: the verdict is final, only audio is pending.
        if read_back_task is not None:
            stage_started = time.perf_counter()
            audio_bytes = await _await_read_back(read_back_task)
            stage_ms["read_back_wait_ms"] = elapsed_ms(stage_started)
            if audio_bytes:
                response.read_back = ReadBackAudio(
                    text=response.evaluation.user_answer,
                    audio_base64=base64.b64encode(audio_bytes).decode(),
                )
        status = 200
        return response
    except HTTPException as e:
        status = e.status_code
        raise
    finally:
        if next_question_task is not None and not next_question_task.done():
            # Rejected or never advanced (usage limit, finished): not needed.
            next_question_task.cancel()
        logger.info(
            "Voice submit stages session=%s status=%d total_ms=%d %s",
            session_id,
            status,
            elapsed_ms(started),
            " ".join(f"{k}={v}" for k, v in stage_ms.items()),
        )
