"""A player takes the point for an answer that was not accepted (#255, step 255.5).

``POST /sessions/{session_id}/questions/{question_id}/accept-answer`` turns the
stored "incorrect" verdict of the LAST graded question of a solo quiz into a
correct one, after the player reported a problem with it (founder, 2026-12-09:
no limit on how often, counts everywhere like a correct answer, only recorded
separately). No evaluator call, no quota, no advance, no daily-challenge record:
it replaces the verdict the way a re-grade does (``quiz/resubmission.py``) but
decides the outcome itself. Tapping twice changes nothing.
"""

from __future__ import annotations

import logging
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.dialects.postgresql import insert as pg_insert

from quiz_shared.models.session import LastEvaluation, QuizSession

from ..deps import (
    get_analytics,
    get_auth_sessionmaker,
    get_question_retriever,
    get_session_manager,
    require_auth_or_grace,
)
from ..session_auth import require_session_ownership
from ..submit_errors import TRANSIENT_INFRA_ERRORS
from ...analytics.recorder import AnalyticsRecorder
from ...auth.identity import AuthSubject
from ...db.base import utcnow
from ...db.models import AnswerAcceptance
from ...rate_limit import limiter
from ...session.manager import SessionManager

logger = logging.getLogger(__name__)
router = APIRouter()

# What a correct answer scores (evaluator.py: "correct" is 1.0); the evaluator
# has no shared helper for it, so it is named here once.
CORRECT_POINTS = 1.0


class AcceptAnswerResponse(BaseModel):
    result: str = Field(..., description="The verdict now stored: correct")
    self_accepted: bool = Field(..., description="Always true")
    score: float = Field(..., description="The player's score after the point")
    answered_count: int = Field(..., description="Answers counted for the player")


def _conflict(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=409, detail={"code": code, "message": message})


def _participant(session: QuizSession, participant_id: Optional[str]):
    for p in session.participants:
        if p.participant_id == participant_id:
            return p
    return session.participants[0] if session.participants else None


def _response(session: QuizSession, participant_id: Optional[str]):
    p = _participant(session, participant_id)
    return AcceptAnswerResponse(
        result="correct",
        self_accepted=True,
        score=p.score if p else 0.0,
        answered_count=p.answered_count if p else 0,
    )


@router.post(
    "/sessions/{session_id}/questions/{question_id}/accept-answer",
    response_model=AcceptAnswerResponse,
)
@limiter.limit("30/minute")
async def accept_answer(
    request: Request,
    session_id: str,
    question_id: str,
    session_manager: SessionManager = Depends(get_session_manager),
    sessionmaker=Depends(get_auth_sessionmaker),
    analytics: AnalyticsRecorder = Depends(get_analytics),
    retriever=Depends(get_question_retriever),
    subject: AuthSubject = Depends(require_auth_or_grace),
):
    """Count the player's last answer as correct; repeating it is a no-op."""
    if sessionmaker is None:
        raise HTTPException(status_code=503, detail="Storage unavailable")
    try:
        session = await session_manager.get_session(session_id)
        require_session_ownership(session, subject, session_id=session_id)  # #144
        # Founder: solo game only. The daily challenge has its own record and
        # a shared score; a game together has rounds, not a stored verdict.
        if session.daily_challenge_date or session.room_game is not None:
            raise _conflict(
                "accept_not_allowed", "A point cannot be taken in this kind of game"
            )
        last = session.last_evaluation
        if last is None or last.question_id != question_id:
            raise _conflict(
                "not_last_question", "Only the last answered question can be accepted"
            )
        if last.self_accepted:
            return _response(session, last.participant_id)
        if last.evaluation.result != "incorrect":
            raise _conflict(
                "not_incorrect", "Only an answer marked incorrect can be accepted"
            )

        # The durable record first: a retry after a failure here repeats cleanly.
        async with sessionmaker() as db:
            await db.execute(
                pg_insert(AnswerAcceptance)
                .values(
                    id=uuid.uuid4(),
                    account_id=subject.subject_id,
                    question_id=question_id,
                    session_id=session_id,
                    submitted_text=last.submitted_text,
                    created_at=utcnow(),
                )
                .on_conflict_do_nothing(
                    constraint="uq_answer_acceptances_session_question"
                )
            )
            await db.commit()

        response = _apply_point(session, last)
        await session_manager.update_session(session)
        await _emit(analytics, retriever, session, question_id)
        return response
    except TRANSIENT_INFRA_ERRORS as exc:
        logger.warning("Transient error on accept-answer (%s): %s", session_id, exc)
        raise HTTPException(
            status_code=503, detail="Temporary server issue, please retry"
        )


def _apply_point(session: QuizSession, last: LastEvaluation) -> AcceptAnswerResponse:
    """Reverse the incorrect verdict's counters, apply a correct one's."""
    target = _participant(session, last.participant_id)
    if target is not None:
        target.score += CORRECT_POINTS - last.points_awarded
        target.answered_count += 1 - last.answered_count_delta
    last.evaluation.result = "correct"
    last.evaluation.points = CORRECT_POINTS
    last.points_awarded = CORRECT_POINTS
    last.answered_count_delta = 1
    last.self_accepted = True
    session.question_results[last.question_id] = "correct"
    return _response(session, last.participant_id)


async def _emit(analytics, retriever, session: QuizSession, question_id: str):
    question = None
    try:
        question = await retriever.get(question_id)
    except Exception as exc:  # the event is analytics; never fail the point
        logger.warning("accept-answer: question lookup failed: %s", exc)
    analytics.emit(
        "answer_evaluated",
        subject_id=session.user_id,
        session_id=session.session_id,
        properties={
            "question_id": question_id,
            "result": "correct",
            "category": getattr(question, "category", None),
            "question_type": getattr(question, "type", None),
            "difficulty": getattr(question, "difficulty", None),
            "route": None,
            "is_regrade": True,
            "self_accepted": True,
            "question_index": len(session.asked_question_ids),
            "age_band": session.age_band,
        },
    )
