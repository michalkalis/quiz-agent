"""Shared quiz flow logic for processing answers and advancing sessions.

Extracted from the duplicated logic between /input and /voice/submit endpoints.

The first grade of a question lives here: parse intents → evaluate → score →
advance. Everything about a submit for a question that was ALREADY graded
(replay, re-grade, refuse, the re-grade cap) lives in ``resubmission.py``.
"""

import asyncio
import base64
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..analytics.recorder import AnalyticsRecorder
from ..analytics.session_kind import game_kind, session_build_channel
from ..client_capabilities import ANSWER_CODES, has_capability
from ..daily_challenge.schemas import CrowdStrip
from ..evaluation.evaluator import UNMATCHED, AnswerEvaluator
from ..evaluation.spelling import collapse_spelling
from ..evaluation.mcq_matcher import match_option
from ..input.parser import InputParser
from ..retrieval.question_retriever import QuestionRetriever
from ..rooms.rounds import open_round
from ..session.manager import SessionManager
from ..tts.number_normalization import normalize_numbers_for_tts
from ..tts.spoken_text import spoken_question_text
from ..tts.service import TTSService
from ..usage import voice_only as voice_only_model
from ..usage.tracker import UsageTracker

from quiz_shared.models.question import Question
from quiz_shared.models.session import QuizSession
from quiz_shared.models.submit import AudioInfo, Evaluation
from quiz_shared.models.phase import SessionPhase
from quiz_shared.sentry_privacy import user_text_log

from .errors import (  # noqa: F401 — re-exported: routes and tests import from here
    AnswerUnmatched,
    QuestionMismatch,
    QuestionUnavailable,
)
from .resubmission import (
    IntentOutcome,
    classify_submission,
    evaluation_record,
    process_resubmission,
)

from ..serializers import (
    correct_option_key,
    session_translation,
    translated_question_payload,
    translated_question_view,
)

logger = logging.getLogger(__name__)

# Strong references to in-flight TTS prefetch tasks. asyncio holds only weak refs,
# so without this set tasks could be garbage-collected mid-execution.
_prefetch_tasks: "set[asyncio.Task]" = set()


async def parse_answer_intents(
    answer_text: str,
    display_question: Question,
    phase: str,
    input_parser: InputParser,
) -> List[Dict[str, Any]]:
    """Turn a (transcribed) answer into intents — the step before grading.

    Module-level so ``scripts/voice_replay.py`` (#197) replays recordings
    through exactly this path instead of a copy that could drift.
    """
    if not display_question.possible_answers:
        # #208.2: "V A H" / "pé á er í žet" -> one word before anything reads it.
        # Not for MCQ, where single letters are option labels.
        answer_text = collapse_spelling(answer_text)
    # Fast-path for literal "skip"
    if answer_text.strip().lower() == "skip":
        return [{"intent_type": "skip", "extracted_data": {}}]
    if match_option(answer_text, display_question.possible_answers):
        # #185 G: an utterance that names one option IS the answer — no LLM
        # classifier needed, and it keeps a one-character "C" / "3" away from
        # the parser's empty-input rule, which would turn it into a skip.
        return [{"intent_type": "answer", "extracted_data": {"answer": answer_text}}]
    return await input_parser.parse(
        user_input=answer_text,
        current_question=display_question.question,
        phase=phase,
    )


def prefetch_question_audio(
    tts_service: Optional[TTSService], question_text: str, language: str
) -> None:
    """Fire-and-forget TTS warm-up so the next /question/audio request hits the cache.

    Returns immediately. Failures are logged but never propagate to the caller —
    a missed prefetch just means iOS pays the original synthesis cost.

    ``language`` is required because the serve route synthesizes
    ``normalize_numbers_for_tts(text, language)`` and the cache key is the exact
    text: warming the raw stem warms a key nothing ever reads, so any stem with a
    digit was synthesized (and paid for) twice.
    """
    if not tts_service or not question_text:
        return

    tts_text = normalize_numbers_for_tts(question_text, language)
    task = asyncio.create_task(
        tts_service.synthesize_question(tts_text, language=language)
    )
    _prefetch_tasks.add(task)
    task.add_done_callback(_prefetch_tasks.discard)
    task.add_done_callback(_log_prefetch_outcome)


def _log_prefetch_outcome(task: "asyncio.Task") -> None:
    if task.cancelled():
        return
    exc = task.exception()
    if exc:
        logger.warning("TTS prefetch failed: %s", exc)
    else:
        logger.debug("TTS prefetch completed (cache warmed)")


@dataclass
class FlowResult:
    """Result of processing a quiz answer through the flow."""

    evaluation: Optional[Evaluation] = None
    feedback_received: List[str] = field(default_factory=list)
    next_question_dict: Optional[Dict[str, Any]] = None
    audio_info: Optional[AudioInfo] = None
    quiz_finished: bool = False
    message: str = "Input processed"
    usage_limit_error: Optional[Dict[str, Any]] = None
    # #182: the custom pack is still generating and no next question exists
    # yet. The session stays open (phase asking, no current question); the
    # client polls `POST /sessions/{id}/next-question` (`resume_after_wait`).
    awaiting_question: bool = False
    # #205: the crowd strip of a daily-challenge answer (None = no strip).
    crowd: Optional[CrowdStrip] = None
    # #208.3: the answer's read-back synthesis, started as soon as the parser
    # extracted the answer so it runs alongside the judge (voice route only).
    read_back_task: Optional["asyncio.Task[Optional[bytes]]"] = None


def elapsed_ms(start: float) -> int:
    return round((time.perf_counter() - start) * 1000)


class QuizFlowService:
    """Processes quiz answers: parse intents, evaluate, update score, advance session."""

    def __init__(
        self,
        session_manager: SessionManager,
        input_parser: InputParser,
        question_retriever: QuestionRetriever,
        answer_evaluator: AnswerEvaluator,
        tts_service: Optional[TTSService],
        usage_tracker: Optional[UsageTracker],
        translation_service: Any,
        analytics: Optional[AnalyticsRecorder] = None,
        daily_challenge: Any = None,
        shared_quiz: Any = None,
        asked_history: Any = None,
    ):
        self.analytics = analytics or AnalyticsRecorder()
        # #205 DailyChallengeService; None without a database.
        self.daily_challenge = daily_challenge
        # #232 SharedQuizService (records shared-quiz results); None without DB.
        self.shared_quiz = shared_quiz
        # #256 AskedHistory (server memory of served questions); None without a database.
        self.asked_history = asked_history
        self.session_manager = session_manager
        self.input_parser = input_parser
        self.question_retriever = question_retriever
        self.answer_evaluator = answer_evaluator
        self.tts_service = tts_service
        self.usage_tracker = usage_tracker
        self.translation_service = translation_service

    def classify_submission(
        self, session: QuizSession, submitted_question_id: Optional[str]
    ) -> bool:
        """True when a submit re-sends a question this session already graded (#133 1a).

        Method form of ``resubmission.classify_submission`` — the voice route calls
        it on the injected flow service to gate transcription spend.
        """
        return classify_submission(session, submitted_question_id)

    async def process_answer(
        self,
        session: QuizSession,
        answer_text: str,
        participant_id: Optional[str] = None,
        include_audio: bool = False,
        next_question: Optional[Question] = None,
        submitted_question_id: Optional[str] = None,
        route: Optional[str] = None,
        next_question_task: Optional["asyncio.Task[Optional[Question]]"] = None,
        stage_ms: Optional[Dict[str, int]] = None,
        read_back: Optional[Callable[[str], Awaitable[Optional[bytes]]]] = None,
        heard_is_answer: bool = False,
    ) -> FlowResult:
        """Process a user's answer through the full quiz flow.

        Args:
            session: Current quiz session
            answer_text: User's answer (text or transcribed voice)
            participant_id: Optional participant ID for multiplayer
            include_audio: Whether to include audio info in response
            next_question: Pre-fetched next question (from parallel fetch in voice endpoint)
            submitted_question_id: The question the client believes it is answering
                (#133 1a). None = legacy client, always the current question. An
                already-graded id is replayed or re-graded against that question
                instead of scoring the current one; anything else raises
                ``QuestionMismatch``.
            route: Which submit route carried the answer ("voice" | "text"),
                for analytics only (#51).
            next_question_task: #208.3 — the next-question retrieval already
                running since before STT; awaited only when the session advances.
            stage_ms: #208.3 — stage durations; the caller's (``stt_ms``) are
                kept, ``parse_ms`` / ``judge_ms`` / ``feedback_tts_ms`` are
                added, and all of them ride on ``answer_evaluated``.
            read_back: #208.3 — synthesizes the extracted answer for the
                confirmation read-back; started before the judge runs.
            heard_is_answer: 263.7 — the words came from the microphone: whatever
                was heard is graded as the answer even when the parser finds no
                answer in it (founder 2026-12-15). Only the voice route sets it.

        Returns:
            FlowResult with evaluation, next question, audio info, etc.
        """
        if classify_submission(session, submitted_question_id):
            return await process_resubmission(
                self,
                session=session,
                previous=session.last_evaluation,
                answer_text=answer_text,
                participant_id=participant_id,
                include_audio=include_audio,
                result=FlowResult(),
                route=route,
                heard_is_answer=heard_is_answer,
            )

        result = FlowResult()
        evaluated_question_id = session.current_question_id

        # #151: the retriever is async end to end (awaited pgvector + awaited
        # embedding), so this runs on the request's own loop and overlaps with
        # other players' retrievals instead of queueing on one bridge thread.
        current_question = await self.question_retriever.get(evaluated_question_id)
        if not current_question:
            raise QuestionUnavailable(evaluated_question_id, stage="current")

        translation = session_translation(session, evaluated_question_id)
        outcome = await self._apply_intents(
            session=session,
            answer_text=answer_text,
            evaluated_question_id=evaluated_question_id,
            question=current_question,
            translation=translation,
            participant_id=participant_id,
            include_audio=include_audio,
            result=result,
            stage_ms=stage_ms,
            read_back=read_back,
            heard_is_answer=heard_is_answer,
        )

        # Ghost-question guard (#66): a non-answer intent (rating, explanation
        # request, or an unparseable utterance) produces no evaluation.
        # Return BEFORE the session-advance block so we never advance
        # current_question_id or burn a freemium question on a non-answer. The
        # callers surface this as a 400 with no state mutation.
        if result.evaluation is None:
            return self._no_answer_result(result)

        # #133 1a: remember what was graded BEFORE anything advances, so a retry
        # of this same submission is replayed instead of scoring the next question.
        session.last_evaluation = evaluation_record(
            result=result,
            question_id=evaluated_question_id,
            submitted_text=answer_text,
            translation=translation,
            participant_id=participant_id,
            outcome=outcome,
        )
        if result.crowd is not None:
            session.last_evaluation.crowd = result.crowd.model_dump()
        session.question_results[evaluated_question_id] = result.evaluation.result
        self.analytics.emit(
            "answer_evaluated",
            subject_id=session.user_id,
            session_id=session.session_id,
            properties={
                "question_id": evaluated_question_id,
                "result": result.evaluation.result,
                "category": current_question.category,
                "question_type": current_question.type,
                "difficulty": current_question.difficulty,
                "route": route,
                "is_regrade": False,
                "was_unclear": outcome.was_unclear,
                "question_index": len(session.asked_question_ids),
                "age_band": session.age_band,
                **(stage_ms or {}),
            },
        )
        await self._daily_record(
            session, evaluated_question_id, result.evaluation.result
        )

        # Build audio info
        if include_audio:
            result.audio_info = self._build_audio_info(
                session.session_id, result.evaluation, outcome.feedback_audio
            )

        # Check if quiz is finished
        if len(session.asked_question_ids) >= session.max_questions:
            session.transition(
                to=SessionPhase.FINISHED, caller="flow.process_answer:max_questions"
            )
            await self.session_manager.update_session(session)
            self._emit_completed(session, "max_questions")
            await self._daily_finish(session)
            await self.shared_finish(session)
            result.quiz_finished = True
            result.message = "Quiz completed!"
            return result

        # Check usage limit. #95: custom-pack sessions bypass the free monthly
        # quota (paid, curated content); so does the daily challenge (#205).
        # #236: a round with kids still counts (charged below and gated at
        # /start) but is never cut off mid-round, and the app gets no
        # purchase prompt while the kids play. Past the limit a question
        # spends a pack credit if there is one, else nothing
        # (``record_question``), so nothing ever goes below zero. #256 task
        # 256.5b: a build on the voice-only model has no question limit.
        if (
            self.usage_tracker
            and session.user_id
            and not session.is_quota_exempt
            and not session.age_band
            and not await voice_only_model.applies(self.usage_tracker, session)
        ):
            allowed, remaining, resets_at = await self.usage_tracker.check_limit(
                session.user_id
            )
            if not allowed:
                session.transition(
                    to=SessionPhase.FINISHED, caller="flow.process_answer:usage_limit"
                )
                await self.session_manager.update_session(session)
                usage = await self.usage_tracker.get_usage(session.user_id)
                self.analytics.emit(
                    "quota_hit",
                    subject_id=session.user_id,
                    session_id=session.session_id,
                    properties={
                        "stage": "mid_quiz",
                        "questions_used": usage["questions_used"],
                        "questions_limit": usage["questions_limit"],
                        "plan": usage["plan"],
                    },
                )
                self._emit_completed(session, "usage_limit")
                result.usage_limit_error = {
                    "error": "quota_limit_reached",
                    "questions_used": usage["questions_used"],
                    "questions_limit": usage["questions_limit"],
                    "resets_at": usage["resets_at"],
                    # Trubbo Plus is the only plan: a subscriber at the wall
                    # has nothing to upgrade to (packs are the way on).
                    "upgrade_available": usage["plan"] == "free",
                    # Dumped to the wire shape: this rides inside an
                    # HTTPException detail, which is JSON-encoded as-is.
                    "evaluation": result.evaluation.model_dump(),
                }
                return result

        # Get next question (use pre-fetched if available)
        if next_question is None and next_question_task is not None:
            next_question = await next_question_task
        if next_question is None:
            next_question = await self.question_retriever.get_next_question(session)

        if not next_question:
            if session.pack_id and await self.question_retriever.pack_is_generating(
                session.pack_id
            ):
                return await self._await_question(session, result)
            session.transition(
                to=SessionPhase.FINISHED, caller="flow.process_answer:no_more_questions"
            )
            await self.session_manager.update_session(session)
            self._emit_completed(session, "no_more_questions")
            await self._daily_finish(session)
            await self.shared_finish(session)
            result.quiz_finished = True
            result.message = "No more questions available"
            return result

        return await self._advance_to_question(
            session, next_question, result, include_audio
        )

    def _emit_completed(self, session: QuizSession, reason: str) -> None:
        self.analytics.emit(
            "quiz_completed",
            subject_id=session.user_id,
            session_id=session.session_id,
            properties={
                "reason": reason,
                "questions_asked": len(session.asked_question_ids),
                # session.score is never updated; the score lives on the
                # participant (single player = participants[0]).
                "score": (
                    session.participants[0].score if session.participants else 0.0
                ),
                "is_pack": bool(session.pack_id),
                "age_band": session.age_band,
                "game_kind": game_kind(session),
                "build_channel": session_build_channel(session),
            },
        )

    async def _await_question(
        self, session: QuizSession, result: FlowResult
    ) -> FlowResult:
        """#182: park the session between questions while the pack fills.

        Phase stays `asking` with no current question — the same shape the
        session has between an answer and the next question today — so no
        new phase is needed; `resume_after_wait` is the only way forward.
        """
        session.current_question_id = None
        session.current_question_text = None
        session.current_question_translation = None
        await self.session_manager.update_session(session)
        result.awaiting_question = True
        result.message = "Next question is being prepared"
        return result

    async def resume_after_wait(
        self,
        session: QuizSession,
        include_audio: bool = False,
        wait_seconds: float = 0.0,
        poll_interval: float = 1.0,
    ) -> FlowResult:
        """#182: try to hand the parked session its next pack question.

        Polls the retriever for up to ``wait_seconds`` (a bounded long-poll so
        the client does not hammer the API), then either advances to the
        question, reports `awaiting_question` again (pack still generating),
        or finishes the quiz (pack closed with nothing left to serve).
        """
        result = FlowResult()
        if session.current_question_id:
            # Idempotent: a lost response must not skip the active question.
            result.message = "Question already active"
            return result
        deadline = asyncio.get_running_loop().time() + max(wait_seconds, 0.0)
        while True:
            next_question = await self.question_retriever.get_next_question(session)
            if next_question:
                return await self._advance_to_question(
                    session, next_question, result, include_audio
                )
            still_generating = bool(
                session.pack_id
            ) and await self.question_retriever.pack_is_generating(session.pack_id)
            if not still_generating:
                session.transition(
                    to=SessionPhase.FINISHED,
                    caller="flow.resume_after_wait:no_more_questions",
                )
                await self.session_manager.update_session(session)
                self._emit_completed(session, "no_more_questions")
                await self.shared_finish(session)
                result.quiz_finished = True
                result.message = "No more questions available"
                return result
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                return await self._await_question(session, result)
            await asyncio.sleep(min(poll_interval, remaining))

    async def _advance_to_question(
        self,
        session: QuizSession,
        next_question: Question,
        result: FlowResult,
        include_audio: bool,
    ) -> FlowResult:
        """Make ``next_question`` the session's current question and fill
        ``result`` with its payload (+ audio). Shared by the answer path and
        the #182 wait path so both serve a question the exact same way."""
        # Advance session to next question. Phase stays "asking" — there's no
        # backend-side state for "answer received, next question loading", so
        # advancing the question_id is the entire transition. (No self-loop.)
        session.current_question_id = next_question.id
        session.asked_question_ids.append(next_question.id)

        # Resolve the next question's text ONCE (stem + options + explanation +
        # answer) and persist the record: /question, /question/audio and the next
        # evaluation all read it instead of resolving again. Pre-translated
        # corpus row first, serve-time translation only if there is none (#176).
        translated_q_dict, translation_record = await translated_question_payload(
            next_question,
            session.language,
            self.translation_service,
            session_id=session.session_id,
            question_store=self.question_retriever,
            build_channel=session.build_channel,
        )
        session.current_question_text = translated_q_dict["question"]
        session.current_question_translation = translation_record
        open_round(session, translated_q_dict)  # #212.2: no-op outside a room
        stored = await self.session_manager.update_session(session)

        # Record usage (#95, #205: skipped for pack and daily sessions — see check
        # above) only once the advance is stored (#235.6): a request killed in
        # between (deploy, cancellation) must not leave a charge behind for an
        # answer the session never recorded — the app's retry grades it again
        # and would be charged a second time. Nor is a question charged whose
        # session expired meanwhile (``False``): it can never be played.
        if (
            stored is not False
            and self.usage_tracker
            and session.user_id
            and not session.is_quota_exempt
        ):
            # #256 task 256.5b: on the voice-only model a question is only
            # counted, never paid with the daily bonus or a pack credit.
            # 256.5c: a room advances only on the host's request (/start,
            # /rooms/{id}/next), so the header here is the host's.
            if await voice_only_model.applies(
                self.usage_tracker, session, room_host=True
            ):
                await self.usage_tracker.count_question(session.user_id)
            else:
                await self.usage_tracker.record_question(session.user_id)
        if stored is not False and self.asked_history:
            await self.asked_history.record(session, next_question.id)

        result.next_question_dict = translated_q_dict

        # Add question audio URL
        if include_audio:
            if not result.audio_info:
                result.audio_info = AudioInfo()
            result.audio_info.question_url = (
                f"/api/v1/sessions/{session.session_id}/question/audio"
            )

            # Warm TTS cache so iOS gets a cache hit when it requests this URL.
            # iOS plays feedback + result screen + auto-advance (~3-5s) before requesting,
            # giving OpenAI TTS time to finish in the background.
            prefetch_question_audio(
                self.tts_service,
                spoken_question_text(
                    translated_q_dict["question"],
                    translated_q_dict.get("possible_answers"),
                    session,
                    translated_q_dict.get("media_url"),
                ),
                session.language,
            )

        return result

    async def _apply_intents(
        self,
        session: QuizSession,
        answer_text: str,
        evaluated_question_id: str,
        question: Question,
        translation: Optional[Dict[str, Any]],
        participant_id: Optional[str],
        include_audio: bool,
        result: FlowResult,
        stage_ms: Optional[Dict[str, int]] = None,
        read_back: Optional[Callable[[str], Awaitable[Optional[bytes]]]] = None,
        heard_is_answer: bool = False,
    ) -> IntentOutcome:
        """Parse ``answer_text`` and apply every intent it carries to session + result.

        Shared by a first submission and a re-graded one (#133 1a) so an edited
        transcript goes through the identical parse → evaluate → score path, just
        pointed at the question it was written for. Returns what was applied, so
        the caller can persist it and — on a re-grade — reverse the previous
        verdict's effect.
        """
        # #132 D / #126: score against the question exactly as the player saw it.
        # The serve-time translation record (one LLM call, stored on the session)
        # carries the translated stem, options, explanation and answer — so the
        # spoken Slovak answer is matched against Slovak option text, and the
        # result screen quotes the same strings. No record (English session, or a
        # translation that fell back) → the original English question, unchanged.
        display_question = translated_question_view(question, translation)

        timings = stage_ms if stage_ms is not None else {}
        started = time.perf_counter()
        intents = await parse_answer_intents(
            answer_text, display_question, session.phase, self.input_parser
        )
        timings["parse_ms"] = elapsed_ms(started)

        outcome = IntentOutcome()

        # 263.7 (founder 2026-12-15): heard words are an answer like any other —
        # the server does not judge whether they sound like one. Without an
        # answer or a skip the parser found (unclear, rating only, a question),
        # the whole transcript is the answer; rating intents still apply. The
        # player confirms or re-says it on the app's own confirmation screen.
        if (
            heard_is_answer
            and answer_text.strip()
            and not any(i.get("intent_type") in ("answer", "skip") for i in intents)
        ):
            intents = [
                *intents,
                {
                    "intent_type": "answer",
                    "extracted_data": {"answer": answer_text.strip()},
                },
            ]
            outcome.was_unclear = True

        # Process intents
        for intent in intents:
            intent_type = intent.get("intent_type")
            extracted_data = intent.get("extracted_data", {})

            if intent_type == "answer":
                # #133 V9: the classifier can return an answer intent with a
                # missing or null "answer" (it heard speech, extracted nothing).
                # ``user_answer`` is projected straight into the response and iOS
                # decodes it as a non-optional String — a null killed the decode of
                # the WHOLE response, losing a verdict the player had already been
                # charged for. Empty string is the contract: iOS renders it as
                # "said nothing", and the evaluator already grades it "skipped".
                user_answer = extracted_data.get("answer") or ""
                if read_back and user_answer.strip():
                    task = asyncio.create_task(read_back(user_answer))
                    # Strong ref: an unmatched MCQ raises past the caller's await.
                    _prefetch_tasks.add(task)
                    task.add_done_callback(_prefetch_tasks.discard)
                    result.read_back_task = task
                started = time.perf_counter()
                eval_result, score_delta = await self.answer_evaluator.evaluate(
                    user_answer=user_answer,
                    question=display_question,
                    question_text=display_question.question,
                )
                timings["judge_ms"] = elapsed_ms(started)
                if eval_result == UNMATCHED:
                    user_text_log.info(
                        "MCQ answer matched no option: heard=%r question=%s",
                        user_answer,
                        evaluated_question_id,
                    )
                    if has_capability(session, ANSWER_CODES):
                        # Before any score/record mutation: the client re-asks
                        # and the retry grades as a fresh first submission.
                        raise AnswerUnmatched(user_answer)
                    # Builds that predate `answer-codes` know no such verdict.
                    eval_result = "incorrect"

                translated_correct = await self._correct_answer_display(
                    question, translation, session
                )

                result.evaluation = Evaluation(
                    user_answer=user_answer,
                    result=eval_result,
                    points=score_delta,
                    correct_answer=translated_correct,
                    question_id=evaluated_question_id,
                    headline_answer=display_question.headline_answer,
                    explanation=display_question.explanation,
                )

                crowd_line = await self._daily_crowd(
                    session, evaluated_question_id, eval_result, result
                )
                # Generate enhanced feedback audio
                if include_audio and self.tts_service:
                    started = time.perf_counter()
                    outcome.feedback_audio = await self._generate_feedback_audio(
                        eval_result, translated_correct, session.language, crowd_line
                    )
                    timings["feedback_tts_ms"] = elapsed_ms(started)

                # Update participant score
                self._update_participant_score(session, participant_id, score_delta)
                outcome.score_delta += score_delta
                outcome.answered_delta += 1
                result.feedback_received.append(f"answer: {eval_result}")

            elif intent_type == "skip":
                translated_correct = await self._correct_answer_display(
                    question, translation, session
                )
                result.evaluation = Evaluation(
                    user_answer="skipped",
                    result="skipped",
                    points=0.0,
                    correct_answer=translated_correct,
                    question_id=evaluated_question_id,
                    headline_answer=display_question.headline_answer,
                    explanation=display_question.explanation,
                )
                # #188 G4 (founder 2026-10-06): a skip must SAY the answer too —
                # the static "Skipped." clip left the driver without it unless
                # they looked at the screen.
                crowd_line = await self._daily_crowd(
                    session, evaluated_question_id, "skipped", result
                )
                if include_audio and self.tts_service:
                    outcome.feedback_audio = await self._generate_feedback_audio(
                        "skipped", translated_correct, session.language, crowd_line
                    )
                result.feedback_received.append("skipped question")

            elif intent_type == "rating":
                rating_value = extracted_data.get("rating")
                result.feedback_received.append(f"rating: {rating_value}")

        return outcome

    def _no_answer_result(self, result: FlowResult) -> FlowResult:
        """Finish a submission that carried no answer (ghost-question guard, #66).

        Nothing advances, no quota is charged, and the session is not persisted.
        """
        result.message = "No answer detected in input"
        return result

    def _update_participant_score(
        self,
        session: QuizSession,
        participant_id: Optional[str],
        score_delta: float,
        answered_delta: int = 1,
    ):
        """Apply a score/answered-count delta to the answering participant.

        Negative deltas reverse a previously applied verdict (#133 1a re-grade), so
        the same targeting rule decides who is credited and who is un-credited.
        """
        if participant_id:
            for p in session.participants:
                if p.participant_id == participant_id:
                    p.score += score_delta
                    p.answered_count += answered_delta
        elif session.participants:
            session.participants[0].score += score_delta
            session.participants[0].answered_count += answered_delta

    def _build_audio_info(
        self,
        session_id: str,
        evaluation: Evaluation,
        enhanced_feedback_audio: Optional[bytes],
    ) -> AudioInfo:
        """Build the audio block for the response."""
        if enhanced_feedback_audio:
            return AudioInfo(
                feedback_audio_base64=base64.b64encode(
                    enhanced_feedback_audio
                ).decode(),
            )
        return AudioInfo(
            feedback_url=(
                f"/api/v1/sessions/{session_id}/feedback/{evaluation.result}/audio"
            ),
        )

    async def _generate_feedback_audio(
        self,
        result: str,
        correct_answer: str,
        language: str,
        crowd_line: Optional[str] = None,
    ) -> Optional[bytes]:
        """Generate TTS audio for answer feedback.

        ``crowd_line`` (#205) is one short sentence about the other players,
        appended to the same utterance — never a TTS call of its own.
        """
        try:
            from ..translation.feedback_messages import get_correct_answer_message

            feedback_text = get_correct_answer_message(
                result=result, answer=correct_answer, language=language
            )
            if crowd_line:
                feedback_text = f"{feedback_text} {crowd_line}"
            # #200: the answer is spoken like the question — digits spelled out
            # in the session language ("tisícdeväťstoosemnásť", "prvého mája"),
            # or the fallback voice reads "1918" in English inside Slovak text.
            tts_text = normalize_numbers_for_tts(feedback_text, language)
            return await self.tts_service.synthesize(
                text=tts_text, use_cache=True, language=language
            )
        except Exception as e:
            logger.warning("Failed to generate enhanced feedback: %s", e)
            return None

    async def _daily_crowd(
        self,
        session: QuizSession,
        question_id: str,
        result_value: str,
        result: FlowResult,
    ) -> Optional[str]:
        """#205: set the crowd strip on ``result``; return the line to speak.
        A failure only loses the strip — never the verdict."""
        if not (session.daily_challenge_date and self.daily_challenge):
            return None
        # A re-grade (#133) runs while last_evaluation still holds this question.
        previous = session.last_evaluation
        regrade = previous is not None and previous.question_id == question_id
        try:
            result.crowd, line = await self.daily_challenge.answer_strip(
                session, question_id, result_value, regrade=regrade
            )
            return line
        except Exception as e:
            logger.warning("Daily challenge crowd lookup failed: %s", e)
            return None

    async def _daily_record(
        self,
        session: QuizSession,
        question_id: str,
        result_value: str,
        regrade: bool = False,
    ) -> None:
        if not (session.daily_challenge_date and self.daily_challenge):
            return
        try:
            await self.daily_challenge.record_answer(
                session, question_id, result_value, regrade=regrade
            )
        except Exception as e:
            logger.error("Daily challenge answer not recorded: %s", e, exc_info=True)

    async def _daily_finish(self, session: QuizSession) -> None:
        if not (session.daily_challenge_date and self.daily_challenge):
            return
        try:
            await self.daily_challenge.finish(session)
        except Exception as e:
            logger.error("Daily challenge finish not recorded: %s", e, exc_info=True)

    async def shared_finish(self, session: QuizSession) -> None:
        """#232: record a finished shared quiz's result(s). A failure only
        loses the comparison row — never the finish itself."""
        if not (session.shared_quiz_id and self.shared_quiz):
            return
        try:
            await self.shared_quiz.finish(session)
        except Exception as e:
            logger.error("Shared quiz result not recorded: %s", e, exc_info=True)

    async def _correct_answer_display(
        self,
        question: Question,
        translation: Optional[Dict[str, Any]],
        session: QuizSession,
    ) -> str:
        """The correct answer as the result screen and feedback audio say it.

        Prefers the serve-time translation record (free — already paid for by the
        one payload call, and guaranteed to be the same wording as the options the
        player saw). Only a session with no record — English, or a translation that
        fell back — pays for the legacy single-string translation.
        """
        if translation:
            return translation["correct_answer"]
        # No record → the player saw the ENGLISH question. Corpus MCQ rows store
        # ``correct_answer`` either as option text or as the bare key ("b"), and
        # a lone letter is useless on the result screen and unspeakable in the
        # feedback audio — resolve it to the option text the player actually saw.
        # The raw value is only right for non-MCQ questions.
        correct_key = correct_option_key(question)
        if correct_key is not None:
            return question.possible_answers[correct_key]
        correct = question.correct_answer
        if isinstance(correct, list):
            correct = correct[0] if correct else ""
        if question.language == session.language:
            # #231: a native question (uk/sk/cs pack or corpus row) carries its
            # answer already written and gate-checked in the session language —
            # translating it again would put an LLM call on the hot path and could
            # reword a reviewed answer.
            return str(correct)
        return await self._translate_correct_answer(
            str(correct), session.language, session_id=session.session_id
        )

    async def _translate_correct_answer(
        self, answer: str, language: str, session_id: str | None = None
    ) -> str:
        """Translate correct answer to target language."""
        if language == "en" or not self.translation_service:
            return answer
        try:
            return await self.translation_service.translate_feedback(
                feedback=answer, target_language=language, session_id=session_id
            )
        except Exception as e:
            logger.warning("Failed to translate correct answer to %s: %s", language, e)
            return answer
