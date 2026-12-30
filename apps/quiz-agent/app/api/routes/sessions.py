"""Session management and multiplayer endpoints."""

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import text

from ..deps import (
    CreateSessionRequest,
    SessionResponse,
    AddParticipantRequest,
    get_auth_sessionmaker,
    get_session_manager,
    get_token_service,
    require_auth_or_grace,
    session_to_response,
)
from quiz_shared.models.participant import Participant
from ... import app_switches
from ..session_auth import require_session_ownership
from ...auth.identity import AuthSubject, resolve_session_subject
from ...auth.tokens import TokenService
from ...client_capabilities import CAPABILITIES_HEADER, parse_capabilities
from ...config import get_settings
from ...extra_categories import check_extra_request
from ...family.rounds import build_channel, check_family_request
from ...family.topics import ROUND_SIZE
from ...session.manager import SessionManager
from ...rate_limit import limiter

logger = logging.getLogger(__name__)
router = APIRouter()


async def _require_pack_ownership(
    pack_id, subject_id, auth_sessionmaker
) -> tuple[int, str]:
    """Reject unless ``subject_id`` owns the custom pack ``pack_id``; return
    the pack's ``(target_count, language)`` — the cap on the session's length
    (#182, #200) and its language (#192: a pack is generated natively in the
    language it was ordered in, so it is always played in that language).

    Scoping a session to a ``pack_id`` both serves that pack's private, paid
    questions and bypasses the free monthly quota, so a client-supplied id must be
    authorized before it is trusted. Without this an authenticated caller could
    replay any pack id — their own (unmetered play) or a guessed/leaked one to read
    another user's paid pack: an IDOR plus a monetization bypass (#96 review).

    A ``question_packs`` row exists once the first batch of questions is
    persisted (#182 — the pack keeps filling while it is played) and carries the
    ordering subject's id (the same JWT ``sub`` space as ``subject_id``), so a row
    matching ``(id, user_id)`` is exactly the ownership predicate. Every failure —
    a malformed id, an un-verifiable (no-DB) environment, or simply no such owned
    pack — answers 404 (never 403) so a caller can neither probe which pack ids
    exist nor distinguish "not yours" from "absent"; the real reason is logged.
    """
    if auth_sessionmaker is None:
        # No auth DB → ownership is un-verifiable. Pack content lives in that same
        # Postgres, so this only happens in a DB-less dev/test env; fail closed.
        logger.warning(
            "Pack ownership unverifiable (no auth DB); denying pack=%s", pack_id
        )
        raise HTTPException(status_code=404, detail="Pack not found")
    try:
        pid = uuid.UUID(str(pack_id))
    except (ValueError, TypeError):
        raise HTTPException(status_code=404, detail="Pack not found")
    async with auth_sessionmaker() as db:
        result = await db.execute(
            text(
                "SELECT target_count, language FROM question_packs p "
                "WHERE id = :pid AND user_id = :uid "
                # #240 (founder 2026-11-18): a refunded pack is played by nobody.
                "AND NOT EXISTS (SELECT 1 FROM generation_orders o "
                "WHERE o.id = p.order_id AND o.status = 'refunded') LIMIT 1"
            ),
            {"pid": pid, "uid": subject_id},
        )
        row = result.first()
        if row is None:
            logger.warning(
                "Pack ownership denied: subject=%s pack=%s (absent or not owned)",
                subject_id,
                pack_id,
            )
            raise HTTPException(status_code=404, detail="Pack not found")
        return int(row[0]), str(row[1])


@router.post(
    "/sessions", response_model=SessionResponse, status_code=status.HTTP_201_CREATED
)
@limiter.limit("10/minute")
async def create_session(
    request: Request,
    body: CreateSessionRequest,
    session_manager: SessionManager = Depends(get_session_manager),
    token_service: TokenService = Depends(get_token_service),
    auth_sessionmaker=Depends(get_auth_sessionmaker),
):
    """Create a new quiz session.

    The subject the session is counted against is derived from the bearer token
    (issue #60.6) — not the client-supplied ``user_id`` — so changing the body
    field can no longer mint a fresh free bucket. During the legacy grace window
    a bearer-less request still falls back to ``body.user_id``.
    """
    subject = await resolve_session_subject(
        request, body.user_id, token_service, auth_sessionmaker
    )
    if subject.subject_id is None:
        # #89 fail-loud invariant: never create a session without a quota
        # subject — a user_id=None session short-circuits every quota gate.
        # resolve_session_subject already rejects the no-identity path; this
        # backstops any future caller that might not.
        raise HTTPException(status_code=401, detail="Authentication required")
    # #96 review — broken-access-control fix: a pack_id both unlocks private paid
    # content and bypasses the free quota, so verify the authenticated subject owns
    # it BEFORE creating the session — and outside the try below, whose broad
    # ``except`` would otherwise turn the 404 into a 500.
    max_questions = body.max_questions
    language = body.language
    difficulty = body.difficulty
    include_images = body.include_images
    family_topic = None
    if body.age_band:
        # #236 family round: one topic of the band; the server, not the
        # client, sets the round size, any difficulty within the band and
        # no images. Checked before the pack (a family round never is one)
        # and outside the try below, which would turn a 4xx into a 500.
        family_topic = await check_family_request(
            body, build_channel(request.headers), get_settings(), auth_sessionmaker
        )
        max_questions = ROUND_SIZE[body.age_band]
        difficulty = "random"
        include_images = False
    # #242: an extra key that is not on offer now (rotated out, switch off) is
    # refused up front, outside the try below (it would turn the 4xx into 500).
    await check_extra_request(
        body.categories or ([body.category] if body.category else []),
        language,
        get_settings(),
        auth_sessionmaker,
    )
    if body.pack_id:
        # #200 (founder, 2026-10-12): a pack plays as many questions as the
        # client's "questions per quiz" setting asks for — never more than the
        # pack holds. Replaying it continues with the questions not yet heard
        # (the client's history excludes them). Supersedes #182's "always the
        # whole pack".
        # #192: and it is played in the pack's own language — never translated
        # into the client's quiz language. The client reads it back from the
        # session for its voice stack.
        target_count, language = await _require_pack_ownership(
            body.pack_id, subject.subject_id, auth_sessionmaker
        )
        max_questions = min(body.max_questions, target_count)
    try:
        session = await session_manager.create_session(
            max_questions=max_questions,
            difficulty=difficulty,
            user_id=subject.subject_id,
            mode=body.mode,
            ttl_minutes=body.ttl_minutes,
        )
        session.language = language
        session.include_images = include_images
        session.include_sounds = body.include_sounds and await app_switches.is_on(
            get_settings(), auth_sessionmaker, "sound_questions_enabled"
        )
        session.include_emoji = await app_switches.is_on(
            get_settings(), auth_sessionmaker, "emoji_questions_enabled"
        )
        session.skip_local_questions = body.skip_local_questions
        # TestFlight builds may see pending_review questions (founder rule,
        # 2026-08-28); the value is whitelisted so a garbage header can never
        # widen the pool — anything but the exact literal stays App Store-safe.
        if request.headers.get("X-Build-Channel") == "testflight":
            session.build_channel = "testflight"
        # #185: opt-in response shapes for builds that understand them.
        session.client_capabilities = parse_capabilities(
            request.headers.get(CAPABILITIES_HEADER)
        )
        if body.category:
            session.category = body.category
        # #82: the retriever filters on preferred_categories — session.category
        # was never read there, so the pre-#82 picker was a silent no-op. Wire
        # both the new multi-select list and the legacy single field into it.
        if body.categories:
            session.preferred_categories = body.categories
        elif body.category:
            session.preferred_categories = [body.category]
        # #95: a pack id scopes the whole session to that custom pack (see the
        # retriever + quota bypass). Set last so it is authoritative.
        if body.pack_id:
            session.pack_id = body.pack_id
        if family_topic:
            # The topic rides on ``category`` too, so quiz_started carries it
            # (a ``family-`` prefix keeps these rounds out of player stats).
            session.age_band = body.age_band
            session.category = family_topic
            session.preferred_categories = [family_topic]
        await session_manager.update_session(session)
        return session_to_response(session)
    except Exception as e:
        logger.error("Failed to create session: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to create session")


@router.get("/sessions/{session_id}", response_model=SessionResponse)
async def get_session(
    session_id: str,
    session_manager: SessionManager = Depends(get_session_manager),
    subject: AuthSubject = Depends(require_auth_or_grace),
):
    """Get session state."""
    session = await session_manager.get_session(session_id)
    require_session_ownership(session, subject, session_id=session_id)  # #144
    return session_to_response(session)


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: str,
    session_manager: SessionManager = Depends(get_session_manager),
    subject: AuthSubject = Depends(require_auth_or_grace),
):
    """Delete a session."""
    # #144: load and authorize BEFORE mutating — otherwise a stranger's DELETE
    # destroys the session and only then learns it was not theirs.
    require_session_ownership(
        await session_manager.get_session(session_id), subject, session_id=session_id
    )
    await session_manager.delete_session(session_id)


@router.post("/sessions/{session_id}/extend", response_model=SessionResponse)
async def extend_session(
    session_id: str,
    session_manager: SessionManager = Depends(get_session_manager),
    minutes: int = 30,
    subject: AuthSubject = Depends(require_auth_or_grace),
):
    """Extend session expiry time."""
    require_session_ownership(
        await session_manager.get_session(session_id), subject, session_id=session_id
    )  # #144
    # #235.6: a zero/negative value used to expire the game it was meant to
    # extend (and answer 500), a huge one overflowed the date (500). Checked
    # here, not as a schema bound, so the published contract stays as it is;
    # the app always sends 30. Same ceiling as a new session's ``ttl_minutes``.
    if not 1 <= minutes <= 120:
        raise HTTPException(status_code=400, detail="minutes must be 1 to 120")
    success = await session_manager.extend_session(session_id, minutes)
    if not success:
        raise HTTPException(status_code=404, detail="Session not found")

    session = await session_manager.get_session(session_id)
    return session_to_response(session)


# Multiplayer


@router.post("/sessions/{session_id}/participants", response_model=Participant)
async def add_participant(
    session_id: str,
    request: AddParticipantRequest,
    session_manager: SessionManager = Depends(get_session_manager),
    subject: AuthSubject = Depends(require_auth_or_grace),
):
    """Add participant to multiplayer session.

    Owner-only for now (#144, founder decision 2026-08-06): the roster is managed
    by whoever created the session. A participant-scoped predicate belongs in
    ``require_session_ownership``, not in a conditional here.
    """
    require_session_ownership(
        await session_manager.get_session(session_id), subject, session_id=session_id
    )
    participant = await session_manager.add_participant(
        session_id=session_id,
        display_name=request.display_name,
        user_id=request.user_id,
    )
    if not participant:
        raise HTTPException(status_code=404, detail="Session not found")
    return participant


@router.delete(
    "/sessions/{session_id}/participants/{participant_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_participant(
    session_id: str,
    participant_id: str,
    session_manager: SessionManager = Depends(get_session_manager),
    subject: AuthSubject = Depends(require_auth_or_grace),
):
    """Remove participant from session (owner-only, see ``add_participant``)."""
    require_session_ownership(
        await session_manager.get_session(session_id), subject, session_id=session_id
    )  # #144
    success = await session_manager.remove_participant(session_id, participant_id)
    if not success:
        raise HTTPException(status_code=404, detail="Session or participant not found")
