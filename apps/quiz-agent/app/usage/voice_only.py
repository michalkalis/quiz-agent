"""Which requests are on the voice-only limit (#256 task 256.5b).

On the voice-only model a player has no total question limit, only a monthly
voice-answer limit (free and Plus alike). Released builds (App Store 1.2 and
1.3, TestFlight up to 96) say questions on their screens and must keep today's
rules, so the model is chosen per request by the build number the app sends in
``X-App-Version`` ("1.3 (95)"), stored for every request by
``analytics.recorder.AppVersionMiddleware``: only builds at or above the
switch ``voice_only_min_build``, and only while ``voice_only_limit`` is on.
A missing or unreadable header means today's rules.

Sessions outside the question quota today keep their rules too: custom packs,
shared quiz, daily challenge, family rounds and rooms (rooms are task 256.5c).
"""

from __future__ import annotations

import re
from typing import Any

from .. import app_switches
from ..analytics.recorder import app_version_var
from ..config import get_settings

SWITCH = "voice_only_limit"
MIN_BUILD = "voice_only_min_build"

_BUILD = re.compile(r"\((\d{1,9})\)\s*$")


def build_number(app_version: str | None) -> int | None:
    """``"1.3 (95)"`` → 95; anything else → ``None``."""
    match = _BUILD.search(app_version or "")
    return int(match.group(1)) if match else None


async def applies(tracker: Any, session: Any = None) -> bool:
    """True when this request is on the voice-only model. ``session`` = the
    quiz session the request plays (None for account-level reads)."""
    if session is not None and (
        session.is_quota_exempt or session.age_band or session.room_game is not None
    ):
        return False
    # Header first: an old build or a test without the header never reads
    # the switches.
    build = build_number(app_version_var.get())
    if build is None or tracker is None:
        return False
    switches = app_switches.effective(
        get_settings(), await app_switches.cached_overrides(tracker.sessionmaker)
    )
    min_build = switches[MIN_BUILD]
    return bool(switches[SWITCH]) and min_build is not None and build >= int(min_build)
