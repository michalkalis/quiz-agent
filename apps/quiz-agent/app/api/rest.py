"""Client-agnostic REST API for Quiz Agent.

Thin orchestrator that mounts sub-routers from routes/ modules.
All shared state, models, and helpers live in deps.py.
"""

from fastapi import APIRouter

from ..monitoring import pack_watch
from .routes import (
    analytics,
    app_config,
    auth,
    daily_challenge,
    dictation,
    emoji,
    entitlements,
    extra_categories,
    family,
    feedback,
    hooks,
    me_recaps,
    me_stats,
    misc,
    provider_balances,
    public_questions,
    accept_answer,
    question_reports,
    question_stock,
    quiz,
    room_play,
    rooms,
    sessions,
    shared_quiz,
    sounds,
    tts,
    voice,
    voice_experiment,
    voice_samples,
)

# Main router with /api/v1 prefix
router = APIRouter(prefix="/api/v1", tags=["Quiz Agent"])

# Mount sub-routers
router.include_router(auth.router)
router.include_router(sessions.router)
router.include_router(quiz.router)
router.include_router(voice.router)
router.include_router(dictation.router)
router.include_router(tts.router)
router.include_router(sounds.router)
router.include_router(emoji.router)
router.include_router(misc.router)
router.include_router(entitlements.router)
router.include_router(feedback.router)
router.include_router(accept_answer.router)
router.include_router(question_reports.router)
router.include_router(hooks.router)
router.include_router(analytics.router)
router.include_router(provider_balances.router)
router.include_router(question_stock.router)
router.include_router(public_questions.router)
router.include_router(app_config.router)
router.include_router(voice_samples.router)
router.include_router(voice_experiment.router)
router.include_router(daily_challenge.router)
router.include_router(rooms.router)
router.include_router(room_play.router)
router.include_router(shared_quiz.router)
router.include_router(family.router)
router.include_router(extra_categories.router)
router.include_router(me_recaps.router)
router.include_router(me_stats.router)
router.include_router(pack_watch.router)  # #207: pack worker's minute ping
