"""ORM tables for auth Phase 1 (issue #60).

Subject identifiers are ``TEXT`` (not ``UUID``) on purpose (decision D4): the
30-day legacy grace path must accept the in-field ``"dev_…"`` device ids, which
are not UUIDs, alongside new UUID-string anon ids.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, utcnow


class AnonymousIdentity(Base):
    """A server-trusted anonymous subject. Holds new UUID-string ids *and*
    legacy ``dev_…`` device ids (``is_legacy=True``, created during grace)."""

    __tablename__ = "anonymous_identities"

    anon_id: Mapped[str] = mapped_column(Text, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    is_legacy: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default="false"
    )
    # Set when an anonymous identity is upgraded to a real account (#61/#62).
    upgraded_to_user_id: Mapped[str | None] = mapped_column(Text, nullable=True)


class RefreshToken(Base):
    """One refresh token, stored as a SHA-256 hash (decision D5).

    Rotation + family-based reuse detection: every ``/refresh`` mints a new
    token in the same ``family_id`` and marks the old one ``used_at``; replay of
    an already-used token revokes the whole family (theft signal)."""

    __tablename__ = "refresh_tokens"

    token_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    family_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), nullable=False, index=True
    )
    # The subject the token authenticates — the JWT ``sub``. Generalised in #61:
    # an anonymous identity id OR a ``users.id`` after Sign in with Apple, so there
    # is no longer an FK to ``anonymous_identities`` (a user id could not satisfy
    # it — migration 0004 drops it). Name kept as ``anon_id`` to avoid churning the
    # refresh subsystem; read it as "subject id". Deletion removes a user's tokens
    # explicitly (#61 Session C) rather than via the old cascade.
    anon_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class AttestChallenge(Base):
    """A single-use, short-TTL random challenge for App Attest (issue #60 Part B).

    The server issues a fresh challenge before each attestation/assertion so the
    device signs over a value it could not have precomputed — this is the replay
    defence (a client-chosen nonce gives none). Consumed exactly once: ``used_at``
    is set the moment a challenge backs a verification, so it can never back two.
    """

    __tablename__ = "attest_challenges"

    # The raw challenge value (URL-safe base64 of 32 random bytes). Not a secret —
    # it is echoed to the client and back — so it is stored in the clear, unlike
    # refresh tokens; its security comes from single-use + TTL, not from hashing.
    challenge: Mapped[str] = mapped_column(Text, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class AppAttestKey(Base):
    """A hardware-attested App Attest key (issue #60 Part B).

    Established once per install by a verified *attestation*; every later
    *assertion* is checked against the stored public key and must carry a
    strictly greater ``sign_counter`` (the replay guard pyattest does not do for
    us). ``anon_id`` is nullable because the key can be attested before the
    identity is minted; bootstrap binds it.
    """

    __tablename__ = "app_attest_keys"

    # Hex of SHA-256(public key) — the keyId the device reports and Apple binds.
    key_id: Mapped[str] = mapped_column(Text, primary_key=True)
    anon_id: Mapped[str | None] = mapped_column(
        ForeignKey("anonymous_identities.anon_id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    # DER-encoded EC P-256 public key, used to verify every future assertion.
    public_key: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    # Monotonic counter from authData; each accepted assertion must exceed the
    # stored value, after which we persist the new value (transactional).
    sign_counter: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, server_default="0"
    )
    # "development" or "production" — a dev-attested key must never be honoured in
    # prod (and vice-versa); the aaguid the attestation carried is recorded here.
    environment: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class DailyUsage(Base):
    """Persistent per-subject daily question count (replaces the in-memory
    ``UsageTracker`` dict). Composite PK keeps one row per subject per UTC day."""

    __tablename__ = "daily_usage"

    subject_id: Mapped[str] = mapped_column(Text, primary_key=True)
    usage_date: Mapped[date] = mapped_column(Date, primary_key=True)
    questions_count: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, server_default="0"
    )
    # #193.13: characters sent to the billed TTS primary via /tts/synthesize today.
    tts_chars: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, server_default="0"
    )
    # 2026-11-21: answers given by voice today, against the free voice allowance
    # (``usage.voice_allowance``); summed over the month like questions_count.
    voice_answers: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, server_default="0"
    )
    # Dead column post-#93: check_limit no longer reads it; kept pending a cleanup migration.
    is_premium: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default="false"
    )


class UsageCounter(Base):
    """Per-subject daily cost counters behind the abuse caps (#207 task 207.13).

    One row per (subject, UTC day, metric), e.g. ``stt_seconds`` or
    ``answer_attempts:<question id>``. Only today's rows matter; older ones are
    purged (``app.usage.caps``)."""

    __tablename__ = "usage_counters"

    subject_id: Mapped[str] = mapped_column(Text, primary_key=True)
    usage_date: Mapped[date] = mapped_column(Date, primary_key=True)
    metric: Mapped[str] = mapped_column(Text, primary_key=True)
    amount: Mapped[int] = mapped_column(
        BigInteger, default=0, nullable=False, server_default="0"
    )


class User(Base):
    """A real account, minted the first time an anonymous identity signs in with
    Apple (issue #61). The upgrade folds that anon's ``daily_usage`` (keyed on
    ``subject_id``) into this user and stamps
    ``AnonymousIdentity.upgraded_to_user_id`` with ``id`` (decision F3).

    ``apple_sub`` (Apple's stable per-app subject id) is the durable account
    anchor — not the email, which the user can hide/relay. It is also the future
    purchase/entitlement anchor (#50/#62), so there is no ``plan_tier`` here:
    subscriptions are deferred and premium stays on ``daily_usage.is_premium``
    (decision F8).
    """

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # Apple's `sub` claim from the verified identity token — unique per account.
    apple_sub: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    # Apple only sends these on the FIRST authorization, so they are persisted
    # then and nullable forever after (the user may also hide their real email).
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    full_name: Mapped[str | None] = mapped_column(Text, nullable=True)  # F5
    # Fernet ciphertext of Apple's refresh token (F1/F2). Decrypted only at
    # DELETE /auth/me to drive the Apple token revoke; nullable because Apple
    # does not always return a refresh token (then we use the no-token revoke).
    apple_refresh_token_encrypted: Mapped[bytes | None] = mapped_column(
        LargeBinary, nullable=True
    )
    # The Sign in with Apple client (app bundle id) that obtained that refresh
    # token (#234: App Store app or beta app). Apple only honours a revoke from
    # the same client. NULL = the primary client (every pre-#234 row).
    apple_refresh_token_client_id: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class Product(Base):
    """Catalog row per RevenueCat product/entitlement id (issue #93 Design §1).

    Seeded, read-only at runtime. ``tier`` is the forward-compat seam for
    multiple paid tiers later — a new tier is a new row, never a code branch.
    """

    __tablename__ = "product"

    product_id: Mapped[str] = mapped_column(Text, primary_key=True)
    kind: Mapped[str] = mapped_column(Text, nullable=False)  # subscription|consumable
    tier: Mapped[str] = mapped_column(Text, nullable=False)  # e.g. "unlimited"
    credit_amount: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Subscription(Base):
    """One active-sub projection per durable account (issue #93 Design §1).

    ``account_id`` is PK/UNIQUE on purpose: it is both the webhook upsert's
    ``ON CONFLICT`` target and the account the anon->sign-in fold re-keys to,
    so max-wins/revoke can never fork into duplicate ambiguous rows.
    ``last_event_ts_ms`` is the per-event ordering watermark (RC
    ``event_timestamp_ms``); NULL until the first webhook/sync applies.
    """

    __tablename__ = "subscription"

    account_id: Mapped[str] = mapped_column(Text, primary_key=True)
    product_id: Mapped[str] = mapped_column(
        ForeignKey("product.product_id"), nullable=False
    )
    status: Mapped[str] = mapped_column(Text, nullable=False)  # active|grace|expired
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    rc_original_txn_id: Mapped[str] = mapped_column(Text, nullable=False)
    last_event_ts_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # #101: store environment the row came from (PRODUCTION|SANDBOX). NULL only
    # on pre-#101 rows; the entitlement read gate treats NULL as NOT entitled.
    environment: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class CreditLedger(Base):
    """Append-only server-side credit ledger (issue #93 Design §1/§4).

    Apple offers no restore/Family Sharing for consumables, so the balance
    (``SUM(delta)``) must live server-side keyed to account. Split idempotency
    (flaw fix 1): a GRANT dedupes on the store transaction id (present in both
    the webhook and the REST sync payload); a CLAWBACK dedupes on the RC event
    id (event-driven, always supplied on refund). The two partial unique
    indexes are disjoint by ``kind`` so a grant and its clawback — which share
    the same ``store_txn_id`` — never collide.
    """

    __tablename__ = "credit_ledger"
    __table_args__ = (
        Index(
            "ix_credit_ledger_grant_store_txn_id",
            "store_txn_id",
            unique=True,
            postgresql_where="kind = 'grant'",
        ),
        Index(
            "ix_credit_ledger_clawback_rc_event_id",
            "rc_event_id",
            unique=True,
            postgresql_where="kind = 'clawback'",
        ),
        # #256 task 256.5b: one voice answer debits at most one credit.
        Index(
            "ix_credit_ledger_voice_answer_key",
            "voice_answer_key",
            unique=True,
            postgresql_where="voice_answer_key IS NOT NULL",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    account_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    delta: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)  # grant|consume|clawback
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    store_txn_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    rc_event_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    # #101: store environment for RC-origin rows (PRODUCTION|SANDBOX); NULL on
    # pre-#101 rows and on non-RC kinds (e.g. consume) — audit column only.
    environment: Mapped[str | None] = mapped_column(Text, nullable=True)
    # #256 task 256.5b: the voice answer a ``consume`` row paid for (the
    # ``voice_allowance.answer_key``); NULL on every other row.
    voice_answer_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class Feedback(Base):
    """One beta in-app feedback submission (issue #109).

    Durable inbox — deliberately our own table, not Sentry, so it has no
    retention clock and can carry every attachment type (screenshot, raw
    dictation audio, log tail). ``user_id`` is nullable because the shared
    ``require_auth_or_grace`` dependency can pass an unauthenticated caller
    through during the legacy grace window with no subject id, same as every
    other route on that dependency. The Python attribute is ``metadata_``
    because ``metadata`` is reserved on ``DeclarativeBase`` (it is the
    ``MetaData`` instance); the DB column itself is named ``metadata``.
    """

    __tablename__ = "feedback"

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[str | None] = mapped_column(Text, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSONB, nullable=True)
    app_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    logs: Mapped[str | None] = mapped_column(Text, nullable=True)
    screenshot: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    screenshot_content_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    audio: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    audio_content_type: Mapped[str | None] = mapped_column(Text, nullable=True)


class AnalyticsEvent(Base):
    """One product-analytics event (issue #51).

    First-party, append-only: emitted server-side where the truth lives (quiz
    start/finish, graded answers, quota, store webhooks) plus a small set of
    client-only events posted by the app. ``subject_id`` is the same anonymous
    / account id ``daily_usage`` keys on — never a name, email or transcript.
    ``name`` and ``properties`` keys are allowlisted in ``app.analytics.taxonomy``.
    """

    __tablename__ = "analytics_events"
    __table_args__ = (
        Index("ix_analytics_events_name_occurred", "name", "occurred_at"),
        Index("ix_analytics_events_subject_occurred", "subject_id", "occurred_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    subject_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    session_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    # "server" (emitted by this API) or "ios" (posted by the app).
    source: Mapped[str] = mapped_column(Text, nullable=False)
    app_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    properties: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


class VoiceSample(Base):
    """One answer recording from the car, kept for replay tests (issue #197).

    Only the TestFlight/debug "Save answer recordings" switch sends these, and
    only for allowlisted subjects or, in consented mode, beta testers who said
    yes to the one-time consent question (see ``api/routes/voice_samples``). The
    audio lives in a private R2 bucket (``r2_key``); this row is what the
    replay script and the labeling page read. ``sidecar`` is the app's JSON as
    sent (route, voice processing, transcript, the app's decision, the
    question as served). ``label`` stays null until the founder corrects a
    case the app got wrong (track 197.3).
    """

    __tablename__ = "voice_samples"

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    session_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    question_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    language: Mapped[str | None] = mapped_column(Text, nullable=True)
    sidecar: Mapped[dict] = mapped_column(JSONB, nullable=False)
    r2_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    audio_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )


class VoiceExperimentArm(Base):
    """One automatic voice-settings test: one setting on one audio route (#204.9).

    The app reads these via ``GET /app-config`` and flips a coin with ``p_on``
    once per quiz round; the weekly evaluator moves a row from ``running`` to
    ``winner_on`` (``p_on`` 1.0) or ``off`` (0.0). Kept in the DB, not Fly
    secrets, so the job can change it without a restart. ``generation`` is
    bumped when a row's test restarts, so old answers never count again.
    """

    __tablename__ = "voice_experiment_arms"

    flag: Mapped[str] = mapped_column(Text, primary_key=True)
    route_group: Mapped[str] = mapped_column(Text, primary_key=True)
    status: Mapped[str] = mapped_column(Text, nullable=False)  # running|winner_on|off
    p_on: Mapped[float] = mapped_column(Float, nullable=False)
    generation: Mapped[int] = mapped_column(
        Integer, default=1, nullable=False, server_default="1"
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # winner|harm|no_difference|not_applicable
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class DailyChallengeSet(Base):
    """The day's shared question set for one language (#205 — daily challenge).

    Chosen once, the first time anyone asks for that (language, date), and kept,
    so every player gets the same five questions even if the corpus changes later
    that day. ``question_ids`` is the play order.
    """

    __tablename__ = "daily_challenge_sets"

    language: Mapped[str] = mapped_column(Text, primary_key=True)
    challenge_date: Mapped[date] = mapped_column(Date, primary_key=True)
    question_ids: Mapped[list] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class DailyChallengePlay(Base):
    """One subject's attempt at a day's challenge (#205). One per subject per date.

    Kept apart from ``analytics_events`` on purpose: it is game state shown back
    to players (crowd numbers, rank), with its own retention, not measurement.
    ``score`` is the number of questions the player knew; set with
    ``finished_at`` when the round ends.
    """

    __tablename__ = "daily_challenge_plays"
    __table_args__ = (
        Index(
            "ux_daily_challenge_plays_subject_date",
            "subject_id",
            "challenge_date",
            unique=True,
        ),
        Index("ix_daily_challenge_plays_lang_date", "language", "challenge_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    subject_id: Mapped[str] = mapped_column(Text, nullable=False)
    challenge_date: Mapped[date] = mapped_column(Date, nullable=False)
    language: Mapped[str] = mapped_column(Text, nullable=False)
    session_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Crowd lines the host has spoken in this play (max 3, across resumes).
    spoken_lines: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, server_default="0"
    )
    # 205.8: the extra questions earned by finishing run until the player's
    # local midnight (set at creation); ``bonus_used`` of them are spent.
    bonus_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    bonus_used: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, server_default="0"
    )


class DailyChallengeAnswer(Base):
    """A player's first graded answer to one question of a day's challenge (#205).

    Only the verdict is kept, never the answer text: the crowd numbers need
    nothing more. A re-grade of the same question never overwrites the row.
    """

    __tablename__ = "daily_challenge_answers"

    play_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("daily_challenge_plays.id", ondelete="CASCADE"),
        primary_key=True,
    )
    question_id: Mapped[str] = mapped_column(Text, primary_key=True)
    result: Mapped[str] = mapped_column(Text, nullable=False)
    knew: Mapped[bool] = mapped_column(Boolean, nullable=False)
    answered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class AppSwitch(Base):
    """One remote app switch overriding its env value (#207 task 207.18).

    Keys are ``app.app_switches.KEYS``. A row wins over the env / Fly secret of
    the same switch; ``value`` NULL means "off" (no minimum version, no
    notice). Changed via ``PUT /admin/app-switches`` without a restart.
    quiz-pack-api also reads ``orders_enabled`` from this table (same DB).
    """

    __tablename__ = "app_switches"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


# ── #207.20: quiz-agent state off the volume (resilience design §2.1) ──────
# Everything that lived on the quiz-agent /data volume or only in process
# memory, so any number of machines share it.


class QuizSessionRow(Base):
    """One quiz session; the source of truth (no in-memory copy).

    ``version`` is the optimistic-concurrency counter: every write is
    ``UPDATE … WHERE version = :read_version`` (``app.session.store``), so a
    write based on a stale read fails instead of silently undoing another
    machine's advance. ``expires_at`` mirrors the JSON field for the cleanup
    query."""

    __tablename__ = "quiz_sessions"

    session_id: Mapped[str] = mapped_column(Text, primary_key=True)
    data_json: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    __table_args__ = (
        Index("ix_quiz_sessions_active_expires", "is_active", "expires_at"),
    )


class MultiplayerRoom(Base):
    """A same-room game (#212 — multiplayer): how guests find the host's quiz
    session. The game itself (participants, scores) lives in the session.

    ``join_token`` is the secret in the QR code / shared link. ``net_v4`` and
    ``net_v6`` are the host's network keys (exact IPv4, IPv6 /64 prefix) that
    ``nearby`` matches so a guest on the same Wi-Fi finds the game without
    typing anything."""

    __tablename__ = "multiplayer_rooms"

    room_id: Mapped[str] = mapped_column(Text, primary_key=True)
    session_id: Mapped[str] = mapped_column(Text, nullable=False)
    host_subject_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    join_token: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    net_v4: Mapped[str | None] = mapped_column(Text, nullable=True, index=True)
    net_v6: Mapped[str | None] = mapped_column(Text, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class CoordinationLease(Base):
    """A short, expiring claim on a name, shared by all machines.

    Used for the per-session submit lease (``session:<id>``), TTS single-flight
    and the monitor leader. A lease is a row with an expiry, never a database
    lock held on a connection: a crashed holder frees it by expiring, and no
    connection is held across a paid call (resilience design §2.2)."""

    __tablename__ = "coordination_leases"

    name: Mapped[str] = mapped_column(Text, primary_key=True)
    holder: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class QuestionRatingRow(Base):
    """A player's 1–5 rating of a question (was ``ratings.db`` on the volume)."""

    __tablename__ = "question_ratings"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    question_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    session_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_id: Mapped[str | None] = mapped_column(Text, nullable=True, index=True)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    was_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    user_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    difficulty_at_time: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class TranslationCacheRow(Base):
    """One validated translation (was ``translations.db`` on the volume).

    Keyed by a hash of the source text: a question or explanation can be
    longer than a btree index entry allows, so the text itself is not in the
    key."""

    __tablename__ = "translation_cache"

    kind: Mapped[str] = mapped_column(Text, primary_key=True)
    source_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    target_language: Mapped[str] = mapped_column(Text, primary_key=True)
    version: Mapped[str] = mapped_column(Text, primary_key=True)
    source_text: Mapped[str] = mapped_column(Text, nullable=False)
    translated_text: Mapped[str] = mapped_column(Text, nullable=False)


class OpsAlertState(Base):
    """Open alert problems per reporting source (was ``ops_alerts.json``), so
    whichever machine runs the monitors knows what was already mailed."""

    __tablename__ = "ops_alert_state"

    source: Mapped[str] = mapped_column(Text, primary_key=True)
    state_json: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class OpsHeartbeat(Base):
    """Last time a named heartbeat arrived (the pack worker's minute ping can
    land on any quiz-agent machine)."""

    __tablename__ = "ops_heartbeats"

    name: Mapped[str] = mapped_column(Text, primary_key=True)
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PlayerRecap(Base):
    """A stored recap snapshot (#213.3): created lazily once, never recomputed.

    ``period_start`` is a local calendar date (first: the day the threshold was
    met, month: ``YYYY-MM-01``, year: ``YYYY-01-01``), not an instant, so
    travelling across timezones cannot create a second row for one period.
    ``kind`` is plain text so a new recap kind needs no migration.
    """

    __tablename__ = "player_recaps"
    __table_args__ = (
        UniqueConstraint(
            "subject_id", "kind", "period_start", name="uq_player_recaps_period"
        ),
        Index("ix_player_recaps_subject_id", "subject_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    subject_id: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class SharedQuiz(Base):
    """A quiz a player sent by link (#232 — share a quiz by link).

    Created only on request, from the sender's own session or owned finished
    pack: ``question_ids`` (play order) is what the server itself served the
    sender, already filtered to rows any recipient could get. Holds no answer
    text. ``token`` is the unguessable link id; ``kind`` is round | daily |
    pack. The sender's result sits here so the ranking needs no other row.
    """

    __tablename__ = "shared_quizzes"
    __table_args__ = (
        Index("ux_shared_quizzes_token", "token", unique=True),
        Index("ix_shared_quizzes_sender", "sender_subject_id"),
        # One link per sender per quiz, so a double tap cannot make two: per
        # session for a round / daily, per pack for a pack (play once per pack).
        Index(
            "ux_shared_quizzes_sender_session",
            "sender_subject_id",
            "source_session_id",
            unique=True,
            postgresql_where="source_session_id IS NOT NULL AND pack_id IS NULL",
        ),
        Index(
            "ux_shared_quizzes_sender_pack",
            "sender_subject_id",
            "pack_id",
            unique=True,
            postgresql_where="pack_id IS NOT NULL",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    token: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(Text, nullable=False)
    question_ids: Mapped[list] = mapped_column(JSONB, nullable=False)
    pack_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), nullable=True
    )
    challenge_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    topic: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_session_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    sender_subject_id: Mapped[str] = mapped_column(Text, nullable=False)
    sender_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    sender_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    sender_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # #232.2b: per question of ``question_ids`` (same order) true / false /
    # null (not played). NULL: shared before marks were kept, or a pack shared
    # without playing it.
    sender_marks: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class SharedQuizResult(Base):
    """One person's play of a shared quiz (#232). Created when the play starts
    (a pack link is played once per person, checked at that point) and given
    its score at the first finish; later replays never change it, so the
    ranking cannot be skewed by playing again."""

    __tablename__ = "shared_quiz_results"
    __table_args__ = (
        UniqueConstraint(
            "shared_quiz_id", "subject_id", name="uq_shared_quiz_results_person"
        ),
        Index("ix_shared_quiz_results_subject_id", "subject_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    shared_quiz_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("shared_quizzes.id", ondelete="CASCADE"),
        nullable=False,
    )
    subject_id: Mapped[str] = mapped_column(Text, nullable=False)
    display_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    session_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # #232.2b: like ``SharedQuiz.sender_marks``, for this person's play.
    marks: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class DailyCrewRemoval(Base):
    """A person taken out of a player's daily crew (#239 — the daily crew).

    Both sides stop seeing each other, and it stays so even when they share a
    daily link again. Each side is one id of that person; the crew folds every
    id a person plays under, so a sign-in never brings a removed person back.
    """

    __tablename__ = "daily_crew_removals"
    __table_args__ = (
        UniqueConstraint(
            "subject_id", "removed_subject_id", name="uq_daily_crew_removals_pair"
        ),
        Index("ix_daily_crew_removals_removed", "removed_subject_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    subject_id: Mapped[str] = mapped_column(Text, nullable=False)
    removed_subject_id: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class QuestionReport(Base):
    """A player's report of a problem with one question (#255 — question report).

    One row per account and question: a later report from the same account
    replaces the earlier one, so counts per question are counts of people.
    ``player_answer`` and ``verdict`` come from the server's own record of the
    quiz, never from the app. ``build_channel`` (testflight | app_store) keeps
    tester reports apart from store players.
    """

    __tablename__ = "question_reports"
    __table_args__ = (
        UniqueConstraint(
            "subject_id", "question_id", name="uq_question_reports_subject_question"
        ),
        Index("ix_question_reports_question", "question_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    subject_id: Mapped[str] = mapped_column(Text, nullable=False)
    question_id: Mapped[str] = mapped_column(Text, nullable=False)
    session_id: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(Text, nullable=False)
    app_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    build_channel: Mapped[str] = mapped_column(Text, nullable=False)
    screen: Mapped[str] = mapped_column(Text, nullable=False)
    game_kind: Mapped[str] = mapped_column(Text, nullable=False)
    reasons: Mapped[list] = mapped_column(JSONB, nullable=False)
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    player_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    verdict: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Sent after the quiz had ended (the app queues reports made offline);
    # still checked against the ended quiz's stored record.
    late: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default="false"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class AnswerAcceptance(Base):
    """A player took the point for an answer the evaluator did not accept
    (#255 — question report, step 255.5).

    One row per quiz and question (the unique pair makes a repeated tap a
    no-op). The point itself counts like a correct answer in the quiz score and
    the long-term statistics; this row only keeps, for the founder's reports
    page, that it was accepted by the player and what they had answered.
    """

    __tablename__ = "answer_acceptances"
    __table_args__ = (
        UniqueConstraint(
            "session_id", "question_id", name="uq_answer_acceptances_session_question"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    account_id: Mapped[str] = mapped_column(Text, nullable=False)
    question_id: Mapped[str] = mapped_column(Text, nullable=False)
    session_id: Mapped[str] = mapped_column(Text, nullable=False)
    submitted_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class AskedQuestion(Base):
    """A question the server served to a player (#256 — server remembers asked
    questions): the player-side memory of "never repeats", so it survives a
    reinstall or a new phone and covers guests in a game together.

    One row per player and question; asking it again only refreshes
    ``asked_at``. The newest rows are the ones that count (the phone's own
    history keeps its last 5,000), hence the index by subject and time.
    """

    __tablename__ = "asked_questions"
    __table_args__ = (
        Index("ix_asked_questions_subject_asked", "subject_id", "asked_at"),
    )

    subject_id: Mapped[str] = mapped_column(Text, primary_key=True)
    question_id: Mapped[str] = mapped_column(Text, primary_key=True)
    asked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class QuestionPull(Base):
    """A question pulled from new draws after 3 different accounts reported it
    (#255 — question report, step 255.4).

    A separate record, not a ``review_status`` change: fixed sets (a daily
    challenge already drawn, a shared quiz) re-read questions by status and
    must keep theirs. Only the drawing paths exclude ``pulled`` and ``retired``
    rows (``exclude_pulled`` in the retriever). ``returned`` = the founder put
    the question back; it stays as history, and a later pull is a new row.
    ``reason_counts`` and ``reporter_count`` are the reports as they stood at
    the pull. At most one ``pulled`` / ``retired`` row per question.
    """

    __tablename__ = "question_pulls"
    __table_args__ = (
        Index(
            "uq_question_pulls_active",
            "question_id",
            unique=True,
            postgresql_where="status <> 'returned'",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    question_id: Mapped[str] = mapped_column(Text, nullable=False)
    pulled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    reason_counts: Mapped[dict] = mapped_column(JSONB, nullable=False)
    reporter_count: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class SttShadowPair(Base):
    """One beta answer recognised twice: by OpenAI (what the game used) and by
    ElevenLabs Scribe in the background (``app/voice/stt_shadow.py``, founder
    2026-12-10), to decide on real answers whether Scribe could replace OpenAI.

    TestFlight players only. The two texts are nulled after
    ``stt_shadow_text_retention_days``; verdicts and timings stay. Deleted with
    the account, included in the data export. ``scribe_correct`` and
    ``scribe_judge`` are filled later by the evaluation script.
    """

    __tablename__ = "stt_shadow_pairs"
    __table_args__ = (
        Index("ix_stt_shadow_pairs_created_at", "created_at"),
        Index("ix_stt_shadow_pairs_user_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    session_id: Mapped[str] = mapped_column(Text, nullable=False)
    user_id: Mapped[str] = mapped_column(Text, nullable=False)
    question_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    language: Mapped[str | None] = mapped_column(Text, nullable=True)
    app_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    build_channel: Mapped[str] = mapped_column(Text, nullable=False)
    audio_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    voice_sample_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), nullable=True
    )
    openai_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    openai_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    openai_empty: Mapped[bool] = mapped_column(Boolean, nullable=False)
    openai_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    scribe_model: Mapped[str] = mapped_column(Text, nullable=False)
    scribe_source: Mapped[str] = mapped_column(Text, nullable=False)
    scribe_status: Mapped[str] = mapped_column(Text, nullable=False)
    scribe_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    scribe_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    scribe_language: Mapped[str | None] = mapped_column(Text, nullable=True)
    scribe_empty: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    scribe_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    scribe_judge: Mapped[str | None] = mapped_column(Text, nullable=True)
