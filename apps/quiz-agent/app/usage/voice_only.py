"""Which requests are on the voice-only limit (#256 task 256.5b).

On the voice-only model a player has no total question limit, only a monthly
voice-answer limit (free and Plus alike). Released builds (App Store 1.2 and
1.3, TestFlight up to 96) say questions on their screens and must keep today's
rules, so the model is chosen per request by the build number the app sends in
``X-App-Version`` ("1.3 (95)"), stored for every request by
``analytics.recorder.AppVersionMiddleware``: only builds at or above the
switch ``voice_only_min_build``, and only while ``voice_only_limit`` is on.
``voice_only_max_build``, when set, is the highest build on the model (the
TestFlight beta, while the App Store builds are numbered above it).
A missing or unreadable header means today's rules.

Sessions outside the question quota today keep their rules too: custom packs,
shared quiz, daily challenge and family rounds. A game together (task 256.5c)
is on the model only for a request the caller knows is the host's
(``room_host``): the host advances the game and answers like a solo player;
a guest never pays, so a guest's request is never on the model.
"""

from __future__ import annotations

import re
from typing import Any

from .. import app_switches
from ..analytics.recorder import app_version_var
from ..config import get_settings

SWITCH = "voice_only_limit"
MIN_BUILD = "voice_only_min_build"
MAX_BUILD = "voice_only_max_build"

_BUILD = re.compile(r"\((\d{1,9})\)\s*$")


def build_number(app_version: str | None) -> int | None:
    """``"1.3 (95)"`` → 95; anything else → ``None``."""
    match = _BUILD.search(app_version or "")
    return int(match.group(1)) if match else None


async def applies(
    tracker: Any, session: Any = None, *, room_host: bool = False
) -> bool:
    """True when this request is on the voice-only model. ``session`` = the
    quiz session the request plays (None for account-level reads).
    ``room_host``: the caller checked that this request is the host's."""
    if session is not None and (
        session.is_quota_exempt
        or session.age_band
        or (session.room_game is not None and not room_host)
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
    if not switches[SWITCH] or min_build is None or build < int(min_build):
        return False
    max_build = switches.get(MAX_BUILD)
    return max_build is None or build <= int(max_build)
