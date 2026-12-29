"""Public, unauthenticated routes for trubbo.app: this week's fresh entertainment
questions (#223) and the counters of the daily web quiz (#220).

The static website (trubbo.app) rebuilds weekly in GitHub Actions and bakes
these into its question pages: read-only, no LLM calls. Only rows the
App Store app itself may serve are returned (selection lives in
``PgvectorQuestionStore.fresh_public_entertainment``) — custom-pack and
unreviewed rows must never leak through a door that needs no login.
"""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from quiz_shared.languages import servable_quiz_languages
from pydantic import BaseModel

from ...analytics.recorder import AnalyticsRecorder
from ...rate_limit import limiter
from ...retrieval.question_retriever import QuestionRetriever
from ..deps import get_analytics, get_question_retriever

router = APIRouter(prefix="/public", tags=["Public"])

_CACHE_CONTROL = "public, max-age=3600"


class FreshQuestion(BaseModel):
    id: str
    question: str
    answer: str
    explanation: str
    source_url: str
    created_at: str


class FreshQuestionsResponse(BaseModel):
    language: str
    questions: list[FreshQuestion]


def _display_answer(headline: str | None, correct: Any) -> str:
    """Headline answer when set, else the first correct answer (string or list)."""
    if headline and headline.strip():
        return headline.strip()
    if isinstance(correct, list):
        correct = correct[0] if correct else ""
    return str(correct)


@router.get("/fresh-questions", response_model=FreshQuestionsResponse)
@limiter.limit("30/minute")
async def fresh_questions(
    request: Request,
    response: Response,
    language: Literal["sk", "cs", "en", "uk"],
    limit: int = Query(10, ge=1, le=20),
    retriever: QuestionRetriever = Depends(get_question_retriever),
) -> FreshQuestionsResponse:
    if language not in servable_quiz_languages():
        # #231: a language that is not offered yet must not leak onto the
        # public website through this door, which needs no login.
        raise HTTPException(status_code=404, detail="Language not available")
    rows = await retriever.fresh_public_entertainment(language, limit)
    response.headers["Cache-Control"] = _CACHE_CONTROL
    return FreshQuestionsResponse(
        language=language,
        questions=[
            FreshQuestion(
                id=r["id"],
                question=r["question"],
                answer=_display_answer(r["headline_answer"], r["correct_answer"]),
                explanation=r["explanation"],
                source_url=r["source_url"],
                created_at=r["created_at"].isoformat(),
            )
            for r in rows
        ],
    )


@router.post("/web-daily", status_code=204)
@limiter.limit("30/minute")
async def web_daily(
    request: Request,
    step: Literal["opened", "finished", "shared", "store", "rated"],
    language: Literal["sk", "cs"],
    platform: Literal["ios", "other"],
    score: int | None = Query(None, ge=0, le=5),
    question_id: UUID | None = None,
    liked: bool | None = None,
    analytics: AnalyticsRecorder = Depends(get_analytics),
) -> None:
    """Count one step of the daily web quiz. Nothing about the visitor is stored.

    Query parameters and no body, so the page's ``sendBeacon`` needs no CORS
    preflight and still leaves when the visitor closes the page.
    """
    rated = step == "rated"
    analytics.emit(
        "web_daily",
        properties={
            "step": step,
            "language": language,
            "platform": platform,
            "score": score if step == "finished" else None,
            "question_id": str(question_id) if rated and question_id else None,
            "liked": liked if rated else None,
        },
    )
