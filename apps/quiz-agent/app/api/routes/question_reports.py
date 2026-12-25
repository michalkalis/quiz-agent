"""A player reports a problem with a question (#255 — question report, step 255.1).

``POST /sessions/{session_id}/questions/{question_id}/report`` stores one row in
``question_reports`` per account and question: a later report from the same
account replaces the earlier one, so the founder's counts are counts of people.
The question must have been served in that quiz, and the player's answer and
verdict are read from the server's own record of it, never from the app. A
report that arrives after the quiz expired (queued offline) is checked against
the ended quiz's stored record the same way and kept, marked ``late``.

The app sends reports from a queue in the background and retries them, so the
answer is small and the same on every retry: resending an unchanged report is
a no-op that returns the same id (no limit spent, no second analytics event).
Every refusal is a 4xx the app can act on; a database blip is the retryable
503 of the submit routes.
"""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from quiz_shared.models.session import QuizSession

from ..deps import (
    get_analytics,
    get_auth_sessionmaker,
    get_rooms,
    get_session_manager,
    require_auth_or_grace,
)
from .rooms import raise_http, service_or_404, subject_or_401
from ..session_auth import require_session_ownership
from ...rooms.service import RoomError, RoomService
from ..submit_errors import TRANSIENT_INFRA_ERRORS
from ...analytics.recorder import AnalyticsRecorder
from ...analytics.session_kind import game_kind, session_build_channel
from ...auth.identity import AuthSubject
from ...db.base import utcnow
from ...db.models import QuestionReport
from ...question_pulls import notify_pull, record_pull_if_due
from ...rate_limit import limiter
from ...session.manager import SessionManager

logger = logging.getLogger(__name__)
router = APIRouter()

# The eight reasons the founder approved (plan, 2026-12-02).
ReportReason = Literal[
    "wrong_fact",
    "source",
    "answer_rejected",
    "unclear",
    "many_answers",
    "gives_away",
    "language",
    "repeated",
]

TEXT_MAX_CHARS = 500
DAILY_LIMIT = 20
MINUTE_LIMIT = 10
APP_VERSION_MAX_CHARS = 32


class QuestionReportRequest(BaseModel):
    # Empty is allowed (founder, 2026-12-03): a report with no reason is a
    # plain flag on the question.
    reasons: list[ReportReason] = Field(
        default_factory=list,
        max_length=8,
        description="Reason keys; empty means the question was only flagged",
    )
    text: Optional[str] = Field(
        None,
        max_length=TEXT_MAX_CHARS,
        description="What the player wrote or said, optional",
    )
    screen: Literal["question", "result"] = Field(
        ..., description="Where the report was sent from"
    )


class QuestionReportResponse(BaseModel):
    id: str = Field(..., description="The report; the same id on every retry")


def _was_served(session: QuizSession, question_id: str) -> bool:
    if question_id == session.current_question_id:
        return True
    if question_id in session.asked_question_ids:
        return True
    rounds = session.room_game.rounds if session.room_game else []
    return any(r.question_id == question_id for r in rounds)


def _answer_and_verdict(
    session: QuizSession, question_id: str, subject_id: str
) -> tuple[Optional[str], Optional[str]]:
    """What the player answered and how it was graded, from the session itself.

    Solo play keeps the text of the last graded answer and a verdict per
    question; a game together keeps each player's answer on its round."""
    if session.room_game is not None:
        pid = next(
            (p.participant_id for p in session.participants if p.user_id == subject_id),
            None,
        )
        for rnd in reversed(session.room_game.rounds):
            if rnd.question_id == question_id and pid in rnd.answers:
                ans = rnd.answers[pid]
                return ans.answer[:TEXT_MAX_CHARS], ans.result
        return None, None

    last = session.last_evaluation
    if last is not None and last.question_id == question_id:
        return last.submitted_text[:TEXT_MAX_CHARS], last.evaluation.result
    return None, session.question_results.get(question_id)


def _limit_error(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=429, detail={"code": code, "message": message})


@router.post(
    "/sessions/{session_id}/questions/{question_id}/report",
    response_model=QuestionReportResponse,
)
@limiter.limit("30/minute")
async def report_question(
    request: Request,
    session_id: str,
    question_id: str,
    body: QuestionReportRequest,
    background: BackgroundTasks,
    session_manager: SessionManager = Depends(get_session_manager),
    sessionmaker=Depends(get_auth_sessionmaker),
    analytics: AnalyticsRecorder = Depends(get_analytics),
    subject: AuthSubject = Depends(require_auth_or_grace),
):
    """Store (or replace) this account's report of one question in one quiz."""
    if sessionmaker is None:
        raise HTTPException(status_code=503, detail="Report storage unavailable")
    try:
        session = await session_manager.get_session(session_id)
        late = False
        if session is None:
            # A report queued offline can arrive after the quiz has expired.
            # Ended sessions stay on record, so it is checked the same way.
            session = await session_manager.get_ended_session(session_id)
            late = session is not None
        require_session_ownership(session, subject, session_id=session_id)  # #144
        return await _store_report(
            request,
            session,
            question_id,
            body,
            sessionmaker,
            analytics,
            subject,
            late,
            background,
        )
    except TRANSIENT_INFRA_ERRORS as exc:
        logger.warning("Transient error on question report (%s): %s", session_id, exc)
        raise HTTPException(
            status_code=503, detail="Temporary server issue, please retry"
        )


@router.post(
    "/rooms/{room_id}/questions/{question_id}/report",
    response_model=QuestionReportResponse,
)
@limiter.limit("30/minute")
async def report_room_question(
    request: Request,
    room_id: str,
    question_id: str,
    body: QuestionReportRequest,
    background: BackgroundTasks,
    rooms: Optional[RoomService] = Depends(get_rooms),
    sessionmaker=Depends(get_auth_sessionmaker),
    analytics: AnalyticsRecorder = Depends(get_analytics),
    subject: AuthSubject = Depends(require_auth_or_grace),
):
    """The same report as the session route, for a guest of a game together
    (#255): the guest's app knows the room, not the host's quiz. Only a current
    member may report; the room leads to the host's quiz, which then checks the
    question was asked there and holds the member's own answer."""
    subject_id, service = subject_or_401(subject), service_or_404(rooms)
    if sessionmaker is None:
        raise HTTPException(status_code=503, detail="Report storage unavailable")
    try:
        try:
            session, _ = await service.state(room_id, subject_id)
        except RoomError as e:
            raise_http(e)
        return await _store_report(
            request,
            session,
            question_id,
            body,
            sessionmaker,
            analytics,
            subject,
            False,
            background,
        )
    except TRANSIENT_INFRA_ERRORS as exc:
        logger.warning("Transient error on room question report (%s): %s", room_id, exc)
        raise HTTPException(
            status_code=503, detail="Temporary server issue, please retry"
        )


async def _store_report(
    request: Request,
    session: QuizSession,
    question_id: str,
    body: QuestionReportRequest,
    sessionmaker,
    analytics: AnalyticsRecorder,
    subject: AuthSubject,
    late: bool,
    background: BackgroundTasks,
) -> QuestionReportResponse:
    session_id = session.session_id
    if not _was_served(session, question_id):
        raise HTTPException(
            status_code=404,
            detail={
                "code": "question_not_in_quiz",
                "message": "This question was not part of this quiz",
            },
        )

    subject_id = subject.subject_id
    reasons = list(dict.fromkeys(body.reasons))
    text = (body.text or "").strip() or None
    player_answer, verdict = _answer_and_verdict(session, question_id, subject_id)
    channel = session_build_channel(session)
    app_version = (request.headers.get("X-App-Version") or "")[
        :APP_VERSION_MAX_CHARS
    ] or None
    now = utcnow()

    async with sessionmaker() as db:
        existing = (
            await db.execute(
                select(QuestionReport).where(
                    QuestionReport.subject_id == subject_id,
                    QuestionReport.question_id == question_id,
                )
            )
        ).scalar_one_or_none()

        if (
            existing is not None
            and existing.session_id == session_id
            and existing.reasons == reasons
            and existing.text == text
            and existing.screen == body.screen
        ):
            # A retry of a report already stored: same answer, nothing spent.
            return QuestionReportResponse(id=str(existing.id))

        recent = await db.scalar(
            select(func.count())
            .select_from(QuestionReport)
            .where(
                QuestionReport.subject_id == subject_id,
                QuestionReport.question_id != question_id,
                QuestionReport.updated_at >= now - timedelta(minutes=1),
            )
        )
        if recent >= MINUTE_LIMIT:
            raise _limit_error(
                "report_limit_minute", "Too many reports, please retry in a minute"
            )
        if existing is None:
            day_start = now.astimezone(timezone.utc).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            today = await db.scalar(
                select(func.count())
                .select_from(QuestionReport)
                .where(
                    QuestionReport.subject_id == subject_id,
                    QuestionReport.created_at >= day_start,
                )
            )
            if today >= DAILY_LIMIT:
                raise _limit_error(
                    "report_limit_daily", "Daily report limit reached, try tomorrow"
                )

        values = dict(
            session_id=session_id,
            language=session.language,
            app_version=app_version,
            build_channel=channel,
            screen=body.screen,
            game_kind=game_kind(session),
            reasons=reasons,
            text=text,
            player_answer=player_answer,
            verdict=verdict,
            late=late,
            updated_at=now,
        )
        # The unique (account, question) pair settles a race between two
        # sends: the second one becomes the replacement, never a duplicate.
        stmt = (
            pg_insert(QuestionReport)
            .values(
                id=uuid.uuid4(),
                subject_id=subject_id,
                question_id=question_id,
                created_at=now,
                **values,
            )
            .on_conflict_do_update(
                constraint="uq_question_reports_subject_question", set_=values
            )
            .returning(QuestionReport.id)
        )
        report_id = (await db.execute(stmt)).scalar_one()
        # 255.4: the third different account pulls the question from new
        # draws, in the same transaction as the report that made it three.
        pull = await record_pull_if_due(db, question_id, now)
        await db.commit()

    if pull is not None:
        # After the response: GitHub or the mail server being slow or down
        # must never fail or delay the player's report (the pull is stored).
        background.add_task(
            notify_pull,
            pull,
            getattr(request.app.state, "question_store", None),
            sessionmaker,
        )

    analytics.emit(
        "question_reported",
        subject_id=subject_id,
        session_id=session_id,
        properties={
            "question_id": question_id,
            "reasons": ",".join(reasons),
            "screen": body.screen,
            "game_kind": values["game_kind"],
            "has_text": text is not None,
            "answered": verdict not in (None, "skipped"),
            "language": session.language,
            "replaced": existing is not None,
        },
    )
    return QuestionReportResponse(id=str(report_id))
