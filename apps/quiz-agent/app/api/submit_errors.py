"""The one exception→HTTP mapping for the answer-submit routes (#148).

Both submit routes run over the same ``QuizFlowService.process_answer``, so the
same condition must produce the same status code, the same Sentry behaviour and
the same retryability on both. Before this module they did not: the retryable
503 envelope iOS relies on (``TransientRetry.isTransient`` passes only 502/503)
existed only on the text route, so a DB blip during a *voice* submit could never
engage the shipped client retry, and a missing question row was a client-blaming
400 on voice but a paging 500 on text.

Keep this the only place a submit-path exception becomes a status code. The
statuses clients already depend on are fixed: 409 ``question_mismatch``, 400 for
a client-side input problem, 503 for transient infra, 500 for everything else.

#185: a session that declared ``answer-codes`` gets its "say it again" 400s as
``{"code", "message"}`` (``no_speech`` / ``no_answer`` / ``mcq_unmatched``) so
the client can tell them apart; every other session keeps the plain string.
#189 adds ``session_finished`` to the same family (``phase_guard_error``).
"""

import logging

import sentry_sdk
from fastapi import HTTPException
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as SATimeoutError

from quiz_shared.models.phase import SessionPhase

from ..client_capabilities import ANSWER_CODES, has_capability
from ..usage.caps import DailyCapExceeded
from ..quiz.errors import (
    AnswerUnmatched,
    InvalidSubmission,
    JudgeUnavailable,
    QuestionMismatch,
    QuestionUnavailable,
)

logger = logging.getLogger(__name__)

# #131 Track A: DB connection/pool errors typical of a Fly `auto_stop_machines`
# cold wake (staging) — surface these as a retryable 503 instead of a raw 500.
# ``OperationalError`` covers DBAPI/asyncpg disconnects; ``SATimeoutError`` is
# the SQLAlchemy pool-checkout timeout (pool exhaustion); ``ConnectionError``/
# ``TimeoutError`` catch a raw socket failure before SQLAlchemy wraps it.
TRANSIENT_INFRA_ERRORS = (
    OperationalError,
    SATimeoutError,
    ConnectionError,
    TimeoutError,
)


def submit_http_error(
    exc: Exception, *, session_id: str, fallback_detail: str, session=None
) -> HTTPException:
    """The HTTP error a submit-path exception must become, on either route.

    ``fallback_detail`` is the route's own client-safe wording for a server
    fault; the exception's own message is never leaked for a 5xx. ``session``
    picks the coded or plain "say it again" shape (``retry_answer_error``).
    """
    if isinstance(exc, QuestionMismatch):
        # #133 1a: the client is a whole question out of step. Grading its text
        # would score a question the player never saw, so refuse and hand back
        # the id to resync on. Nothing was mutated.
        return HTTPException(
            status_code=409,
            detail={
                "code": "question_mismatch",
                "current_question_id": exc.current_question_id,
            },
        )

    if isinstance(exc, DailyCapExceeded):
        # #207.13: refused before any paid call; a plain 429, never the quota
        # body (that one opens the paywall).
        return exc.http_error()

    if isinstance(exc, AnswerUnmatched):
        # #185 G: only raised for `answer-codes` sessions, before any mutation.
        # Same 400 family as an empty answer — the client asks again.
        return HTTPException(
            status_code=400,
            detail={
                "code": "mcq_unmatched",
                "message": "Could not tell which option you meant. Please say it again.",
                "heard": exc.heard,
            },
        )

    if isinstance(exc, JudgeUnavailable):
        # #193 (193.11): the LLM provider is down or too slow, so nobody judged
        # the answer. Not a 500 (nothing is broken in this request) and not a
        # 503 (iOS would silently re-send it three times, ~12 s each, past its
        # 30 s budget): the "say it again" 400 that every shipped build turns
        # into a spoken re-ask, then Again / Skip. `reason` lets a future build
        # word it differently; today's builds ignore the extra key. Already
        # logged and reported to Sentry (throttled) in `hot_path_llm`.
        return retry_answer_error(
            session,
            "no_answer",
            "Couldn't check your answer right now. Please try again.",
            reason="judge_unavailable",
        )

    if isinstance(exc, InvalidSubmission):
        # Constructed validation text (format/size) — client-safe by design.
        logger.warning("Submission rejected for session %s: %s", session_id, exc)
        return HTTPException(status_code=400, detail=str(exc))

    if isinstance(exc, QuestionUnavailable):
        # Server-side data fault: the row the flow had to grade against is gone.
        # It pages on BOTH routes — the player's input was fine.
        return _server_fault(exc, session_id=session_id, detail=fallback_detail)

    if isinstance(exc, TRANSIENT_INFRA_ERRORS):
        # Cold-wake DB hiccup (Fly auto_stop_machines) or pool exhaustion —
        # retryable, not a bug. iOS retries 502/503 (TransientRetry.isTransient).
        logger.warning(
            "Transient infra error on submit (session=%s): %s", session_id, exc
        )
        return HTTPException(
            status_code=503, detail="Temporary server issue, please retry"
        )

    # Anything unforeseen is a bug: never downgrade it to "just retry".
    return _server_fault(exc, session_id=session_id, detail=fallback_detail)


def retry_answer_error(
    session,
    code: str,
    message: str,
    *,
    reason: str | None = None,
    heard: str | None = None,
) -> HTTPException:
    """A "say it again" 400: coded for `answer-codes` sessions, legacy string otherwise.

    ``code`` is ``no_speech`` (nothing usable was heard) or ``no_answer`` (speech,
    but no answer in it). Nothing was graded or charged in either case.
    ``reason`` is an optional finer cause next to ``code`` (``judge_unavailable``).
    ``heard`` is the transcript text, for ``no_answer`` (#263 — beta feedback
    2026-12-14); older builds ignore the extra key.
    """
    if has_capability(session, ANSWER_CODES):
        detail = {"code": code, "message": message}
        if reason:
            detail["reason"] = reason
        if heard:
            detail["heard"] = heard
        return HTTPException(status_code=400, detail=detail)
    return HTTPException(status_code=400, detail=message)


def phase_guard_error(session) -> HTTPException:
    """The submit routes' "not waiting for input" 400, logged (#189).

    A FINISHED session tells `answer-codes` clients so with ``session_finished``:
    TF 2026-09-29 read the plain 400 as "didn't catch that" on voice (retry loop)
    and as a failed submit on skip (error screen), while the set was simply over.
    Every other session and phase keeps the plain string.
    """
    phase = getattr(session.phase, "value", session.phase)
    logger.warning(
        "Submit refused for session %s: not waiting for input (phase=%s)",
        session.session_id,
        phase,
    )
    message = "Not waiting for input"
    if phase == SessionPhase.FINISHED.value and has_capability(session, ANSWER_CODES):
        return HTTPException(
            status_code=400, detail={"code": "session_finished", "message": message}
        )
    return HTTPException(status_code=400, detail=message)


def _server_fault(exc: Exception, *, session_id: str, detail: str) -> HTTPException:
    """500 the loud way: logged with a traceback, captured, detail kept generic."""
    logger.error("Submit failed for session %s: %s", session_id, exc, exc_info=True)
    if sentry_sdk.get_client().is_active():
        sentry_sdk.capture_exception(exc)
    return HTTPException(status_code=500, detail=detail)
