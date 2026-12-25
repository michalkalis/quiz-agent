"""Miscellaneous endpoints: ElevenLabs tokens, usage/freemium, availability, health."""

import asyncio
import os
import logging
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import text

from ...auth.identity import AuthSubject
from ..deps import (
    ElevenLabsTokenResponse,
    QuestionAvailabilityRequest,
    QuestionAvailabilityResponse,
    UsageResponse,
    get_asked_history,
    get_auth_sessionmaker,
    get_question_retriever,
    get_usage_caps,
    get_usage_tracker,
    require_auth_or_grace,
)
from ...retrieval.question_retriever import QuestionRetriever
from ...usage import voice_only as voice_only_model
from ...usage.tracker import UsageTracker
from ...usage.caps import STT_TOKENS, DailyCapExceeded, UsageCaps
from ...config import get_settings
from ...extra_categories import check_extra_request, exhausted_error, only_extra
from ...asked_history import server_exclusions
from ...rate_limit import limiter
from quiz_shared.models.session import QuizSession

logger = logging.getLogger(__name__)
router = APIRouter()

# Below this many remaining ElevenLabs credits, realtime Scribe sessions fail
# mid-stream, so we refuse to mint tokens (clients then use batch Whisper).
ELEVENLABS_MIN_CREDITS = 500


@router.post("/elevenlabs/token", response_model=ElevenLabsTokenResponse)
@limiter.limit("10/minute")
async def get_elevenlabs_token(
    request: Request,
    subject: AuthSubject = Depends(require_auth_or_grace),
    usage_caps: UsageCaps = Depends(get_usage_caps),
):
    """Generate a single-use ElevenLabs token for realtime STT.

    #208.8: kept for old builds only. Since #208 the app uses no ElevenLabs
    STT (answers and dictation go through OpenAI on the server); 1.0 and the
    1.1 build in review still fetch this token. Remove once no live build
    calls it.

    Auth + rate-limited (#65): this mints a real, billable ElevenLabs realtime
    token, so it was the clearest budget-drain vector — previously open with no
    limit. `require_auth_or_grace` blocks anonymous callers (once grace is off) and the
    10/min cap bounds abuse per client IP. #207.13 adds a per-account daily
    cap; over it the 429 makes iOS record the answer in batch mode instead.
    """
    import httpx

    api_key = os.environ.get("ELEVENLABS_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="ElevenLabs STT not configured (missing ELEVENLABS_API_KEY)",
        )
    try:
        await usage_caps.consume(
            subject.subject_id, STT_TOKENS, 1, get_settings().daily_cap_stt_tokens
        )
    except DailyCapExceeded as exc:
        raise exc.http_error() from exc
    # #207.13: the service spent today's ElevenLabs budget. Same refusal as an
    # empty quota below, so iOS records in batch mode (OpenAI recogniser).
    budget = getattr(request.app.state, "elevenlabs_budget", None)
    if budget is not None and await budget.exhausted():
        raise HTTPException(status_code=503, detail="ElevenLabs STT quota exhausted")

    try:
        async with httpx.AsyncClient() as client:
            # Quota pre-check (2026-09-20 outage): with the credit pool exhausted,
            # ElevenLabs still mints tokens but the realtime Scribe socket then
            # fails mid-stream, which the iOS client cannot recover from. Refusing
            # the token here makes the client's streaming setup fail loudly and
            # drop to the batch Whisper path, so voice answers keep working.
            try:
                sub = await client.get(
                    "https://api.elevenlabs.io/v1/user/subscription",
                    headers={"xi-api-key": api_key},
                    timeout=5.0,
                )
                sub.raise_for_status()
                sub_data = sub.json()
                remaining = sub_data.get("character_limit", 0) - sub_data.get(
                    "character_count", 0
                )
                if remaining < ELEVENLABS_MIN_CREDITS:
                    logger.warning(
                        "ElevenLabs quota nearly exhausted (%d credits left); "
                        "refusing realtime STT token so clients fall back to Whisper",
                        remaining,
                    )
                    raise HTTPException(
                        status_code=503,
                        detail="ElevenLabs STT quota exhausted",
                    )
            except HTTPException:
                raise
            except Exception as e:
                # Quota check is best-effort — never block token minting on it.
                logger.warning("ElevenLabs subscription check failed: %s", e)

            response = await client.post(
                "https://api.elevenlabs.io/v1/single-use-token/realtime_scribe",
                headers={"xi-api-key": api_key},
                timeout=10.0,
            )
            response.raise_for_status()
            data = response.json()

        return ElevenLabsTokenResponse(token=data["token"])

    except HTTPException:
        raise
    except httpx.HTTPStatusError as e:
        logger.error(
            "ElevenLabs token mint failed: upstream %s: %s",
            e.response.status_code,
            e.response.text,
        )
        raise HTTPException(
            status_code=502,
            detail=f"ElevenLabs API error: {e.response.status_code}",
        )
    except Exception as e:
        logger.error("Failed to get ElevenLabs token: %s", e, exc_info=True)
        raise HTTPException(
            status_code=502,
            detail="Failed to get ElevenLabs token",
        )


# Usage / Freemium


# Unset = absent: the voice-only fields (#256 task 256.5b) ride only on
# requests on that model; every other field is always set.
@router.get(
    "/usage/me", response_model=UsageResponse, response_model_exclude_unset=True
)
async def get_usage(
    subject: AuthSubject = Depends(require_auth_or_grace),
    usage_tracker: UsageTracker = Depends(get_usage_tracker),
):
    """Usage stats for the bearer subject (questions used, limit, reset time).

    The subject is derived server-side from the bearer token — the same
    identity every write path (session create, RC webhook grants,
    ``/entitlements/sync``) is keyed on. The retired ``/usage/{user_id}``
    variant read whatever id the client put in the path, so the app displayed
    a different account than the one purchases landed on (#96 P1).
    """
    if usage_tracker is None:
        raise HTTPException(status_code=503, detail="Usage tracking unavailable")
    if not subject.subject_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    return await usage_tracker.get_usage(
        subject.subject_id,
        voice_only=await voice_only_model.applies(usage_tracker),
    )


# Corpus availability (pre-flight)


@router.post("/questions/availability", response_model=QuestionAvailabilityResponse)
@limiter.limit("20/minute")
async def get_question_availability(
    request: Request,
    body: QuestionAvailabilityRequest,
    question_retriever: QuestionRetriever = Depends(get_question_retriever),
    usage_tracker: Optional[UsageTracker] = Depends(get_usage_tracker),
    subject: AuthSubject = Depends(require_auth_or_grace),
    auth_sessionmaker=Depends(get_auth_sessionmaker),
):
    """How many unseen questions this configuration still has (#174 finding 1).

    A 10-question quiz that ended after 3 is the bug this exists to prevent: the
    retriever ran out of unseen questions and `flow.process_answer` silently
    finished the session. The client now asks first and can offer a shorter set
    or a history reset instead of promising a length it cannot deliver.

    Read-only and cheap on purpose — one COUNT, no embedding call, no LLM — so
    it can sit on the tap-to-start path of the quiz hot path.
    """
    # A throwaway session is the input `_build_metadata_filters` takes, and
    # routing through it is what keeps this count honest: the eligibility can
    # never drift from what the retriever actually serves with. Not persisted.
    await check_extra_request(
        body.categories or ([body.category] if body.category else []),
        body.language,
        get_settings(),
        auth_sessionmaker,
    )
    probe = QuizSession(
        session_id="availability-probe",
        max_questions=body.requested_count,
        current_difficulty=body.difficulty,
        language=body.language,
        include_images=body.include_images,
        skip_local_questions=body.skip_local_questions,
        category=body.category,
        preferred_categories=body.categories
        or ([body.category] if body.category else []),
    )
    # Same header contract as session creation: TestFlight installs may also see
    # pending_review questions, so their count must include them or the alert
    # would under-report against the corpus they will be served from.
    if request.headers.get("X-Build-Channel") == "testflight":
        probe.build_channel = "testflight"

    # #256: the server's own memory of this player joins the phone's list.
    probe.server_excluded_ids = await server_exclusions(
        get_asked_history(request), probe, subject_ids=[subject.subject_id]
    )
    available = await question_retriever.count_available(
        probe,
        client_excluded_ids=body.excluded_question_ids,
        requested_count=body.requested_count,
    )
    # #242: an extra-only request that has nothing unplayed left gets the
    # coded end instead of the shorter-set / history-reset offer (the player
    # ran out of one category, not of the library).
    if only_extra(probe.preferred_categories) and available == 0:
        raise exhausted_error()
    limited_by = None
    if available < body.requested_count:
        limited_by = "corpus"

    # #180 track C (a): the free quota bounds the set the same way the corpus
    # does. A free user with 5 questions left who asks for 10 is offered 5 up
    # front (founder 2026-09-21) instead of hitting the wall mid-quiz. Trubbo
    # Plus subscribers are bounded the same way by their 1,000 a month (#199);
    # only the legacy ``is_premium`` flag reports no limit. Pack credits extend
    # the count because ``record_question`` spends the monthly allowance first,
    # then credits.
    # Custom packs never reach this probe (the client skips it for ``pack_id``).
    # #256 task 256.5b: no question limit on the voice-only model.
    if (
        usage_tracker is not None
        and subject.subject_id
        and not await voice_only_model.applies(usage_tracker)
    ):
        usage = await usage_tracker.get_usage(subject.subject_id)
        if usage["questions_limit"] is not None:
            # A refund clawback can leave the balance negative; the quota gate
            # treats <= 0 as "no credits" and still serves the free allowance,
            # so the probe must not subtract the debt from it (#240).
            quota = usage["remaining"] + max(0, usage["credit_balance"])
            if quota <= available and quota < body.requested_count:
                available, limited_by = quota, "quota"

    return QuestionAvailabilityResponse(
        available=available,
        requested=body.requested_count,
        sufficient=available >= body.requested_count,
        limited_by=limited_by,
    )


# Health


@router.get("/health")
async def health_check(sessionmaker=Depends(get_auth_sessionmaker)):
    """Health check endpoint — gates Fly's rollback, so it must actually probe
    the DB (previously a static dict, so a deploy against an unreachable
    Postgres passed the gate). Cheap ``SELECT 1`` with a short timeout; 503
    fail-loud on error/timeout, same auth sessionmaker the rest of the app
    already depends on (no separate DB-probing logic to maintain)."""
    if sessionmaker is not None:
        try:
            async with sessionmaker() as session:
                await asyncio.wait_for(session.execute(text("SELECT 1")), timeout=3.0)
        except Exception as e:
            logger.error("Health check DB probe failed: %s", e)
            raise HTTPException(
                status_code=503,
                detail=f"Database unreachable: {e}",
            )

    return {
        "status": "healthy",
        "service": "quiz-agent",
        "timestamp": datetime.now().isoformat(),
    }
