"""Account/identity domain service for the auth routes (issues #60/#61).

DB-touching transactional logic extracted verbatim from ``app.api.routes.auth``
(backend architecture review 2026-07-18, God-module finding): identity minting
(anon bootstrap), the refresh-time profile read, account resolution, the GDPR
erasure statements, the usage-history read, and the best-effort Apple-grant
revoke. The HTTP route keeps request parsing, auth checks, and orchestration.

Transaction boundaries are unchanged: the bootstrap helpers own their whole
session/commit exactly as they did in the route; ``erase_account`` and the read
helpers run in the caller's session and the caller commits. Error mapping is
preserved exactly, so these helpers raise ``fastapi.HTTPException`` directly.
"""

from __future__ import annotations

import base64
import logging
import uuid
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import (
    AskedQuestion,
    AnalyticsEvent,
    AnonymousIdentity,
    DailyChallengePlay,
    DailyCrewRemoval,
    DailyUsage,
    Feedback,
    PlayerRecap,
    QuestionReport,
    RefreshToken,
    SharedQuiz,
    SharedQuizResult,
    UsageCounter,
    User,
)
from ..usage.tracker import _month_start
from .app_attest import AppAttestError
from .apple_oauth import AppleOAuthClient, AppleOAuthError
from .apple_secrets import AppleTokenCipher
from .identity import AuthSubject

logger = logging.getLogger(__name__)


async def bootstrap_plain(sessionmaker, refresh_store) -> tuple[str, str]:
    """Mint a fresh identity with no App Attest gate (Part A behaviour)."""
    anon_id = str(uuid.uuid4())
    async with sessionmaker() as session:
        session.add(AnonymousIdentity(anon_id=anon_id))
        issued = await refresh_store.issue(session, anon_id)
        await session.commit()
    logger.info("Anon bootstrap: minted identity %s (unattested)", anon_id)
    return anon_id, issued.raw_token


async def bootstrap_with_attestation(
    attest_service, sessionmaker, refresh_store, body
) -> tuple[str, str]:
    """First launch: verify the attestation, mint the identity, and bind the key
    to it — identity row, key binding, and first refresh token in one commit."""
    try:
        attestation = base64.b64decode(body.attestation)
    except Exception:
        raise HTTPException(status_code=400, detail="Malformed attestation")

    async with sessionmaker() as session:
        try:
            key = await attest_service.verify_attestation(
                body.key_id, attestation, body.challenge, session=session
            )
        except AppAttestError:
            # Never leak which check failed (challenge/cert/nonce/env/keyId).
            raise HTTPException(status_code=401, detail="Attestation rejected")
        if key.anon_id is not None:
            # The key was attested and bound before (client retry after a crash
            # mid-bootstrap): honour the existing 1:1 binding — re-issue for the
            # bound identity instead of minting a second one for the same key.
            anon_id = key.anon_id
        else:
            anon_id = str(uuid.uuid4())
            key.anon_id = anon_id
            session.add(AnonymousIdentity(anon_id=anon_id))
        issued = await refresh_store.issue(session, anon_id)
        await session.commit()

    logger.info("Anon bootstrap: minted identity %s (attested)", anon_id)
    return anon_id, issued.raw_token


async def bootstrap_with_assertion(
    attest_service, sessionmaker, refresh_store, body
) -> tuple[str, str]:
    """Re-bootstrap: verify the assertion against the stored key (advancing its
    counter) and re-issue tokens for the identity that key is already bound to."""
    try:
        assertion = base64.b64decode(body.assertion)
    except Exception:
        raise HTTPException(status_code=400, detail="Malformed assertion")

    try:
        key = await attest_service.verify_assertion(
            body.key_id, assertion, body.challenge
        )
    except AppAttestError:
        raise HTTPException(status_code=401, detail="Assertion rejected")

    if key.anon_id is None:
        # Attested key that was never bound to an identity — nothing to re-issue.
        raise HTTPException(status_code=401, detail="Assertion rejected")

    anon_id = key.anon_id
    async with sessionmaker() as session:
        issued = await refresh_store.issue(session, anon_id)
        await session.commit()

    logger.info("Anon bootstrap: re-issued identity %s (assertion)", anon_id)
    return anon_id, issued.raw_token


async def resolve_account(subject: AuthSubject, session: AsyncSession) -> User:
    """Resolve an authenticated subject to its ``users`` row, or reject.

    The account endpoints act on a real account, so the bearer's subject must be a
    ``users.id`` (minted by Sign in with Apple). A missing/invalid bearer is 401; an
    *authenticated* anonymous or legacy subject simply has no account → 404 (it is
    asking about itself, so distinguishing the two leaks nothing)."""
    if not subject.authenticated or not subject.subject_id:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        user_id = uuid.UUID(subject.subject_id)
    except ValueError:
        # A non-UUID subject (e.g. a legacy ``dev_…`` id) is never a users.id.
        raise HTTPException(status_code=404, detail="Account not found")
    user = (
        await session.execute(select(User).where(User.id == user_id))
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="Account not found")
    return user


async def resolve_anonymous(
    subject: AuthSubject, session: AsyncSession
) -> Optional[AnonymousIdentity]:
    """The caller's anonymous identity, or None when the bearer is not an anon.

    Anonymous users have a server-side identity (and data) from first launch, so
    GDPR erasure / App Store 5.1.1(v) deletion and the Art. 20 export must work
    without signing in.

    A ``users.id`` is never an anon, even though starting a quiz upserts an
    identity row for it too (``identity._touch_identity`` runs for every bearer):
    without this check a signed-in player's deletion took the anon branch and
    left the account alive (#239)."""
    if not subject.authenticated or not subject.subject_id:
        return None
    anon = (
        await session.execute(
            select(AnonymousIdentity).where(
                AnonymousIdentity.anon_id == subject.subject_id
            )
        )
    ).scalar_one_or_none()
    if anon is None or await _is_account_id(session, subject.subject_id):
        return None
    return anon


async def _is_account_id(session: AsyncSession, subject_id: str) -> bool:
    try:
        user_id = uuid.UUID(subject_id)
    except ValueError:
        return False  # e.g. a legacy ``dev_…`` id is never a users.id
    return (
        await session.execute(select(User.id).where(User.id == user_id))
    ).first() is not None


async def erase_account(session: AsyncSession, user: User) -> list[str]:
    """Erase the account's local data in the caller's transaction (GDPR Art. 17).

    The ``users`` row, its ``daily_usage`` and ``analytics_events`` (keyed on ``subject_id`` == ``users.id``)
    and its ``refresh_tokens`` (filtered on ``anon_id`` == ``users.id`` — migration
    0004 dropped the cascade, so these go explicitly). The merged anonymous trail
    is de-linked by nulling ``upgraded_to_user_id``; the leftover anon row is then
    an unlinked random id (not personal data) and, unlike deleting it, the
    device's App Attest key binding is left intact.

    In-app ``feedback`` rows are deleted outright (screenshot, dictation audio,
    logs, free text). Custom pack orders and their packs stay for refunds and
    accounting but are unlinked (see ``_unlink_pack_orders``). Purchase records
    (``subscription``, ``credit_ledger``, ``revoked_transactions``) are kept
    untouched: accounting/refund law requires them. Quiz sessions and ratings
    are unlinked by the route in the same transaction
    (``SessionManager.forget_user``). The caller commits.

    Sign-in does not re-key feedback, analytics or sessions (pack orders it does,
    #217.2, but one bought while signed out may still wait for the next sign-in),
    so what the person produced *before* signing in still sits under the linked
    anon ids.
    Those trails are erased the same way, or de-linking would leave them behind.
    Returns every subject id erased (account + linked anons) for the route's
    ratings-store unlink."""
    user_id = str(user.id)
    anon_ids = await linked_anon_ids(session, user_id)
    await _preserve_month_usage_on_anons(session, user_id, anon_ids)
    await session.execute(delete(DailyUsage).where(DailyUsage.subject_id == user_id))
    # #207.13 cost-cap counters (today's only). The linked anons keep theirs,
    # like their month usage above: the device stays bound to them.
    await session.execute(
        delete(UsageCounter).where(UsageCounter.subject_id == user_id)
    )
    subject_ids = [user_id, *anon_ids]
    await _erase_personal_trail(session, subject_ids)
    await session.execute(delete(RefreshToken).where(RefreshToken.anon_id == user_id))
    await session.execute(
        update(AnonymousIdentity)
        .where(AnonymousIdentity.upgraded_to_user_id == user_id)
        .values(upgraded_to_user_id=None)
    )
    # The row starting a quiz upserted under the account's own id (#239): it
    # names the deleted account and no device key is bound to it.
    await session.execute(
        delete(AnonymousIdentity).where(AnonymousIdentity.anon_id == user_id)
    )
    await session.execute(delete(User).where(User.id == user.id))
    return subject_ids


async def erase_anonymous(session: AsyncSession, anon_id: str) -> None:
    """Erase an anonymous user's data in the caller's transaction (GDPR Art. 17).

    Same trail as an account erasure (feedback, analytics, pack orders unlinked)
    plus the anon's refresh tokens; the route unlinks sessions and ratings. The
    ``anonymous_identities`` row and the *current month's* ``daily_usage`` stay,
    for the reason ``_preserve_month_usage_on_anons`` gives: the device's App
    Attest key stays bound to this anon, so dropping the counters would make
    erase→re-bootstrap a free quota reset. Older usage rows go. Purchase
    records stay (accounting). The caller commits."""
    await _erase_personal_trail(session, [anon_id])
    await session.execute(
        delete(DailyUsage).where(
            DailyUsage.subject_id == anon_id, DailyUsage.usage_date < _month_start()
        )
    )
    await session.execute(delete(RefreshToken).where(RefreshToken.anon_id == anon_id))


async def _erase_personal_trail(session: AsyncSession, subject_ids: list[str]) -> None:
    """Delete feedback, analytics events, recap snapshots, daily challenge plays (their answers
    cascade) shared quizzes / results and crew removals, and unlink pack orders for each id. A deleted play drops out of
    that day's crowd numbers too."""
    await session.execute(
        delete(AnalyticsEvent).where(AnalyticsEvent.subject_id.in_(subject_ids))
    )
    await session.execute(
        delete(DailyChallengePlay).where(DailyChallengePlay.subject_id.in_(subject_ids))
    )
    await session.execute(delete(Feedback).where(Feedback.user_id.in_(subject_ids)))
    await session.execute(
        delete(PlayerRecap).where(PlayerRecap.subject_id.in_(subject_ids))
    )
    # #232: their shared quizzes (friends' results on them cascade) and their
    # results on others' — both show a name and a score to other players.
    await session.execute(
        delete(SharedQuiz).where(SharedQuiz.sender_subject_id.in_(subject_ids))
    )
    await session.execute(
        delete(SharedQuizResult).where(SharedQuizResult.subject_id.in_(subject_ids))
    )
    # #239: crew removals, both who they removed and who removed them.
    await session.execute(
        delete(DailyCrewRemoval).where(
            DailyCrewRemoval.subject_id.in_(subject_ids)
            | DailyCrewRemoval.removed_subject_id.in_(subject_ids)
        )
    )
    # #255: question reports carry the player's own words and answer.
    await session.execute(
        delete(QuestionReport).where(QuestionReport.subject_id.in_(subject_ids))
    )
    # #256: which questions they were served is personal data too.
    await session.execute(
        delete(AskedQuestion).where(AskedQuestion.subject_id.in_(subject_ids))
    )
    for subject_id in subject_ids:
        await _unlink_pack_orders(session, subject_id)


async def linked_anon_ids(session: AsyncSession, user_id: str) -> list[str]:
    return list(
        (
            await session.execute(
                select(AnonymousIdentity.anon_id).where(
                    AnonymousIdentity.upgraded_to_user_id == user_id
                )
            )
        )
        .scalars()
        .all()
    )


async def _unlink_pack_orders(session: AsyncSession, user_id: str) -> None:
    """Unlink the account's custom pack orders and packs (quiz-pack-api tables in
    the same Postgres; Core ``text()`` so quiz-agent never imports pack-api models).

    The rows stay, text included (founder decision 2026-10-07): an order is the
    purchase's accounting/refund record and the pack is what was delivered for
    it. Only ``user_id`` is nulled (nullable on both tables). A nulled pack owner
    also makes the pack unplayable for everyone, since the play-time ownership
    check is ``user_id = :subject``."""
    params = {"uid": user_id}
    await session.execute(
        text("UPDATE question_packs SET user_id = NULL WHERE user_id = :uid"),
        params,
    )
    await session.execute(
        text("UPDATE generation_orders SET user_id = NULL WHERE user_id = :uid"),
        params,
    )


async def _preserve_month_usage_on_anons(
    session: AsyncSession, user_id: str, anon_ids: list[str]
) -> None:
    """Carry the account's *current calendar month* question counts back onto its
    linked anonymous identities before the GDPR erasure drops its usage rows.

    Anti-abuse guard: the device's App Attest key stays bound to its anon, so
    after the delete the very next bootstrap returns the device to that subject —
    if the consumed count died with the account, delete→re-bootstrap would be a
    free quota reset. The window must match the quota window the gate reads
    (``UsageTracker._read_month`` sums every row since ``_month_start()``);
    carrying only today's row left every earlier day of the month unprotected,
    which is a full free allotment per day. Rows are kept per day (GREATEST, so
    it can only tighten), on ids that are random and, after the de-link below,
    no longer connected to the person — GDPR-minimal fraud prevention, not
    retained account data. ``is_premium`` is deliberately NOT carried over: the
    entitlement dies with the account."""
    month_rows = (
        (
            await session.execute(
                select(DailyUsage).where(
                    DailyUsage.subject_id == user_id,
                    DailyUsage.usage_date >= _month_start(),
                    DailyUsage.questions_count > 0,
                )
            )
        )
        .scalars()
        .all()
    )
    if not month_rows:
        return
    for anon_id in anon_ids:
        for row in month_rows:
            await session.execute(
                pg_insert(DailyUsage)
                .values(
                    subject_id=anon_id,
                    usage_date=row.usage_date,
                    questions_count=row.questions_count,
                    is_premium=False,
                )
                .on_conflict_do_update(
                    index_elements=["subject_id", "usage_date"],
                    set_={
                        "questions_count": func.greatest(
                            DailyUsage.questions_count, row.questions_count
                        )
                    },
                )
            )


async def usage_history(session: AsyncSession, subject_id: str) -> list[DailyUsage]:
    """The subject's full per-day usage rows, oldest first (GDPR Art. 20 export).

    For an account this already covers its pre-sign-in usage: sign-in sums the
    linked anon's rows into the account's (``merge_anonymous_identity``), so
    adding the anon rows again would double-count."""
    return list(
        (
            await session.execute(
                select(DailyUsage)
                .where(DailyUsage.subject_id == subject_id)
                .order_by(DailyUsage.usage_date)
            )
        )
        .scalars()
        .all()
    )


async def revoke_apple_grant(
    oauth_client: Optional[AppleOAuthClient],
    cipher: Optional[AppleTokenCipher],
    encrypted: Optional[bytes],
    user_id: str,
    *,
    client_id: Optional[str] = None,
) -> None:
    """Best-effort Apple token revoke for a just-deleted account (F4).

    ``client_id`` is the app that obtained the token (#234); None = primary.

    Never raises: the GDPR delete already committed, so neither a missing refresh
    token, an unconfigured client, a decrypt error, nor an Apple outage may undo it.
    Every non-revoke is logged loudly rather than swallowed silently."""
    if encrypted is None:
        # Apple did not return a refresh token at sign-in, and /auth/revoke requires
        # a token — there is nothing to revoke. The no-token path (F10): skip + log.
        logger.info(
            "Account %s had no stored Apple refresh token — skipping revoke "
            "(no-token, F10).",
            user_id,
        )
        return
    if oauth_client is None or cipher is None:
        logger.warning(
            "Apple revoke unavailable (client/cipher unconfigured) for deleted "
            "account %s — local delete stands (F4).",
            user_id,
        )
        return
    try:
        await oauth_client.revoke(cipher.decrypt(encrypted), client_id=client_id)
        logger.info("Revoked Apple grant for deleted account %s.", user_id)
    except AppleOAuthError:
        logger.warning(
            "Apple revoke failed for deleted account %s — local delete stands (F4).",
            user_id,
        )
    except Exception:  # decrypt error, etc. — must never reverse the GDPR delete
        logger.exception(
            "Unexpected error revoking Apple grant for deleted account %s — local "
            "delete stands (F4).",
            user_id,
        )
