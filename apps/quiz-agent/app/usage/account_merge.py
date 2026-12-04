"""Anonymous→account fold for Sign in with Apple (decision F3, issues #61/#93).

Sibling to ``rc_service`` — the sign-in-side counterpart of the webhook-side
subscription/credit writes. Extracted verbatim from ``app.api.routes.auth``
(backend architecture review 2026-07-18): the ``users`` upsert, the row-locked
identity merge (usage summing, subscription/credit folding). All helpers run in
the caller's session/transaction — the sign-in route owns the commit. An anon
linked to another account is left alone (#240), so nothing here raises.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import case, delete, literal, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import (
    AnonymousIdentity,
    AskedQuestion,
    CreditLedger,
    DailyChallengePlay,
    DailyUsage,
    RefreshToken,
    Subscription,
    User,
)

# player_recaps (#213.3) are deliberately not re-keyed here: /me/recaps reads the
# account's and its linked anon ids' snapshots together, so sign-in needs no merge.
from .subscription_state import SubscriptionState, merge_subscription_rows


async def upsert_apple_user(
    session: AsyncSession,
    *,
    apple_sub: str,
    encrypted_refresh: Optional[bytes],
    refresh_client_id: Optional[str] = None,
) -> User:
    """Find the account for ``apple_sub`` or create it.

    Never persists email or name (GDPR data minimisation, founder 2026-10-07):
    nothing uses them, so they are deliberately not parameters. The encrypted
    Apple refresh token is refreshed whenever Apple returns a new one, together
    with ``refresh_client_id``, the app that obtained it (#234): the revoke at
    account deletion must authenticate as that same client."""
    user = (
        await session.execute(select(User).where(User.apple_sub == apple_sub))
    ).scalar_one_or_none()
    if user is None:
        try:
            # Savepoint: two concurrent first sign-ins for the same apple_sub can
            # both pass the None-check and race on the UNIQUE(apple_sub) insert —
            # the loser re-reads the winner's row (and falls through to the
            # update-fields path below) instead of surfacing a 500.
            async with session.begin_nested():
                user = User(
                    apple_sub=apple_sub,
                    apple_refresh_token_encrypted=encrypted_refresh,
                    apple_refresh_token_client_id=(
                        refresh_client_id if encrypted_refresh is not None else None
                    ),
                )
                session.add(user)
                await session.flush()  # populate user.id for merge + token issue
            return user
        except IntegrityError:
            user = (
                await session.execute(select(User).where(User.apple_sub == apple_sub))
            ).scalar_one()
    if encrypted_refresh is not None:
        user.apple_refresh_token_encrypted = encrypted_refresh
        user.apple_refresh_token_client_id = refresh_client_id
    return user


async def merge_anonymous_identity(
    session: AsyncSession, anon_id: str, user_id: str
) -> None:
    """Fold an anonymous identity's usage into the account, exactly once (F3).

    Guarded by ``anonymous_identities.upgraded_to_user_id``: already this user →
    only the subscription fold and ``rekey_purchases`` run again; a different
    user → nothing at all (the anon belongs elsewhere, #240). The
    anon's ``daily_usage`` rows (keyed on ``subject_id``) are **summed** into the
    account's rows (``is_premium`` OR-ed) — sum, not max, so signing in cannot
    reset the freemium limit. The anon's own rows are **kept** (frozen — nothing
    increments them while the device holds a user-subject bearer): the device's
    App Attest key stays bound to this anon for life, so sign-out or account
    deletion returns the device to this subject — if its counters were dropped
    here, that return trip would be a free daily-limit reset. The anon's
    still-live refresh tokens are revoked so the upgraded identity cannot keep
    minting anon access tokens against a separate usage bucket. Row-locked to
    serialise concurrent sign-ins on the same anon."""
    anon = (
        await session.execute(
            select(AnonymousIdentity)
            .where(AnonymousIdentity.anon_id == anon_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if anon is None:
        return  # bearer named a subject with no identity row — nothing to merge
    if anon.upgraded_to_user_id is not None:
        if anon.upgraded_to_user_id != user_id:
            # A second Apple ID on a device linked to another account (#240,
            # founder 2026-11-18): it signs in to its own clean account and
            # nothing moves; what the device bought signed out stays the first
            # account's.
            return
        # Usage is already folded (once per anon), but a device that signed out
        # returns to this same anon and can buy again before signing back in,
        # a subscription included (#239).
        await _fold_subscription(session, anon_id, user_id)
        await rekey_purchases(session, anon_id, user_id)
        return

    anon_rows = (
        (
            await session.execute(
                select(DailyUsage).where(DailyUsage.subject_id == anon_id)
            )
        )
        .scalars()
        .all()
    )
    for row in anon_rows:
        existing = (
            await session.execute(
                select(DailyUsage).where(
                    DailyUsage.subject_id == user_id,
                    DailyUsage.usage_date == row.usage_date,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            session.add(
                DailyUsage(
                    subject_id=user_id,
                    usage_date=row.usage_date,
                    questions_count=row.questions_count,
                    tts_chars=row.tts_chars,
                    voice_answers=row.voice_answers,
                    is_premium=row.is_premium,
                )
            )
        else:
            existing.questions_count += row.questions_count  # SUM (F3, not max)
            existing.tts_chars += row.tts_chars
            existing.voice_answers += row.voice_answers  # SUM, same as questions
            existing.is_premium = existing.is_premium or row.is_premium  # OR (F3)

    await _fold_subscription(session, anon_id, user_id)
    await _fold_daily_challenges(session, anon_id, user_id)
    await fold_asked_history(session, anon_id, user_id)

    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.anon_id == anon_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(timezone.utc))
    )

    anon.upgraded_to_user_id = user_id
    await rekey_purchases(session, anon_id, user_id)


async def _fold_daily_challenges(
    session: AsyncSession, anon_id: str, user_id: str
) -> None:
    """#205: the anon's daily challenge plays move to the account, so a
    challenge played before sign-in still counts as played. On a date the
    account already played, the anon's play stays where it is (still in that
    day's crowd, erased with the account through the linked anon id)."""
    account_dates = select(DailyChallengePlay.challenge_date).where(
        DailyChallengePlay.subject_id == user_id
    )
    await session.execute(
        update(DailyChallengePlay)
        .where(
            DailyChallengePlay.subject_id == anon_id,
            DailyChallengePlay.challenge_date.not_in(account_dates),
        )
        .values(subject_id=user_id)
    )


async def fold_asked_history(session: AsyncSession, anon_id: str, user_id: str) -> None:
    """#256: the anon's asked-question history moves to the account, so the
    questions a player heard before signing in are still never repeated. A
    question both already have keeps the newer ``asked_at``. Reads follow the
    person across the account and its linked anon ids (``person_ids``), so a
    device that signs out again keeps its history too."""
    moved = select(
        literal(user_id), AskedQuestion.question_id, AskedQuestion.asked_at
    ).where(AskedQuestion.subject_id == anon_id)
    stmt = pg_insert(AskedQuestion).from_select(
        ["subject_id", "question_id", "asked_at"], moved
    )
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=["subject_id", "question_id"],
            set_={
                "asked_at": case(
                    (
                        stmt.excluded.asked_at > AskedQuestion.asked_at,
                        stmt.excluded.asked_at,
                    ),
                    else_=AskedQuestion.asked_at,
                )
            },
        )
    )
    await session.execute(
        delete(AskedQuestion).where(AskedQuestion.subject_id == anon_id)
    )


def _sub_state(row: Subscription) -> SubscriptionState:
    return SubscriptionState(
        product_id=row.product_id,
        status=row.status,
        expires_at=row.expires_at,
        rc_original_txn_id=row.rc_original_txn_id,
        last_event_ts_ms=row.last_event_ts_ms,
        environment=row.environment,
    )


async def _fold_subscription(session: AsyncSession, anon_id: str, user_id: str) -> None:
    """Re-key the anon's ``subscription`` row onto the durable user account (#93).

    ``subscription.account_id`` is PK/UNIQUE, so a naive re-key UPDATE would abort
    on the UNIQUE constraint whenever a user-keyed row already exists (sub on
    device A while signed in + anon restore on device B → two rows for one
    account at sign-in). The fold therefore resolves both rows **into the
    user-keyed row via the shared ``merge_subscription_rows`` helper** — same
    rules the webhook uses (row-wise max-wins on ``expires_at``, status
    precedence on ties, field-max ``last_event_ts_ms``; winner taken WHOLESALE,
    never a synthesized ``{status, expires_at}`` combo) — then deletes the anon
    row, all inside the sign-in transaction so it can never leave two rows or
    abort. When only the anon row exists it degrades to a plain re-key UPDATE."""
    anon_row = (
        await session.execute(
            select(Subscription).where(Subscription.account_id == anon_id)
        )
    ).scalar_one_or_none()
    if anon_row is None:
        return  # nothing bought while anonymous

    user_row = (
        await session.execute(
            select(Subscription).where(Subscription.account_id == user_id)
        )
    ).scalar_one_or_none()
    if user_row is None:
        # Common case: only the anon row exists — plain re-key.
        anon_row.account_id = user_id
        return

    # Both rows exist — merge wholesale into the user-keyed row, drop the anon row.
    winner = merge_subscription_rows(_sub_state(anon_row), _sub_state(user_row))
    user_row.product_id = winner.product_id
    user_row.status = winner.status
    user_row.expires_at = winner.expires_at
    user_row.rc_original_txn_id = winner.rc_original_txn_id
    user_row.last_event_ts_ms = winner.last_event_ts_ms
    # #101: the environment stamp is part of the wholesale winner row — leaving
    # the loser's stamp would let a stale/NULL row defeat the entitlement gate.
    user_row.environment = winner.environment
    await session.delete(anon_row)


async def rekey_purchases(session: AsyncSession, anon_id: str, user_id: str) -> None:
    """Move what this linked anon bought onto the account (#217.2).

    Runs on every sign-in, not once per anon: sign-out returns the device to the
    same, already linked anon, which can buy again before signing back in. Always
    after the ownership guard, so an anon that belongs to another account never
    gets here and its purchases never move. Idempotent: a second run finds nothing
    left on the anon id. Only the signing-in device's anon moves, so a different,
    signed-out device of the same person keeps what it bought until it signs in
    itself. Also the one-off backfill (``scripts/rekey_linked_purchases.py``).

    Credit: bare re-key of ``credit_ledger`` (#93). Collision-free by
    construction: the grant/clawback unique indexes are **global** on the
    store/event ids (not per-account) and the ledger is append-only, so
    rewriting ``account_id`` can never violate a uniqueness constraint, and a
    post-sign-in webhook for the same txn still no-ops on the global grant index
    (no double-grant).

    Custom packs: quiz-pack-api's ``generation_orders`` (``GET /v1/orders``
    filters on ``user_id``) and ``question_packs`` (the play-time ownership check
    in ``sessions._require_pack_ownership``). Same Postgres, Core ``text()`` like
    ``account_service._unlink_pack_orders``, so quiz-agent never imports
    pack-api models. Orders first, then packs: pack-api's first-batch persist
    locks the order row before creating the pack (``PersistStage.persist_batch``),
    so a pack committed while this runs is either created with the account id
    already, or committed before the packs statement below and moved by it."""
    await session.execute(
        update(CreditLedger)
        .where(CreditLedger.account_id == anon_id)
        .values(account_id=user_id)
    )
    # TODO(#93): call RC logIn/alias so RevenueCat's own history merges onto the
    # durable user id. Deferred: no RC client wrapper exists on the backend
    # (only the REST GET fetch_rc_subscriber), and adding a live RC call on the
    # sign-in hot path needs a clear existing pattern.
    params = {"uid": user_id, "anon": anon_id}
    await session.execute(
        text("UPDATE generation_orders SET user_id = :uid WHERE user_id = :anon"),
        params,
    )
    await session.execute(
        text("UPDATE question_packs SET user_id = :uid WHERE user_id = :anon"),
        params,
    )
