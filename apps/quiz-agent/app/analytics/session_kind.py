"""What kind of round a session is, and which build channel started it.

Shared by the question reports (#255) and the quiz analytics events, so a
report and the round it came from always use the same words.
"""

from __future__ import annotations

from quiz_shared.models.session import QuizSession


def game_kind(session: QuizSession) -> str:
    """together | daily | kids | pack | shared | solo (first match wins)."""
    if session.room_game is not None or session.is_multiplayer():
        return "together"
    if session.daily_challenge_date:
        return "daily"
    if session.age_band:
        return "kids"
    if session.pack_id:
        return "pack"
    if session.shared_quiz_id:
        return "shared"
    return "solo"


def session_build_channel(session: QuizSession) -> str:
    """testflight | app_store, from what the server knows for sure.

    The session is marked testflight only when the app sent the exact
    ``X-Build-Channel: testflight`` header, which TestFlight installs and
    debug builds send. Everything else, the App Store variant included,
    counts as app_store. The app's own events can also say ``debug``; the
    server cannot, so debug runs fall under testflight here.
    """
    return "testflight" if session.build_channel == "testflight" else "app_store"
