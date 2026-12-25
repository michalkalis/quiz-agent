"""Quiz Agent API - Client-agnostic quiz service.

AI-powered quiz agent with natural language understanding,
RAG-based question retrieval, and nuanced answer evaluation.

Features:
- Natural language input parsing (AI agent core)
- Voice transcription with Whisper API
- Semantic question retrieval with RAG
- Multi-tier answer evaluation
- User rating and feedback system
- Multiplayer-ready architecture
- Client-agnostic (iOS, TV, terminal, web)

Run with: uvicorn app.main:app --reload --port 8002
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

import os
import sentry_sdk

# Load environment variables from .env files
try:
    from dotenv import load_dotenv

    # Repo root is 3 levels up from app/main.py: app/ → quiz-agent/ → apps/ → repo root
    base_dir = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.path.join(base_dir, "../../..")
    load_dotenv(os.path.join(repo_root, ".env"))  # Repo root .env
    load_dotenv()  # CWD .env (overrides if present)
except ImportError:
    # python-dotenv not available, skip .env loading
    pass

# Setup logging before anything else
from .logging_config import setup_logging

setup_logging()
logger = logging.getLogger(__name__)

# Initialize Sentry (no-op if SENTRY_DSN is not set)
sentry_dsn = os.environ.get("SENTRY_DSN")
if sentry_dsn:
    from sentry_sdk.integrations.logging import LoggingIntegration

    from quiz_shared.sentry_privacy import sentry_privacy_options

    sentry_sdk.init(
        dsn=sentry_dsn,
        traces_sample_rate=0.1,
        environment=os.environ.get("ENVIRONMENT", "development"),
        # #207 (207.10): warnings and errors also go to Sentry Logs (5 GB/month
        # on our plan, 30-day retention) — Fly's own log buffer only reaches
        # back minutes, too short to investigate an incident afterwards.
        enable_logs=True,
        integrations=[LoggingIntegration(sentry_logs_level=logging.WARNING)],
        # #207 (207.23): no request bodies, local variables or player text.
        **sentry_privacy_options(),
    )
    logger.info(
        "Sentry initialized (env=%s)", os.environ.get("ENVIRONMENT", "development")
    )

from quiz_shared.database.pgvector_client import PgvectorQuestionStore

from .config import get_settings
from .session.manager import SessionManager
from .input.parser import InputParser
from .retrieval.question_retriever import QuestionRetriever, embed_query
from .evaluation.evaluator import AnswerEvaluator
from .rating.feedback import FeedbackService
from .voice.transcriber import VoiceTranscriber
from .tts.service import TTSService
from .translation import TranslationService
from .usage.caps import UsageCaps
from .usage.elevenlabs_budget import ElevenLabsBudget
from .usage.tracker import (
    FREE_MONTHLY_LIMIT,
    SUBSCRIBER_MONTHLY_LIMIT,
    UsageTracker,
)
from .api import rest, admin
from .api.routes import share_card as share_card_routes
from .api.routes import shared_quiz as shared_quiz_routes
from .api.routes import webhooks
from .asked_history import AskedHistory
from .quiz.flow import QuizFlowService
from .analytics.recorder import AnalyticsRecorder, AppVersionMiddleware, drain_pending
from .daily_challenge.crew import DailyCrewService
from .daily_challenge.service import DailyChallengeService
from .monitoring.ops_watch import LatencyMiddleware

try:
    from .monitoring.question_monitor import QuestionMonitor
except ImportError:
    QuestionMonitor = None

from .rate_limit import limiter

# Global service instances
session_manager: SessionManager = None
tts_service: TTSService = None
translation_service: TranslationService = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager.

    Handles startup and shutdown tasks:
    - Initialize services
    - Start background cleanup
    - Graceful shutdown
    """
    global session_manager, tts_service, translation_service

    logger.info("Starting Quiz Agent API...")

    # Check for required environment variables
    openai_api_key = os.getenv("OPENAI_API_KEY")
    if not openai_api_key:
        raise ValueError(
            "OPENAI_API_KEY environment variable is not set. "
            "Please set it before starting the server:\n"
            "  export OPENAI_API_KEY='your-api-key-here'\n"
            "Or create a .env file with: OPENAI_API_KEY=your-api-key-here"
        )

    # Validate working directory
    if not os.path.exists("app"):
        raise ValueError(
            "Server must be run from apps/quiz-agent/ directory.\n"
            f"Current directory: {os.getcwd()}\n"
            "Please run: cd apps/quiz-agent && python -m app.main"
        )
    logger.info("Working directory: %s", os.getcwd())

    # Ensure data directory exists
    data_dir = "./data"
    os.makedirs(data_dir, exist_ok=True)
    logger.info("Data directory ready")

    # Initialize the pgvector store — canonical for BOTH the voice-quiz read
    # path (#36 task 2.20) and the admin/feedback write surface (#41 D3).
    # DATABASE_URL is mandatory (#41 D6): no silent fallback.
    settings = get_settings()

    # #65: loudly flag a prod boot that ships App Attest inert (does not refuse).
    from .startup_checks import assert_migrations_at_head, warn_if_insecure_production

    warn_if_insecure_production(settings, os.getenv("ENVIRONMENT"), logger)

    if not settings.database_url:
        raise ValueError(
            "DATABASE_URL environment variable is not set. Postgres (pgvector) "
            "is the canonical question store (#41 D6) — there is no fallback. "
            "Local dev: start the colima dev-stack Postgres (#73) and set "
            "DATABASE_URL in .env."
        )

    # Backend arch review 2026-07-18: migrations are manual (migrate-before-
    # deploy) — refuse to serve against a schema behind this build's alembic
    # head; the raise fails Fly's health gate and the deploy rolls back.
    await assert_migrations_at_head(settings.database_url, logger)

    # Fly stores DATABASE_URL as libpq `postgres://`; the async read-path
    # needs the explicit `postgresql+asyncpg://` driver or create_async_engine
    # can't load the dialect and #36 voice read-path crashes at boot. The auth
    # engine already normalizes — reuse the same helper here (#60 flip gate).
    from .db.engine import normalize_async_url

    async_pgvector = PgvectorQuestionStore(
        database_url=normalize_async_url(settings.database_url)
    )
    # #151: the serve path awaits the async store directly — one bridged,
    # blocking call per retrieval capped the whole process at ~one lookup at a
    # time. The admin routes await it too: the sync facade ran their calls on
    # another event loop, and the shared async engine's pooled connections
    # belong to the main loop ("Future attached to a different loop").
    question_store = async_pgvector
    logger.info("Question store: PgvectorQuestionStore (canonical, read + write)")

    # Initialize services
    try:
        logger.info("Initializing services...")
        # #207.20: sessions, ratings, translation cache and monitor state live
        # in Postgres, not on a machine volume, so any number of machines can
        # serve any request (resilience design §2).
        from .coordination.leases import LeaseStore
        from .db.engine import get_sessionmaker
        from .rating.store import PostgresRatingStore
        from .session.store import PostgresSessionStore
        from .translation.store import PostgresTranslationStore

        shared_sm = get_sessionmaker()
        session_manager = SessionManager(
            cleanup_interval=300,
            store=PostgresSessionStore(shared_sm),
            leases=LeaseStore(shared_sm),
        )
        input_parser = InputParser()
        # #235: the serve path bounds its query embedding (slow API → an
        # unranked pick); admin writes on `async_pgvector` keep the long default.
        question_retriever = QuestionRetriever(
            question_store=async_pgvector.with_embedder(embed_query)
        )
        answer_evaluator = AnswerEvaluator()
        # Ratings persist in SQL only (#41 D1) — no question-store writes.
        feedback_service = FeedbackService(
            rating_store=PostgresRatingStore(shared_sm),
            low_rating_threshold=2.5,
        )
        voice_transcriber = VoiceTranscriber()
        tts_service = TTSService()
        translation_service = TranslationService(
            store=PostgresTranslationStore(shared_sm)
        )
        # Persistent usage tracker on the auth Postgres (#60). Without
        # DATABASE_URL (plain local dev) usage limits are simply not enforced —
        # the dependents all guard a None tracker.
        auth_sessionmaker = None
        token_service = None
        refresh_store = None
        challenge_store = None
        app_attest_service = None
        apple_verifier = None
        apple_oauth_client = None
        apple_token_cipher = None
        if settings.database_url:
            from .db.engine import get_sessionmaker

            auth_sessionmaker = get_sessionmaker()
            usage_tracker = UsageTracker(auth_sessionmaker)
            asked_history = AskedHistory(auth_sessionmaker)
            # App Attest challenges need only the DB (no JWT secret), so the
            # endpoint is live wherever usage persistence is. The verification
            # gate that *uses* these challenges is flag-controlled (#60.12).
            from .auth.attest_challenge import build_challenge_store

            challenge_store = build_challenge_store(auth_sessionmaker, settings)
            # App Attest verification (#60.11/.12). Needs the app id ("TeamID.
            # BundleID") to check the rpId; without it the service stays None.
            # The bootstrap route gates on APP_ATTEST_REQUIRED: required+None is a
            # boot misconfiguration that must fail loud, not silently mint.
            if settings.app_attest_app_id:
                from .auth.app_attest import build_app_attest_service

                app_attest_service = build_app_attest_service(
                    auth_sessionmaker, challenge_store, settings
                )
                logger.info(
                    "App Attest verification enabled (env=%s, required=%s)",
                    settings.app_attest_environment,
                    settings.app_attest_required,
                )
            elif settings.app_attest_required:
                logger.error(
                    "APP_ATTEST_REQUIRED=on but APP_ATTEST_APP_ID is unset — "
                    "anon-bootstrap will fail safe (503) until the app id is set."
                )
            logger.info(
                "Services initialized (limits: free %d, Plus %d questions/month "
                "unless an app switch overrides them, persistent)",
                FREE_MONTHLY_LIMIT,
                SUBSCRIBER_MONTHLY_LIMIT,
            )
            # Auth token services (#60.4). Need the JWT secret too; without it the
            # /auth/* endpoints stay disabled (503) rather than minting tokens an
            # unconfigured secret can't verify. TokenService fails loud on a
            # too-short secret — a misconfigured prod must not boot half-secured.
            if settings.auth_jwt_secret:
                from .auth.refresh import build_refresh_store
                from .auth.tokens import build_token_service

                token_service = build_token_service(settings)
                refresh_store = build_refresh_store(auth_sessionmaker, settings)
                logger.info("Auth endpoints enabled (anon-bootstrap + refresh)")
                # Sign in with Apple (#61). /auth/apple needs the verifier
                # (id_token), the OAuth client (code→Apple refresh token), and the
                # at-rest cipher (F1/F2) — built only when the full key set is
                # present so the app still boots SIWA-disabled (the route 503s).
                if (
                    settings.apple_signin_client_id
                    and settings.apple_signin_team_id
                    and settings.apple_signin_key_id
                    and settings.apple_signin_private_key
                    and settings.apple_token_enc_key
                ):
                    from .auth.apple import build_apple_identity_verifier
                    from .auth.apple_oauth import build_apple_oauth_client
                    from .auth.apple_secrets import build_apple_token_cipher

                    apple_verifier = build_apple_identity_verifier(settings)
                    apple_oauth_client = build_apple_oauth_client(settings)
                    apple_token_cipher = build_apple_token_cipher(settings)
                    logger.info("Sign in with Apple enabled (/auth/apple)")
                elif settings.apple_signin_client_id:
                    logger.warning(
                        "Sign in with Apple partially configured — /auth/apple "
                        "disabled (503) until APPLE_SIGNIN_{CLIENT_ID,TEAM_ID,"
                        "KEY_ID,PRIVATE_KEY} and APPLE_TOKEN_ENC_KEY are all set."
                    )
            else:
                logger.warning(
                    "AUTH_JWT_SECRET not set — /auth/* disabled (503). "
                    "Production must set a >=64-char secret (#60)."
                )
        else:
            usage_tracker = None
            asked_history = None
            logger.warning(
                "DATABASE_URL not set — usage limits disabled (no daily_usage "
                "persistence). Production must set DATABASE_URL (#60)."
            )
    except Exception as e:
        logger.error("Failed to initialize services: %s", e, exc_info=True)
        raise

    # Question health check on startup
    try:
        if QuestionMonitor is not None:
            monitor = QuestionMonitor(session_factory=auth_sessionmaker)
            health = await monitor.check_health()
            if health.alerts:
                logger.warning("Question database health alerts: %s", health.alerts)
            app.state.question_monitor = monitor
        else:
            logger.warning("QuestionMonitor not available (import failed)")
            app.state.question_monitor = None
    except Exception as e:
        logger.warning("Question health monitor initialization failed: %s", e)
        app.state.question_monitor = None

    # Pre-generate static feedback audio.
    # Skippable (TTS_PREGENERATE=0) so environments without an empty audio cache
    # — notably CI, which starts cold and would otherwise block startup on live
    # OpenAI TTS calls — can boot fast. Feedback then falls back to on-demand.
    if os.getenv("TTS_PREGENERATE", "1") != "0":
        try:
            logger.info("Pre-generating static feedback audio...")
            await tts_service.pregenerate_static_feedback()
            logger.info("Static feedback audio ready")
        except Exception as e:
            logger.warning("Failed to pre-generate feedback audio: %s", e)
            logger.info("Feedback will be generated on-demand")
    else:
        logger.info("TTS_PREGENERATE=0 — skipping static feedback pre-generation")

    # Store services on app.state for FastAPI Depends() injection
    app.state.session_manager = session_manager
    app.state.question_retriever = question_retriever
    app.state.feedback_service = feedback_service
    app.state.voice_transcriber = voice_transcriber
    app.state.tts_service = tts_service
    app.state.translation_service = translation_service
    app.state.question_store = question_store
    app.state.usage_tracker = usage_tracker
    app.state.asked_history = asked_history
    # #207.13: per-user daily cost caps; disabled without a database.
    app.state.usage_caps = UsageCaps(auth_sessionmaker)
    # #207.13: service-wide ElevenLabs daily budget -> OpenAI voice.
    elevenlabs_budget = ElevenLabsBudget(auth_sessionmaker)
    tts_service.primary_budget = elevenlabs_budget
    voice_transcriber.scribe_budget = elevenlabs_budget
    # Beta shadow comparison of OpenAI and Scribe (2026-12-10); the worker
    # runs on every machine but idles unless env + app switch are on.
    from .voice.stt_shadow import SttShadow

    stt_shadow = SttShadow(auth_sessionmaker, elevenlabs_budget)
    app.state.stt_shadow = stt_shadow
    if auth_sessionmaker is not None:
        stt_shadow.start()
    # #207.20: one synthesis per audio across machines (lease + shared R2).
    tts_service.leases = LeaseStore(shared_sm)
    app.state.elevenlabs_budget = elevenlabs_budget
    app.state.auth_sessionmaker = auth_sessionmaker
    app.state.token_service = token_service
    app.state.refresh_store = refresh_store
    app.state.challenge_store = challenge_store
    app.state.app_attest_service = app_attest_service
    app.state.apple_verifier = apple_verifier
    app.state.apple_oauth_client = apple_oauth_client
    app.state.apple_token_cipher = apple_token_cipher
    # #51: first-party product analytics (no-op without DATABASE_URL).
    analytics = AnalyticsRecorder(auth_sessionmaker)
    app.state.analytics = analytics
    # #205: daily challenge (needs the database for its shared sets and plays).
    daily_challenge = (
        DailyChallengeService(auth_sessionmaker, question_retriever)
        if auth_sessionmaker is not None
        else None
    )
    app.state.daily_challenge = daily_challenge
    # #239: the daily crew (who you swapped a daily link with, this week).
    app.state.daily_crew = (
        DailyCrewService(auth_sessionmaker) if auth_sessionmaker is not None else None
    )
    # #232: share a quiz by link (needs the database for shares and results).
    shared_quiz = None
    if auth_sessionmaker is not None:
        from .shared_quiz.service import SharedQuizService
        from .shared_quiz.store import SharedQuizStore

        shared_quiz = SharedQuizService(
            SharedQuizStore(auth_sessionmaker),
            session_manager,
            question_retriever,
            daily_challenge,
            analytics,
        )
    app.state.shared_quiz = shared_quiz
    # #212: same-room multiplayer rooms; tickets are signed with the auth
    # secret, so rooms exist only where sign-in does.
    rooms = None
    if token_service is not None and settings.auth_jwt_secret:
        from .rooms.network import NetTickets
        from .rooms.service import RoomService
        from .rooms.store import PostgresRoomStore

        rooms = RoomService(
            session_manager,
            PostgresRoomStore(shared_sm),
            NetTickets(settings.auth_jwt_secret),
            analytics,
            pack_status=question_retriever.pack_status,
            pack_questions=question_retriever.pack_question_ids,
        )
    app.state.rooms = rooms
    app.state.quiz_flow = quiz_flow = QuizFlowService(
        session_manager=session_manager,
        input_parser=input_parser,
        question_retriever=question_retriever,
        answer_evaluator=answer_evaluator,
        tts_service=tts_service,
        usage_tracker=usage_tracker,
        translation_service=translation_service,
        analytics=analytics,
        daily_challenge=daily_challenge,
        shared_quiz=shared_quiz,
        asked_history=asked_history,
    )
    if rooms is not None:
        from .rooms.play import RoomPlay

        rooms.play = RoomPlay(session_manager, rooms.store, quiz_flow)
    logger.info("API dependencies configured")

    # Start background tasks
    await session_manager.start_cleanup()
    logger.info("Background cleanup started")
    # #207: ops alerts are e-mailed (quiz_shared.ops_alerts), deduped per
    # problem+state; the state is a Postgres row every machine shares, so a
    # deploy does not re-send and a new leader knows what was mailed.
    from quiz_shared.ops_alerts import AlertBook

    from .monitoring.pack_watch import pack_watch
    from .monitoring.shared_state import HeartbeatStore, PostgresAlertState

    alert_book = AlertBook(
        "quiz-agent", store=PostgresAlertState(shared_sm, "quiz-agent")
    )
    pack_watch.heartbeats = HeartbeatStore(shared_sm)

    # #207.20 step 5: the monitors run on ONE machine, the holder of the
    # `monitors` lease (Postgres row with expiry); another machine takes over
    # within ~2 min when it dies, at once on a clean shutdown.
    def start_monitors() -> list[asyncio.Task]:
        tasks: list[asyncio.Task] = []
        # #193/#207: hourly provider credit check → e-mail when one runs low.
        if settings.provider_balance_check_enabled:
            from .monitoring.provider_balances import run_balance_check

            tasks.append(asyncio.create_task(run_balance_check(settings, alert_book)))
        # #199: daily question-stock check → Sentry alert before a (language ×
        # category) or the fresh entertainment stock runs out.
        if settings.question_stock_check_enabled:
            from .monitoring.question_stock import run_daily_stock_check

            tasks.append(
                asyncio.create_task(run_daily_stock_check(settings, question_retriever))
            )
        # #207: disk / memory / DB connections / response time → e-mail; and the
        # mutual watch with the pack worker (its minute pings) + quiz-pack-api.
        if settings.ops_watch_enabled:
            from .monitoring.ops_watch import run_ops_watch
            from .monitoring.pack_watch import run_pack_watch

            tasks.append(
                asyncio.create_task(
                    run_ops_watch(
                        settings, auth_sessionmaker, alert_book, elevenlabs_budget
                    )
                )
            )
            tasks.append(asyncio.create_task(run_pack_watch(alert_book)))
        return tasks

    from .coordination.leases import LeaseStore
    from .monitoring.leader import MonitorLeader

    monitor_leader = MonitorLeader(LeaseStore(shared_sm), start_monitors)
    leader_task = asyncio.create_task(monitor_leader.run())

    logger.info("Quiz Agent API is ready! Docs: /docs | Health: /api/v1/health")

    yield

    # Shutdown
    logger.info("Shutting down Quiz Agent API...")
    await session_manager.stop_cleanup()
    await stt_shadow.stop()
    leader_task.cancel()
    await monitor_leader.resign()
    await drain_pending()
    logger.info("Cleanup stopped")


# Create FastAPI app
app = FastAPI(
    title="Quiz Agent API",
    description=(
        "AI-powered quiz service with natural language understanding. "
        "Client-agnostic design for iOS, TV, terminal, and web clients."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# Register rate limiter
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


# #207.20: session reads and the session lease now hit Postgres before a
# route's own error mapping runs; a DB blip or a session stuck behind another
# request must reach iOS as the retryable 503 (TransientRetry), not a 500.
from .api.submit_errors import TRANSIENT_INFRA_ERRORS  # noqa: E402
from .session.manager import SessionBusy  # noqa: E402


async def _retryable_503(request, exc):
    from fastapi.responses import JSONResponse

    logger.warning("Retryable 503 on %s: %s", request.url.path, type(exc).__name__)
    return JSONResponse(
        status_code=503, content={"detail": "Temporary server issue, please retry"}
    )


for _exc in (*TRANSIENT_INFRA_ERRORS, SessionBusy):
    app.add_exception_handler(_exc, _retryable_503)

app.add_middleware(AppVersionMiddleware)
# #207: response-time samples for the ops watch (cheap, always on).
app.add_middleware(LatencyMiddleware)

# CORS middleware for web clients (iOS native client doesn't use CORS)
cors_origins = os.getenv("CORS_ORIGINS", "http://localhost:3000")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-Admin-Key", "Authorization"],
)

# #232.3: the website's play page reads the public shared-quiz preview.
app.middleware("http")(shared_quiz_routes.website_cors)

# Include API routes
app.include_router(rest.router)
app.include_router(admin.router)
# RevenueCat webhook — mounted at the app root (no /api/v1) to match the URL
# registered in the RevenueCat dashboard: https://<host>/webhooks/revenuecat.
app.include_router(webhooks.router)
# #249.6: the shared daily link's page + score card, at the root (no /api/v1):
# trubbo.app is static, so the preview tags come from here.
app.include_router(share_card_routes.router)


@app.get("/api/v1/admin/health")
async def get_question_health():
    """Get question database health status."""
    monitor = getattr(app.state, "question_monitor", None)
    if not monitor:
        return {"error": "Health monitor not initialized"}
    health_status = await monitor.check_health()
    return health_status.to_dict()


# Root endpoint
@app.get("/")
async def root():
    """Root endpoint with API info."""
    return {
        "service": "Quiz Agent API",
        "version": "1.0.0",
        "description": "AI-powered quiz service with natural language understanding",
        "features": [
            "Natural language input parsing",
            "Voice transcription (Whisper API)",
            "RAG-based question retrieval",
            "Nuanced answer evaluation",
            "User ratings and feedback",
            "Multiplayer support",
            "Client-agnostic design",
        ],
        "docs": "/docs",
        "health": "/api/v1/health",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app", host="0.0.0.0", port=8002, reload=True, log_level="info"
    )
