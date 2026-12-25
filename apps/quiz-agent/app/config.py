"""Runtime configuration for quiz-agent (#36 task 2.20).

Centralises env-var lookups so the voice-quiz read path can resolve
`DATABASE_URL` once, instead of every collaborator re-reading `os.environ`.

Declared via pydantic-settings — the same config idiom as quiz-pack-api's
`app/config.py` (backend arch review 2026-07-18: the two apps previously used
contradictory idioms, hand-rolled dataclass here vs BaseSettings there).
`.env` loading stays in `app/main.py` (`load_dotenv` at import), so this class
reads process env only; `get_settings()` stays uncached because callers (RC
ingest, tests) rely on a fresh env read per call.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from quiz_shared.auth.identity import JWT_AUDIENCE, JWT_ISSUER
from quiz_shared.store_ids import parse_id_list

logger = logging.getLogger(__name__)

_VERSION_RE = re.compile(r"\d+(\.\d+){0,2}")


def _attest_environment(raw: str) -> str:
    """Map the ``APP_ATTEST_PRODUCTION`` env var to an accepted-environment policy.

    ``both``/``any``/``all`` → accept development *and* production attestations on
    one backend (lets Xcode→device and TestFlight/App Store builds share a backend
    without flipping a flag); truthy → production only; anything else (incl. unset
    / ``false``) → development only.
    """
    value = raw.strip().lower()
    if value in {"both", "any", "all"}:
        return "both"
    if value in {"1", "true", "on", "yes", "production", "prod"}:
        return "production"
    return "development"


def _rc_environment(raw: Optional[str]) -> Optional[frozenset[str]]:
    """Normalize ``RC_ALLOWED_ENVIRONMENT`` to a set of ``PRODUCTION``/``SANDBOX``.

    Comma-separated so one deployment can serve both stores at once
    (``PRODUCTION,SANDBOX`` — prod must honor TestFlight / App Review purchases,
    which Apple always runs in the sandbox). Unset, empty, or *any* unrecognized
    token → ``None``, and the RC ingest **fails closed** (#101): no webhook/sync
    processing and no entitlement is honored until the deploy declares which
    store environment(s) it serves.
    """
    if raw is None:
        return None
    tokens = {t.strip().upper() for t in raw.split(",") if t.strip()}
    if not tokens or not tokens <= {"PRODUCTION", "SANDBOX"}:
        return None
    return frozenset(tokens)


def _min_app_version(raw: Optional[str]) -> Optional[str]:
    """Normalize a ``MIN_APP_VERSION_*`` value; empty or malformed → ``None``.

    Fails open on purpose: the client blocks play below this version, so a
    typo must disable the gate, not lock every installed build out.
    """
    if raw is None or not raw.strip():
        return None
    value = raw.strip()
    if not _VERSION_RE.fullmatch(value):
        logger.error("Ignoring malformed minimum app version %r", value)
        return None
    return value


class Settings(BaseSettings):
    """Subset of env vars the quiz-agent app reads at startup."""

    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: Optional[str] = None
    db_pool_size: int = 5
    db_echo: bool = False
    # Auth Phase 1 (#60). Secret is a Fly secret (≥64-char CSPRNG); unset in
    # plain dev so the app still boots — auth endpoints raise if it is missing.
    auth_jwt_secret: Optional[str] = None
    auth_jwt_issuer: str = JWT_ISSUER
    auth_jwt_audience: str = JWT_AUDIENCE
    access_token_ttl_seconds: int = 900  # 15 min (D-spec)
    # Refresh tokens: sliding per-token window, capped by an absolute family age.
    refresh_token_ttl_days: int = 30
    refresh_family_max_days: int = 60
    # #88: lost-response reuse-grace. A used refresh token replayed within this
    # window, whose immediate successor is still unused, is treated as a dropped
    # rotation response (the cellular-blip-while-driving case) and recovered
    # instead of revoking the family. 0 disables it (strict RFC 9700 detection).
    refresh_retry_grace_seconds: int = 60
    # App Attest (#60 Part B). `app_attest_required` is the prod-on/dev-off gate;
    # `app_attest_app_id` is "<TeamID>.<BundleID>" (the rpId the device attests
    # over). `app_attest_environment` selects which aaguid environment(s) the
    # verifier accepts: "development" (Xcode→device builds), "production"
    # (TestFlight/App Store), or "both" (one backend serves both build
    # distributions without flipping a flag). It is set via the
    # `APP_ATTEST_PRODUCTION` env var (see `_attest_environment`).
    # #234: APP_ATTEST_APP_ID is comma-separated (App Store app first, then the
    # TestFlight-only beta app); one value = one app, as before.
    attest_challenge_ttl_seconds: int = 300  # 5 min — one attest/assert round-trip
    app_attest_required: bool = False
    app_attest_app_id: Optional[str] = None
    app_attest_environment: str = Field(
        default="development", validation_alias="APP_ATTEST_PRODUCTION"
    )
    # Sign in with Apple (#61, auth Phase 2). All optional so the app still boots
    # without them — only the /auth/apple flow (Session B/C) requires them set.
    # `apple_signin_client_id` is the app bundle id (com.missinghue.hangs): for a
    # native SIWA flow it is both the id_token `aud` and the client_secret `sub`.
    # `apple_signin_private_key` is the .p8 contents (a Fly secret); `…_key_id` /
    # `…_team_id` form the client_secret header.kid / issuer. `apple_token_enc_key`
    # is a Fernet key (one `Fernet.generate_key()`) for encrypting Apple's refresh
    # token at rest (F1/F2).
    # #234: APPLE_SIGNIN_CLIENT_ID is comma-separated — the App Store app first
    # (primary), then the beta app. Any entry is an accepted id_token `aud`; the
    # client_secret `sub` is always the client id that issued the token.
    # #101 prod/sandbox separation: which RevenueCat purchase environment(s)
    # this deployment ingests + honors — comma-separated, e.g.
    # "PRODUCTION,SANDBOX" on prod (TestFlight + App Review buy in sandbox).
    # None (unset/invalid) = fail closed — RC ingest refuses to process.
    rc_allowed_environment: Optional[frozenset[str]] = None
    # TTS backend selection (founder call 2026-07-26: ElevenLabs/George becomes
    # the quiz voice, OpenAI TTS stays wired up as the backup rather than being
    # deleted). `tts_fallback_provider` set to "none"/empty disables failover.
    # `tts_voice` overrides the provider's default voice — an ElevenLabs voice
    # id or an OpenAI voice name, so it only makes sense alongside a pinned
    # `tts_provider`. `tts_cache_dir` is a per-machine L1 since
    # #207.20; the shared copy is the private R2 bucket (``tts.remote_cache``).
    tts_provider: str = "elevenlabs"
    tts_fallback_provider: Optional[str] = "openai"
    tts_voice: Optional[str] = None
    tts_cache_dir: str = "./data/tts_cache"
    # #200: LRU cap for synthesized clips. A question clip is shared by every
    # player, so each one should be paid for once; the old 100 MB (~1,600
    # clips) is smaller than the corpus (~4,100 question-language pairs at
    # ~200 KB ≈ 850 MB) and would re-buy evicted clips. The Fly volume is 3 GB.
    tts_cache_max_mb: int = 1500
    # #193.13: per-user daily cap on characters sent to the BILLED primary by
    # `POST /tts/synthesize` (ElevenLabs Starter = 30k credits/month, shared with
    # STT; eleven_v4_turbo bills 0.2 credit/char, measured 2026-10-26 —
    # multilingual_v2 was 0.4). Heavy
    # legit play: ~100 answer read-backs (~40 chars) + a few recaps is ~5-6k,
    # so 10k never blocks it. Over budget -> OpenAI fallback, not an
    # error. 0 disables the cap.
    tts_synthesize_daily_char_budget: int = 10000
    # #207 (207.13): per-user daily caps so one account, or one leaked attested
    # identity, cannot drain provider credit. Sized from the heaviest real day
    # (Plus = 1,000 questions/month; a long road trip ~200 answers, ~1.5 tries
    # each, ≤ 15 s per recording) with headroom; a real player never meets
    # them. Over a cap the request gets a plain 429, which shipped builds
    # already treat as "too many requests" (realtime token → batch recording,
    # entitlement sync → best effort). 0 disables a cap.
    daily_cap_stt_tokens: int = 500  # realtime STT token mints (~300 heavy day)
    daily_cap_stt_seconds: int = 7200  # audio sent to /voice/submit (~1.25 h heavy)
    daily_cap_answer_attempts: int = 30  # submits for ONE question (normal ≤ 6)
    daily_cap_entitlement_syncs: int = 100  # RevenueCat REST syncs (~10-30 normal)
    # #218.7: AI (LLM) answer gradings per player per UTC day. Not a 429: past it
    # that player's answers are graded by the fast deterministic path only.
    daily_cap_ai_gradings: int = 300
    # #207 (207.13): service-wide ElevenLabs credits per UTC day. Past it, new
    # speech uses the OpenAI voice/recogniser until midnight UTC, so one bad day
    # cannot spend the month. 0 disables. Founder 2026-11-18: 20k; 2026-12-04: 60k
    # (grant ~33M credits a year, ~90k a day, so headroom stays; 20k tripped and
    # players got the backup voice). Server env: ELEVENLABS_DAILY_CREDIT_BUDGET.
    elevenlabs_daily_credit_budget: int = 60000
    elevenlabs_tts_model: str = "eleven_v4_turbo"
    # #231: model for Cyrillic (Ukrainian) text, see tts/voices.py.
    elevenlabs_tts_model_cyrillic: str = "eleven_v3"
    # #231: how long that slower model (~3.5 s a question vs ~1.6 s) may take
    # before the backup voice speaks; Latin text keeps `PRIMARY_TTS_TIMEOUT_S`
    # (6 s). 8 s is the top of the founder's 6–8 s range for the primary's share
    # of the app's 10 s wait, so a long Ukrainian question rarely falls to a
    # backup voice no native speaker has heard.
    tts_primary_timeout_cyrillic_s: float = 8.0
    openai_tts_model: str = "tts-1"
    # Founder 2026-12-07: eleven_v4 beat eleven_flash_v2_5 for en, sk and cs in
    # a blind listening test (docs/testing/runs/voice-blind-test-2026-12-04/).
    # Before that: Flash with a speed (founder 2026-11-18: en 1.1x, sk/cs 1.07x).
    # v4 has no speed setting, so the request omits `speed` for it (providers.py)
    # and the test clips the founder heard had none; `speed` stays in the entry
    # because the backup OpenAI voice still reads at it. sk/cs also name their
    # language. Keys: `model` (ElevenLabs), `speed` (OpenAI backup; ElevenLabs
    # only for models that take it), `language_code` (ElevenLabs), `voice`
    # (ElevenLabs voice id; founder 2026-11-19: Josef, a native Czech voice,
    # reads Czech instead of George). A styled language's cache key includes the
    # model, so Flash clips stay in R2: rollback is `TTS_LANGUAGE_STYLES` (JSON)
    # with the previous flash entries (en/sk 1.1/1.07 as before, cs with Josef).
    # Ukrainian only names its language (#231 follow-up, beta 2026-12-14): v3
    # guesses the language of a short Cyrillic text and read answers in Russian.
    # Model, voice and settings stay as they were (v3, stability 1.0).
    tts_language_styles: dict[str, dict[str, Any]] = Field(
        default_factory=lambda: {
            "en": {"model": "eleven_v4", "speed": 1.1},
            "sk": {"model": "eleven_v4", "speed": 1.07, "language_code": "sk"},
            "cs": {
                "model": "eleven_v4",
                "speed": 1.07,
                "language_code": "cs",
                "voice": "RxVyXZsJK1kay0fTKgd2",  # Josef, tts/voices.py
            },
            "uk": {"language_code": "uk"},
        }
    )
    # Answer transcription (#208.1): OpenAI is the only answer recogniser
    # (ElevenLabs Scribe left the answer path after the 2026-10-16 replay).
    # Set to "whisper-1" to roll back to the pre-#184 model.
    stt_model: str = "gpt-transcribe"
    # Founder decision 2026-12-07: when the recogniser above returns an EMPTY
    # transcript (even after the unprimed second decoding), the same audio goes
    # once to ElevenLabs Scribe and its text is used if non-empty. Measured on
    # 79 founder-labelled recordings: production heard nothing on 7, Scribe
    # heard 5 of those right. As the main recogniser Scribe was worse (51/79 vs
    # 61/79), so it is a fallback only. Any failure/timeout = today's behaviour.
    # 2026-12-10: also used once when the OpenAI call itself fails or is refused
    # (credit exhausted, outage); on a Scribe miss the original error is raised.
    stt_empty_fallback_enabled: bool = True
    stt_empty_fallback_timeout_s: float = 4.0
    # Beta shadow comparison (founder, 2026-12-10; app/voice/stt_shadow.py):
    # TestFlight answers also go to Scribe in the background, pairs stored for
    # the OpenAI-vs-ElevenLabs evaluation. On only with this AND the
    # `stt_shadow_enabled` app switch. Never touches the game.
    stt_shadow_enabled: bool = False
    stt_shadow_model_id: str = "scribe_v3"
    stt_shadow_keyterms: bool = False
    stt_shadow_timeout_s: float = 8.0
    stt_shadow_sample_rate: float = 1.0
    stt_shadow_daily_credits: int = 1500
    stt_shadow_text_retention_days: int = 30
    # #204.2: when a retry's transcript equals one the player already rejected,
    # re-recognise with another decoding (#208.1: no prompt, then sampled)
    # instead of grading the same wrong words again. Only acts when the client sends
    # `rejected_transcripts`; this is the server-side kill switch.
    stt_retry_avoid_rejected: bool = True
    # #204.6: deterministic sk/cs/en pronunciation-key tier between the
    # sound-alike check and the LLM judge (open answers). OFF until measured on
    # car replays: a false accept awards a point for a wrong answer.
    answer_phonetic_match: bool = False
    # Provider credit balances (#193 — beta hardening). The daily background
    # check is opt-in (on in fly.toml) so tests and local dev make no outbound
    # calls; the admin endpoint works regardless. Thresholds: OpenRouter in USD
    # left, ElevenLabs in percent of the character quota left.
    provider_balance_check_enabled: bool = False
    provider_balance_initial_delay_s: float = 120.0
    # #207: hourly (was daily) so a credit running out is caught the same hour.
    provider_balance_interval_s: float = 3600.0
    openrouter_low_usd: float = 10.0
    openrouter_critical_usd: float = 3.0
    elevenlabs_low_pct: float = 25.0
    elevenlabs_critical_pct: float = 10.0
    # #207 (207.12): spend-based checks (monitoring/provider_costs.py). The
    # Anthropic API credit (Max plan, ANTHROPIC_CREDIT_* like credit_gate) in
    # USD left, and a warning this many days before it expires; OpenAI spend
    # against a monthly budget; Fly billing status + run-rate for this org.
    anthropic_low_usd: float = 40.0
    anthropic_critical_usd: float = 15.0
    anthropic_expiry_warn_days: int = 3
    openai_monthly_budget_usd: float = 50.0
    fly_org: str = "personal"
    # #207 (207.8/207.9): infrastructure + latency watch (monitoring/
    # ops_watch.py). Opt-in like the checks above (on in fly.toml).
    ops_watch_enabled: bool = False
    # Dedupe state for e-mailed alerts; on the /data volume in prod (fly.toml)
    # so a deploy does not re-send ongoing problems. Empty = memory only.
    ops_watch_interval_s: float = 300.0
    # "fly" (Fly Prometheus, needs FLY_METRICS_TOKEN) or "local" (this host's
    # /proc/meminfo + statvfs; for the Hetzner VPS, #222).
    ops_metrics_source: str = "fly"
    ops_local_disk_path: str = "/"
    ops_local_target: str = "hetzner-host"
    ops_disk_alarm_pct: float = 70.0
    ops_db_connections_alarm_pct: float = 70.0
    ops_memory_alarm_pct: float = 90.0
    ops_latency_p95_alarm_s: float = 8.0
    ops_latency_window_s: float = 600.0
    ops_latency_min_requests: int = 30
    # Question stock early warning (#199): the daily check counts playable
    # questions per (language × category) and fresh entertainment questions per
    # language, and raises a Sentry issue when one runs low so generation can
    # start ahead of time. Opt-in like the balance check (on in fly.toml).
    question_stock_check_enabled: bool = False
    question_stock_initial_delay_s: float = 180.0
    question_stock_min_per_cell: int = 50
    question_stock_min_fresh: int = 15
    question_stock_fresh_horizon_days: int = 14
    # Remote app switches (#193 task 193.9), served by `GET /api/v1/app-config`
    # so they change with a Fly secret/env update, no code deploy. Defaults
    # are permissive: no minimum version, orders on, no notice. A minimum is a
    # dotted numeric marketing version ("1.2" / "1.2.3"); a malformed value is
    # dropped (logged) rather than served, so a typo never locks every build out.
    min_app_version_app_store: Optional[str] = None
    min_app_version_testflight: Optional[str] = None
    pack_orders_enabled: bool = True
    # #205 daily challenge: on in dev/tests, off in prod until the founder
    # flips it (fly.toml [env] DAILY_CHALLENGE_ENABLED).
    daily_challenge_enabled: bool = True
    # #205 205.8: extra questions for the rest of the local day after a player
    # finishes the daily challenge; spent before the monthly allowance. 0 = off.
    daily_bonus_questions: int = 10
    # #248.5 (founder 2026-11-26, option B): this many right answers or more
    # earn the extra on top of the base reward.
    daily_bonus_top_score: int = 4
    daily_bonus_top_score_extra: int = 5
    # #212 same-room multiplayer: on in dev/tests, off in prod until the
    # founder flips it (fly.toml [env] MULTIPLAYER_ENABLED).
    multiplayer_enabled: bool = True
    # #212.2 room answer time on top of the host's thinking time: A to D gets
    # the voice speech-start window (5 s); a typed answer also gets the voice
    # answer time (8 s) + 5 s to type. The clock starts when the host's phone
    # finished reading aloud, or after the fallback if it never says so.
    room_mcq_extra_seconds: int = 5
    room_open_extra_seconds: int = 18
    room_read_fallback_seconds: int = 45
    app_notice_sk: Optional[str] = None
    app_notice_cs: Optional[str] = None
    app_notice_uk: Optional[str] = None
    app_notice_en: Optional[str] = None
    apple_signin_client_id: Optional[str] = None
    apple_signin_key_id: Optional[str] = None
    apple_signin_team_id: Optional[str] = None
    apple_signin_private_key: Optional[str] = None
    apple_token_enc_key: Optional[str] = None

    @field_validator("app_attest_environment", mode="before")
    @classmethod
    def _normalize_attest_environment(cls, value: object) -> str:
        return _attest_environment(str(value))

    @field_validator(
        "min_app_version_app_store", "min_app_version_testflight", mode="before"
    )
    @classmethod
    def _normalize_min_app_version(cls, value: object) -> Optional[str]:
        return _min_app_version(None if value is None else str(value))

    @field_validator(
        "app_notice_sk",
        "app_notice_cs",
        "app_notice_uk",
        "app_notice_en",
        mode="before",
    )
    @classmethod
    def _normalize_app_notice(cls, value: object) -> Optional[str]:
        text_value = None if value is None else str(value).strip()
        return text_value or None

    @field_validator("rc_allowed_environment", mode="before")
    @classmethod
    def _normalize_rc_environment(cls, value: object) -> Optional[frozenset[str]]:
        return _rc_environment(None if value is None else str(value))

    @property
    def apple_signin_client_ids(self) -> tuple[str, ...]:
        """`APPLE_SIGNIN_CLIENT_ID` as an ordered tuple; first = primary."""
        return parse_id_list(self.apple_signin_client_id)

    @property
    def app_attest_app_ids(self) -> tuple[str, ...]:
        """`APP_ATTEST_APP_ID` as an ordered tuple; first = primary."""
        return parse_id_list(self.app_attest_app_id)


def get_settings() -> Settings:
    return Settings()
