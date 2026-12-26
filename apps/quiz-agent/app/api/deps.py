"""Shared dependencies, models, and helpers for REST API routes."""

import logging
import uuid
from datetime import date, datetime
from typing import Any, List, Literal, Optional

import sentry_sdk
from fastapi import Depends, Request
from pydantic import BaseModel, Field, field_validator
from quiz_shared.database.pgvector_client import PgvectorQuestionStore
from quiz_shared.languages import (
    QUIZ_LANGUAGES,
    is_dark_language,
    servable_quiz_languages,
)
from quiz_shared.models.participant import Participant
from quiz_shared.models.question import AGE_BANDS, PublicQuestion
from quiz_shared.models.session import QuizSession
from quiz_shared.models.submit import AudioInfo, Evaluation

from ..analytics.recorder import AnalyticsRecorder
from ..auth.app_attest import AppAttestService
from ..auth.apple import AppleIdentityVerifier
from ..auth.apple_oauth import AppleOAuthClient
from ..auth.apple_secrets import AppleTokenCipher
from ..auth.attest_challenge import ChallengeStore
from ..auth.identity import AuthSubject, require_bearer_or_grace
from ..auth.refresh import RefreshTokenStore
from ..auth.tokens import TokenService
from ..daily_challenge.schemas import CrowdStrip
from ..asked_history import AskedHistory
from ..quiz.flow import FlowResult, QuizFlowService
from ..rating.feedback import FeedbackService
from ..retrieval.question_retriever import QuestionRetriever
from ..serializers import (
    question_to_dict as question_to_dict,
)
from ..serializers import (
    question_to_dict_translated as question_to_dict_translated,
)
from ..session.manager import SessionManager
from ..tts.service import TTSService
from ..usage.caps import UsageCaps
from ..usage.tracker import UsageTracker
from ..voice.transcriber import VoiceTranscriber

logger = logging.getLogger(__name__)


# ── Request/Response Models ──────────────────────────────────────────────────


class CreateSessionRequest(BaseModel):
    """Request to create a new quiz session."""

    max_questions: int = Field(
        default=10, ge=1, le=50, description="Number of questions"
    )
    difficulty: str = Field(
        default="medium",
        pattern="^(easy|medium|hard|random)$",
        description="Difficulty level or 'random' for varying difficulty per question",
    )
    user_id: Optional[str] = None
    mode: str = Field(default="single", pattern="^(single|multiplayer)$")
    category: Optional[str] = Field(
        default=None,
        description="Legacy single-category filter (pre-#82 clients); "
        "superseded by `categories`",
    )
    categories: Optional[List[str]] = Field(
        default=None,
        description="Category filter, multi-select (#82); empty/absent = all",
    )
    language: str = Field(
        default="en",
        description=(
            "Language code (ISO 639-1). Must be one of the app's known quiz "
            "languages; a code that is known but not currently servable is "
            "still accepted (and logged) so already-installed builds keep "
            "working — see #168 — batch translation pipeline SK/CS."
        ),
    )
    include_images: bool = Field(
        default=False,
        description="Whether image-type questions may be served (#68, default off)",
    )
    include_sounds: bool = Field(
        default=False,
        description=(
            "Whether sound questions may be served (#267, default off). The app "
            "sends it only when it reads questions aloud; older builds never do."
        ),
    )
    skip_local_questions: bool = Field(
        default=False,
        description=(
            "Skip questions only people from one country understand (#206, "
            "default off = local questions included). Older builds never send it."
        ),
    )
    pack_id: Optional[str] = Field(
        default=None,
        description=(
            "Play a delivered custom quiz pack (#95): scopes the whole session to "
            "this pack's questions and bypasses the free monthly quota. Omit for a "
            "normal quiz from the shared corpus."
        ),
    )
    ttl_minutes: int = Field(
        default=30, ge=10, le=120, description="Session expiry time"
    )
    age_band: Optional[Literal[AGE_BANDS]] = Field(
        default=None,
        description=(
            "#236 family round: the child age band to play, with exactly one "
            "`family-*` topic of that band in `categories`. The server then sets "
            "the round size (6 for kids_4_6, else 10), difficulty and images, "
            "and picks the whole round at /start. Omit for a normal quiz."
        ),
    )

    @field_validator("language")
    @classmethod
    def _known_and_servable_language(cls, value: str) -> str:
        """Reject unknown codes; accept a known-but-hidden one with a warning.

        #168 — batch translation pipeline SK/CS (DD14) replaces the old
        ``^[a-z]{2}$`` pattern, which accepted any two letters: a garbage code
        opened a session that the translation gate would then starve of
        questions. Two tiers, on purpose:

        * outside ``QUIZ_LANGUAGES`` → 422. No shipped build can send such a
          code, so it is a bug or a probe either way.
        * known but not yet offered by any build (``uk``, #231) and not in
          ``SERVABLE_QUIZ_LANGUAGES`` → 422.
        * known but not in ``SERVABLE_QUIZ_LANGUAGES`` (de/fr/es/it/pl/hu/ro
          today) → **accepted**, with a WARNING and a Sentry breadcrumb naming
          the code. Every installed build still offers all ten languages, so
          422-ing here would break sessions mid-flight on devices that cannot
          be updated. Hardening to 422 waits for the gated client build (T26).
        """
        code = value.strip().lower()
        if code not in QUIZ_LANGUAGES:
            raise ValueError(f"language must be one of {', '.join(QUIZ_LANGUAGES)}")
        servable = servable_quiz_languages()
        if is_dark_language(code, servable):
            # #231: no build offers it, so there is nothing to keep working.
            raise ValueError(
                f"language {code!r} is not available (available: {', '.join(servable)})"
            )
        if code not in servable:
            logger.warning(
                "Session requested non-servable quiz language %r (servable: %s); "
                "accepted for legacy clients (#168)",
                code,
                ",".join(servable),
            )
            sentry_sdk.add_breadcrumb(
                category="language",
                level="warning",
                message=f"non-servable quiz language accepted: {code}",
                data={"language": code},
            )
        return code


class SessionResponse(BaseModel):
    """Response containing session data."""

    session_id: str
    mode: str
    phase: str
    max_questions: int
    current_difficulty: str
    category: Optional[str]
    language: str
    participants: List[Participant]
    expires_at: datetime
    created_at: datetime
    age_band: Optional[str] = Field(
        default=None,
        description="#236: the child age band of a family round; null otherwise",
    )
    asked_count: int = Field(
        default=0,
        description=(
            "Questions served in this session so far, answered OR skipped — the "
            "1-based number of the most recently served question. Drives the "
            "client's 'question N of M' counter: a participant's answered_count "
            "does not move on a skip, so a counter built on it fell back by one "
            "after every skip. A response that grades a question AND serves the "
            "next one already counts that next one."
        ),
    )


class StartQuizRequest(BaseModel):
    """Request to start the quiz."""

    excluded_question_ids: Optional[List[str]] = Field(
        default=None,
        description="Question IDs to exclude from selection (client-side history)",
    )


class SubmitInputRequest(BaseModel):
    """Request to submit user input (AI-powered parsing)."""

    # #193: the text goes to the LLM parser/evaluator, so an unbounded body is
    # unbounded spend. A real answer is a few words; 1000 chars leaves ample
    # room for an on-device transcript of a full 15 s recording.
    input: str = Field(
        ..., min_length=1, max_length=1000, description="User's natural language input"
    )
    participant_id: Optional[str] = Field(
        default=None, max_length=128, description="For multiplayer"
    )
    question_id: Optional[str] = Field(
        default=None,
        max_length=128,
        description=(
            "The question this input answers (#133). Send it on every submit: a "
            "retry of an already-graded submission is then replayed (or, if the "
            "text was edited, re-graded against that same question) instead of "
            "being scored against the next question and charging a second "
            "freemium question. A question_id the session cannot grade gets 409 "
            "`question_mismatch`. Omit for the legacy behaviour."
        ),
    )


class ReadBackAudio(BaseModel):
    """#208.3: the confirmation read-back, synthesized during grading."""

    text: str = Field(
        description=(
            "The text this audio speaks (= evaluation.user_answer); play it only "
            "while the sheet still shows exactly this text"
        )
    )
    audio_base64: str = Field(
        description="Same audio POST /tts/synthesize returns for that text"
    )
    format: str = Field(default="opus", description="Audio codec")


class InputResponse(BaseModel):
    """Response after processing input."""

    success: bool
    message: str
    session: SessionResponse
    current_question: Optional[PublicQuestion] = None
    evaluation: Optional[Evaluation] = Field(
        default=None, description="The graded verdict, when this input was an answer"
    )
    feedback_received: List[str] = Field(
        default_factory=list, description="Parsed intents"
    )
    audio: Optional[AudioInfo] = Field(
        default=None, description="Audio URLs when audio=true"
    )
    awaiting_question: bool = Field(
        default=False,
        description=(
            "#182: the custom pack is still generating and the next question "
            "is not ready yet — the session is not finished; poll "
            "POST /sessions/{id}/next-question"
        ),
    )
    answer_uncertain: bool = Field(
        default=False,
        description=(
            "#263 — beta feedback 2026-12-14: the accepted voice answer text came "
            "from the ElevenLabs fallback (a quiet clip), so the app may ask the "
            "player to confirm it"
        ),
    )
    crowd: Optional[CrowdStrip] = Field(
        default=None,
        description="#205: daily challenge only — the crowd strip for this answer",
    )
    read_back: Optional[ReadBackAudio] = Field(
        default=None,
        description=(
            "#208.3: /voice/submit with read_back=true only — the answer read "
            "aloud, so the app skips its own /tts/synthesize call. Absent when "
            "synthesis failed or was not ready in time; the app then falls back."
        ),
    )
    repeats: Optional[bool] = Field(
        default=None,
        description=(
            "#236: /start of a family round only. True when the round repeats "
            "questions played before (the topic ran out of new ones); the app "
            "then says so once on the first question."
        ),
    )


class QuestionProgress(BaseModel):
    """Question counter for ``GET /sessions/{id}/question``."""

    current: int = Field(description="Questions asked so far (1-based)")
    total: int = Field(description="Total questions in the session")


class CurrentQuestionResponse(BaseModel):
    """Response for ``GET /sessions/{id}/question`` (typed question payload —
    backend arch review 2026-07-18, untyped-dict finding)."""

    question: PublicQuestion
    progress: QuestionProgress


class RateQuestionRequest(BaseModel):
    """Request to rate a question."""

    rating: int = Field(..., ge=1, le=5, description="Rating 1-5")
    feedback_text: Optional[str] = Field(
        default=None, max_length=2000, description="Optional text feedback"
    )
    participant_id: Optional[str] = Field(
        default=None, max_length=128, description="For multiplayer"
    )


class FlagQuestionRequest(BaseModel):
    """Request to flag a question as potentially incorrect."""

    reason: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Why the user thinks the answer is wrong",
    )
    participant_id: Optional[str] = Field(default=None, description="For multiplayer")


class AddParticipantRequest(BaseModel):
    """Request to add participant to multiplayer session."""

    display_name: str = Field(..., min_length=1, max_length=50)
    user_id: Optional[str] = None


class SynthesizeTTSRequest(BaseModel):
    """Request to synthesize text to speech."""

    text: str = Field(
        ..., min_length=1, max_length=1000, description="Text to synthesize"
    )
    # No default on purpose: `None` means "the active provider's default
    # voice". A hard-coded OpenAI name here ("nova") is unknown to ElevenLabs,
    # so every recap read failed on the primary and silently degraded to the
    # OpenAI fallback voice (prod logs 2026-09-13: `voice_not_found 'nova'`).
    voice: Optional[str] = Field(
        default=None,
        description="Voice id/name; omit for the active provider's default",
    )
    format: Optional[str] = Field(
        default="opus", description="Audio format (opus, mp3, aac)"
    )
    # TF 2026-10-10: a read-back of a bare "366" in a Slovak quiz came out in
    # English — with no surrounding words the voice cannot tell the language.
    # The quiz language lets the route spell digits out, as question audio does.
    language: Optional[str] = Field(
        default=None,
        description="Quiz language (e.g. 'sk'); digits are spelled out in it",
    )


class ElevenLabsTokenResponse(BaseModel):
    """Response with single-use ElevenLabs token for client-side WebSocket auth."""

    token: str = Field(
        description="Single-use token for ElevenLabs WebSocket connection (expires in 15 minutes)"
    )


class UsageResponse(BaseModel):
    """Freemium usage + entitlement snapshot for ``GET /usage/me`` (issue #93).

    Additive over the pre-#93 raw dict: ``subscription_status`` + ``credit_balance``
    are new; the legacy fields are unchanged so an un-updated iOS client keeps
    working (it just sees the free question cap and no pack UI). ``questions_limit``
    / ``remaining`` are the monthly allowance (free 150, or 1,000 for an entitled
    Trubbo Plus sub, #199); ``None`` only for the legacy premium flag on a
    non-entitled account. The ``voice_answers_*`` fields (2026-11-21) are the
    free voice allowance inside it (``usage.voice_allowance``)."""

    user_id: str
    is_premium: bool = Field(
        description="Legacy premium flag (daily_usage.is_premium); no longer gates"
    )
    questions_used: int
    questions_limit: Optional[int] = Field(
        description="Monthly cap (free or Plus), or null for the legacy premium flag"
    )
    remaining: Optional[int] = Field(
        description="Questions left in the monthly allowance, or null for the legacy premium flag"
    )
    resets_at: str = Field(description="ISO-8601 UTC start of next month")
    subscription_status: str = Field(
        description="Stored subscription status (active|grace|expired) or 'none'"
    )
    credit_balance: int = Field(
        description="Pack-credit balance = SUM(credit_ledger.delta)"
    )
    voice_answers_used: int = Field(
        default=0, description="Answers given by voice this month (every plan)"
    )
    voice_answers_limit: Optional[int] = Field(
        default=None,
        description=(
            "Monthly cap on voice answers (free plan without pack credits); "
            "null = voice is not limited (Trubbo Plus or pack credits)"
        ),
    )
    voice_answers_remaining: Optional[int] = Field(
        default=None,
        description="Voice answers left this month, or null when not limited",
    )
    # #256 task 256.5b: present only for a build on the voice-only model (no
    # question limit, a monthly voice limit on every plan); absent otherwise.
    voice_only: bool | None = Field(
        default=None,
        description="True when this build is on the voice-only limit; absent otherwise",
    )
    monthly_voice_limit: int | None = Field(
        default=None,
        description="Voice-only model: monthly voice answers (free or Plus); null = not limited",
    )
    monthly_voice_used: int | None = Field(
        default=None, description="Voice-only model: voice answers this month"
    )
    monthly_voice_remaining: int | None = Field(
        default=None,
        description="Voice-only model: voice answers left this month; null = not limited",
    )


class QuestionAvailabilityRequest(BaseModel):
    """Pre-flight corpus probe for ``POST /questions/availability`` (#174 finding 1).

    Deliberately mirrors the retrieval-relevant subset of ``CreateSessionRequest``
    rather than taking a session id: the client asks BEFORE creating the session,
    so a short set can be started with the honest count instead of being cut off
    mid-quiz when the retriever runs out of unseen questions.
    """

    requested_count: int = Field(
        default=10, ge=1, le=50, description="Questions the user asked for"
    )
    difficulty: str = Field(default="medium", pattern="^(easy|medium|hard|random)$")
    category: Optional[str] = Field(
        default=None, description="Legacy single-category filter (pre-#82 clients)"
    )
    categories: Optional[List[str]] = Field(
        default=None, description="Category filter, multi-select (#82); absent = all"
    )
    language: str = Field(default="en", description="Language code (ISO 639-1)")
    include_images: bool = Field(default=False)
    skip_local_questions: bool = Field(default=False)
    excluded_question_ids: Optional[List[str]] = Field(
        default=None, description="Client-side seen history, same list /start sends"
    )


class QuestionAvailabilityResponse(BaseModel):
    """How many unseen questions the retriever could actually serve."""

    available: int = Field(
        description="Unseen questions matching this configuration; 0 = nothing left"
    )
    requested: int = Field(
        description="Echo of requested_count, so the client can "
        "label the alert without re-deriving it"
    )
    sufficient: bool = Field(description="available >= requested")
    limited_by: Optional[Literal["corpus", "quota"]] = Field(
        default=None,
        description="When not sufficient: what bounds `available` — the unseen "
        "corpus, or the caller's remaining free questions + pack credits "
        "(#180 track C: a free user is offered the shorter set up front "
        "instead of hitting the quota wall mid-quiz). None when sufficient.",
    )


class RefreshRequest(BaseModel):
    """Request to rotate a refresh token (issue #60, task 60.4)."""

    refresh_token: str = Field(
        ..., min_length=1, description="The opaque refresh token"
    )


class AnonBootstrapRequest(BaseModel):
    """Optional App Attest credentials carried by anon-bootstrap (#60.12).

    All fields are optional so the Part A client (empty body) and the dev/test
    path (``APP_ATTEST_REQUIRED=off``) keep minting plainly. A device sends
    exactly one credential against a fresh ``challenge``:

    - first launch → ``attestation`` (proves a real key on a real device); the
      server mints the identity and binds this key to it 1:1, forever.
    - re-bootstrap → ``assertion`` (proves possession of that same key); the
      server returns tokens for the *already-bound* identity and never mints a
      new one.

    Bytes travel as base64 strings since JSON cannot carry raw bytes.
    """

    key_id: Optional[str] = Field(
        default=None, description="base64 App Attest keyId (SHA256 of the public key)"
    )
    attestation: Optional[str] = Field(
        default=None, description="base64 CBOR attestation object (first launch)"
    )
    assertion: Optional[str] = Field(
        default=None, description="base64 CBOR assertion object (re-bootstrap)"
    )
    challenge: Optional[str] = Field(
        default=None, description="The challenge returned by /auth/attest-challenge"
    )


class AttestChallengeResponse(BaseModel):
    """One-time challenge for App Attest (issue #60 Part B, task 60.10)."""

    challenge: str = Field(
        description="Single-use random value the device signs over; expires soon"
    )
    expires_in: int = Field(description="Challenge lifetime in seconds")


class AuthTokenResponse(BaseModel):
    """Token pair returned by anon-bootstrap and refresh (issue #60, task 60.4).

    Reused by ``/auth/apple`` (#61): after Sign in with Apple the subject is the
    new ``users.id``, returned in the (legacy-named) ``anon_id`` field — it always
    carries the JWT ``sub`` the client should store as its upgrade anchor."""

    access_token: str = Field(description="Short-lived JWT (bearer) for API calls")
    refresh_token: str = Field(
        description="Opaque rotating refresh token; store securely, send once on refresh"
    )
    token_type: str = Field(default="bearer")
    expires_in: int = Field(description="Access-token lifetime in seconds")
    anon_id: str = Field(description="The server-assigned subject id (JWT sub)")
    full_name: Optional[str] = Field(
        default=None,
        description="Deprecated, always null (no longer stored; kept for older iOS builds)",
    )
    email: Optional[str] = Field(
        default=None,
        description="Deprecated, always null (no longer stored; kept for older iOS builds)",
    )


class AppleSignInUser(BaseModel):
    """Legacy first-authorization profile older iOS builds still send. Accepted so
    their requests keep parsing, but ignored: the server never stores name/email
    (GDPR data minimisation, founder 2026-10-07)."""

    name: Optional[str] = Field(default=None, description="Ignored, never stored")
    email: Optional[str] = Field(
        default=None,
        description="Ignored, never stored",
    )


class AppleSignInRequest(BaseModel):
    """Body for ``POST /auth/apple`` — Sign in with Apple (issue #61, task 61.4)."""

    identity_token: str = Field(
        ..., min_length=1, description="Apple id_token (JWT) from the native credential"
    )
    authorization_code: str = Field(
        ...,
        min_length=1,
        description="Single-use Apple authorization code (exchanged immediately, F10)",
    )
    raw_nonce: str = Field(
        ...,
        min_length=1,
        description=(
            "The raw nonce the client generated; the id_token nonce claim must equal "
            "base64url-nopad(sha256(raw_nonce)) (decision F6)"
        ),
    )
    user: Optional[AppleSignInUser] = Field(
        default=None, description="Legacy, ignored: name/email are never stored"
    )


class AccountUsageRecord(BaseModel):
    """One UTC day of an account's question usage, for the GDPR export (61.5)."""

    usage_date: date = Field(description="The UTC day this usage is counted for")
    questions_count: int = Field(description="Questions consumed that day")
    is_premium: bool = Field(description="Whether premium was active that day")


class AccountFeedbackAttachment(BaseModel):
    """A binary attachment on a feedback entry, listed but never embedded."""

    kind: Literal["screenshot", "audio"] = Field(description="Attachment type")
    content_type: Optional[str] = Field(description="MIME type as uploaded")


class AccountFeedbackRecord(BaseModel):
    """One in-app feedback submission, for the GDPR export (#193)."""

    id: uuid.UUID = Field(description="Feedback entry id")
    created_at: datetime = Field(description="When it was submitted")
    message: str = Field(description="The feedback text")
    metadata: Optional[dict] = Field(description="Device/app context sent with it")
    app_version: Optional[str] = Field(description="App version that sent it")
    logs: Optional[str] = Field(description="Log tail attached to it")
    attachments: List[AccountFeedbackAttachment] = Field(
        description="Screenshot / dictation audio, listed by type (not embedded)"
    )


class AccountAnalyticsEventRecord(BaseModel):
    """One product-analytics event, for the GDPR export (#193)."""

    name: str = Field(description="Event name")
    occurred_at: datetime = Field(description="When it happened")
    session_id: Optional[str] = Field(description="Quiz session it belongs to")
    source: str = Field(description='"server" or "ios"')
    app_version: Optional[str] = Field(description="App version, when known")
    properties: dict = Field(description="Event properties")


class AccountPackOrderRecord(BaseModel):
    """One custom quiz pack order, for the GDPR export (#193)."""

    id: uuid.UUID = Field(description="Order id")
    created_at: datetime = Field(description="When it was ordered")
    product_id: str = Field(description="Store product bought")
    prompt: str = Field(description="What the pack was asked to be about")
    category: Optional[str] = Field(description="Chosen category")
    theme: Optional[str] = Field(description="Chosen theme")
    language: str = Field(description="Pack language")
    target_count: int = Field(description="Questions ordered")
    status: str = Field(description="Order status")
    delivered_at: Optional[datetime] = Field(description="When it was delivered")
    pack_id: Optional[uuid.UUID] = Field(description="The delivered pack's id")


class AccountVoiceSampleAudio(BaseModel):
    """The stored recording, described but not embedded (private storage)."""

    content_type: str = Field(description="MIME type of the stored audio")
    bytes: int = Field(description="Size of the stored audio")


class AccountVoiceSampleRecord(BaseModel):
    """One answer recording from voice diagnostics, for the GDPR export (#197)."""

    id: uuid.UUID = Field(description="Recording id")
    created_at: datetime = Field(description="When it was received")
    session_id: Optional[str] = Field(description="Quiz session it was answered in")
    question_id: Optional[str] = Field(description="Question it answered")
    language: Optional[str] = Field(description="Quiz language")
    sidecar: dict = Field(
        description="Recording context sent by the app, incl. the transcript"
    )
    label: Optional[dict] = Field(description="Correction added for replay tests")
    audio: AccountVoiceSampleAudio = Field(description="The stored audio, listed")


class AccountDailyChallengeAnswer(BaseModel):
    question_id: str
    result: str = Field(description="The graded verdict (no answer text is kept)")
    answered_at: datetime


class AccountDailyChallengeRecord(BaseModel):
    """One daily challenge played (#205)."""

    challenge_date: date
    language: str
    started_at: datetime
    finished_at: Optional[datetime]
    score: Optional[int]
    answers: List[AccountDailyChallengeAnswer]


class AccountPlayerRecapRecord(BaseModel):
    """One stored recap snapshot (#213.3)."""

    kind: str
    period_start: date
    created_at: datetime
    seen_at: Optional[datetime]
    schema_version: int
    payload: dict


class AccountSharedQuizRecord(BaseModel):
    """A quiz the person sent by link, with their own result (#232)."""

    token: str = Field(description="The link id")
    kind: str = Field(description="round | daily | pack")
    language: str
    title: Optional[str] = Field(description="The pack's name")
    question_count: int
    created_at: datetime
    display_name: Optional[str] = Field(description="Name shown to friends")
    score: Optional[float]
    total: Optional[int]


class AccountSharedQuizResultRecord(BaseModel):
    """The person's own play of a quiz a friend sent (#232)."""

    kind: str
    language: str
    display_name: Optional[str] = Field(description="Name shown to the others")
    score: Optional[float]
    total: Optional[int]
    started_at: datetime
    finished_at: Optional[datetime]


class AccountQuestionReportRecord(BaseModel):
    """A problem the person reported with a question (#255)."""

    question_id: str
    session_id: str
    reasons: List[str]
    text: Optional[str] = Field(description="What they wrote or said")
    screen: str
    player_answer: Optional[str] = Field(description="Their answer, as recorded")
    verdict: Optional[str]
    created_at: datetime
    updated_at: datetime


class AccountAnswerRecognitionRecord(BaseModel):
    """A beta answer as OpenAI and ElevenLabs heard it (2026-12-10 shadow
    comparison); texts are kept 30 days, then null."""

    id: uuid.UUID
    created_at: datetime
    session_id: str
    question_id: Optional[str]
    language: Optional[str]
    openai_text: Optional[str]
    openai_correct: Optional[bool]
    scribe_model: str
    scribe_status: str
    scribe_text: Optional[str]
    scribe_correct: Optional[bool]


class AccountExportResponse(BaseModel):
    """GDPR Art. 20 data export for a Sign in with Apple account (issue #61, 61.5)
    or an anonymous identity (``apple_sub`` null; #193 — beta hardening).

    Carries only the caller's own data — profile, full usage history, and derived
    premium. It deliberately has **no field** for the encrypted Apple refresh token
    or any other secret, so the export cannot leak one."""

    apple_sub: Optional[str] = Field(
        description="Apple's stable per-app subject id (anchor); null when anonymous"
    )
    created_at: datetime = Field(
        description="When the account (or anonymous identity) was created"
    )
    is_premium: bool = Field(
        description="Derived premium state as of today (F8: no plan tier)"
    )
    usage: List[AccountUsageRecord] = Field(
        description="Per-day usage history, oldest first"
    )
    feedback: List[AccountFeedbackRecord] = Field(
        default_factory=list, description="In-app feedback, oldest first"
    )
    analytics_events: List[AccountAnalyticsEventRecord] = Field(
        default_factory=list, description="Product-analytics events, oldest first"
    )
    pack_orders: List[AccountPackOrderRecord] = Field(
        default_factory=list, description="Custom quiz pack orders, oldest first"
    )
    voice_samples: List[AccountVoiceSampleRecord] = Field(
        default_factory=list,
        description="Answer recordings sent from voice diagnostics, oldest first",
    )
    daily_challenges: List[AccountDailyChallengeRecord] = Field(
        default_factory=list, description="Daily challenges played, oldest first"
    )
    player_recaps: List[AccountPlayerRecapRecord] = Field(
        default_factory=list, description="Stored recap snapshots, oldest first"
    )
    shared_quizzes: List[AccountSharedQuizRecord] = Field(
        default_factory=list, description="Quizzes sent by link, oldest first"
    )
    shared_quiz_results: List[AccountSharedQuizResultRecord] = Field(
        default_factory=list,
        description="Own results on quizzes friends sent, oldest first",
    )
    question_reports: List[AccountQuestionReportRecord] = Field(
        default_factory=list,
        description="Problems reported with questions (#255), oldest first",
    )
    answer_recognition_pairs: List[AccountAnswerRecognitionRecord] = Field(
        default_factory=list,
        description="Beta answers recognised by two services, oldest first",
    )


# ── Dependency Injection (FastAPI Depends) ───────────────────────────────────
# Services are stored on app.state during lifespan startup (see main.py).
# These functions retrieve them for use in route signatures via Depends().


def get_session_manager(request: Request) -> SessionManager:
    return request.app.state.session_manager


def get_question_retriever(request: Request) -> QuestionRetriever:
    return request.app.state.question_retriever


def get_feedback_service(request: Request) -> FeedbackService:
    return request.app.state.feedback_service


def get_voice_transcriber(request: Request) -> VoiceTranscriber:
    return request.app.state.voice_transcriber


def get_tts_service(request: Request) -> TTSService:
    return request.app.state.tts_service


def get_usage_tracker(request: Request) -> Optional[UsageTracker]:
    # None when DATABASE_URL is unset (usage persistence disabled); callers guard.
    return getattr(request.app.state, "usage_tracker", None)


def get_asked_history(request: Request) -> Optional[AskedHistory]:
    # None without a database (#256); callers guard.
    state = getattr(getattr(request, "app", None), "state", None)
    return getattr(state, "asked_history", None)


def get_usage_caps(request: Request) -> UsageCaps:
    # #207.13: a disabled instance (no caps) when the app has none wired.
    return getattr(request.app.state, "usage_caps", None) or UsageCaps(None)


def get_token_service(request: Request) -> Optional[TokenService]:
    # None when DB or AUTH_JWT_SECRET is unset (auth disabled); callers return 503.
    return getattr(request.app.state, "token_service", None)


def require_auth_or_grace(
    request: Request,
    token_service: Optional[TokenService] = Depends(get_token_service),
) -> AuthSubject:
    """Gate high-cost AI endpoints (#65): require a valid bearer, or pass during
    the legacy grace window (loudly logged, ``authenticated=False``). NOT a hard
    auth gate while grace is on — callers needing a verified subject must check
    ``subject.authenticated``. Thin FastAPI wrapper — see
    ``auth.identity.require_bearer_or_grace`` for the authority rule."""
    return require_bearer_or_grace(request, token_service)


def get_refresh_store(request: Request) -> Optional[RefreshTokenStore]:
    return getattr(request.app.state, "refresh_store", None)


def get_challenge_store(request: Request) -> Optional[ChallengeStore]:
    # None when DB is unset (App Attest disabled); callers return 503.
    return getattr(request.app.state, "challenge_store", None)


def get_app_attest_service(request: Request) -> Optional[AppAttestService]:
    # None when APP_ATTEST_APP_ID is unset (verification not configured). When
    # APP_ATTEST_REQUIRED is on, the bootstrap route turns a None service into a
    # 503 rather than minting an unattested identity.
    return getattr(request.app.state, "app_attest_service", None)


def get_analytics(request: Request) -> AnalyticsRecorder:
    # A no-op recorder when the app never wired one (unit-test apps and the
    # bare request stubs some route tests pass, no DB).
    state = getattr(getattr(request, "app", None), "state", None)
    return getattr(state, "analytics", None) or AnalyticsRecorder()


def get_daily_challenge(request: Request):
    """#205 DailyChallengeService (None without a database)."""
    return getattr(request.app.state, "daily_challenge", None)


def get_daily_crew(request: Request):
    """#239 the daily crew; None without a database."""
    return getattr(request.app.state, "daily_crew", None)


def get_shared_quiz(request: Request):
    """#232 SharedQuizService (None without a database)."""
    return getattr(request.app.state, "shared_quiz", None)


def get_rooms(request: Request):
    """#212 RoomService (None when auth is not configured)."""
    return getattr(request.app.state, "rooms", None)


def get_auth_sessionmaker(request: Request):
    """Sessionmaker dedicated to the auth tables (None when auth is disabled)."""
    return getattr(request.app.state, "auth_sessionmaker", None)


def get_apple_verifier(request: Request) -> Optional[AppleIdentityVerifier]:
    # None until Sign in with Apple is configured; /auth/apple returns 503.
    return getattr(request.app.state, "apple_verifier", None)


def get_apple_oauth_client(request: Request) -> Optional[AppleOAuthClient]:
    return getattr(request.app.state, "apple_oauth_client", None)


def get_apple_token_cipher(request: Request) -> Optional[AppleTokenCipher]:
    return getattr(request.app.state, "apple_token_cipher", None)


def get_quiz_flow(request: Request) -> QuizFlowService:
    return request.app.state.quiz_flow


def get_question_store(request: Request) -> PgvectorQuestionStore:
    return request.app.state.question_store


def get_translation_service(request: Request):
    return request.app.state.translation_service


# ── Helper Functions ─────────────────────────────────────────────────────────


def session_to_response(session: QuizSession) -> SessionResponse:
    """Convert QuizSession to API response."""
    return SessionResponse(
        session_id=session.session_id,
        mode=session.mode,
        phase=session.phase,
        max_questions=session.max_questions,
        current_difficulty=session.current_difficulty,
        category=session.category,
        language=session.language,
        participants=session.participants,
        expires_at=session.expires_at,
        created_at=session.created_at,
        age_band=session.age_band,
        asked_count=len(session.asked_question_ids),
    )


def flow_to_response(flow_result: FlowResult, session: Any) -> InputResponse:
    """Convert a QuizFlowService result to an InputResponse."""
    return InputResponse(
        success=True,
        message=flow_result.message,
        session=session_to_response(session),
        current_question=flow_result.next_question_dict,
        evaluation=flow_result.evaluation,
        feedback_received=flow_result.feedback_received,
        audio=flow_result.audio_info,
        awaiting_question=flow_result.awaiting_question,
        crowd=flow_result.crowd,
    )
