"""Remote app switches stored in the DB (#207 task 207.18).

The switches served by ``GET /app-config`` (minimum versions, custom-pack
orders, the notice) used to live only in env / Fly secrets, so flipping one
restarted the single quiz-agent machine mid-quiz. Now a row in
``app_switches`` overrides the env value and is changed through
``PUT /admin/app-switches`` with no restart; without a row the env value
(the old behavior) still applies. quiz-pack-api reads ``orders_enabled`` from
the same table to refuse new orders server-side.

Reads are cached in-process for ~60 s (the route is hit at every launch);
a write clears the cache, so the change is live on the next request. Fail
open: a broken or slow read keeps the last value, and with no value at all
the env switches apply.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from .config import _VERSION_RE, Settings
from .db.models import AppSwitch

logger = logging.getLogger(__name__)

CACHE_SECONDS = 60.0
READ_TIMEOUT_SECONDS = 1.0
NOTICE_MAX_CHARS = 300

VERSION_KEYS = (
    "min_version_app_store",
    "min_version_testflight",
    "recommended_version_app_store",
    "recommended_version_testflight",
)
NOTICE_KEYS = (
    "notice_sk",
    "notice_cs",
    "notice_en",
    "maintenance_sk",
    "maintenance_cs",
    "maintenance_en",
    "notice_uk",
    "maintenance_uk",
)
BOOL_KEYS = (
    "orders_enabled",
    "maintenance_enabled",
    "multiplayer_enabled_app_store",
    "triage_bridge_enabled",
    "pack_reuse_enabled",
    "shared_quiz_enabled",
    "family_mode_enabled",
    "family_mode_enabled_app_store",
    "voice_limit_old_builds",
    "extra_categories_enabled",
    "voice_only_limit",
    "stt_shadow_enabled",
    "sound_questions_enabled",
    "emoji_questions_enabled",
)
# #205: lowest app build number that sees the daily challenge before it is on
# for everyone (see ``daily_challenge.gate``); null = no beta preview.
# #256 task 256.5b: lowest build on the voice-only limit (``usage.voice_only``).
# #256 task 256.6b: lowest build that plays a pack still being made together
# (``rooms.service``); null = only a finished pack, as before.
# #257: lowest build that plays a kids topic together (default 97).
BUILD_KEYS = (
    "daily_challenge_beta_min_build",
    "voice_only_min_build",
    "voice_only_max_build",
    "room_partial_pack_min_build",
    "room_kids_min_build",
)
# #236: App Store countries (StoreKit ``Storefront.countryCode``, ISO 3166-1
# alpha-3 such as "USA") where the app hides family mode; stored comma-joined.
LIST_KEYS = ("family_mode_hidden_storefronts",)
# Monthly allowances (``usage.tracker``), changed live instead of through an
# env change that restarts the server. Lowest allowed value per key: a free
# allowance of 0 would be a hard paywall, Plus 0 would lock out subscribers.
INT_KEYS = {
    "free_monthly_questions": 1,
    "free_monthly_voice_answers": 0,
    # #256: the free voice allowance on the voice-only model only (null =
    # ``free_monthly_voice_answers``); reset it to go back to null.
    "voice_only_free_voice_answers": 0,
    "plus_monthly_questions": 1,
    "plus_monthly_voice_answers": 1,
}
INT_MAX = 100_000
KEYS = (*VERSION_KEYS, *BOOL_KEYS, *NOTICE_KEYS, *BUILD_KEYS, *LIST_KEYS, *INT_KEYS)
_STOREFRONT_RE = re.compile(r"[A-Z]{3}")

_cache: tuple[float, dict[str, str | None]] | None = None
_lock = asyncio.Lock()


def reset_cache() -> None:
    global _cache, _lock
    _cache = None
    _lock = asyncio.Lock()


def encode(key: str, value: Any) -> str | None:
    """Validate one admin value and turn it into the stored text.

    ``None`` / blank = "switched off" (no minimum, no notice). Raises
    ``ValueError`` on anything else that is wrong, so a typo is refused at
    write time instead of being served to every installed build.
    """
    if key not in KEYS:
        raise ValueError(f"unknown switch {key!r}")
    if key in BOOL_KEYS:
        if not isinstance(value, bool):
            raise ValueError(f"{key} must be true or false")
        return "true" if value else "false"
    if key in LIST_KEYS:
        return _encode_storefronts(key, value)
    if key in INT_KEYS:
        # bool is an int in Python; refuse it so `true` is never served as 1.
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{key} must be a whole number (reset = env default)")
        if not INT_KEYS[key] <= value <= INT_MAX:
            raise ValueError(f"{key} must be {INT_KEYS[key]}..{INT_MAX}, got {value}")
        return str(value)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{key} must be a string or null")
    text = value.strip()
    if not text:
        return None
    if key in VERSION_KEYS and not _VERSION_RE.fullmatch(text):
        raise ValueError(f"{key} must look like 1.2 or 1.2.3, got {text!r}")
    if key in BUILD_KEYS and not text.isdigit():
        raise ValueError(f"{key} must be a build number like 87, got {text!r}")
    if key in NOTICE_KEYS and len(text) > NOTICE_MAX_CHARS:
        raise ValueError(f"{key} is longer than {NOTICE_MAX_CHARS} characters")
    return text


def _encode_storefronts(key: str, value: Any) -> str | None:
    """A list of alpha-3 country codes → "USA,GBR"; empty/None = none hidden."""
    if value is None:
        return None
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{key} must be a list of country codes or null")
    codes = [v.strip().upper() for v in value if v.strip()]
    bad = [c for c in codes if not _STOREFRONT_RE.fullmatch(c)]
    if bad:
        raise ValueError(f"{key} takes 3-letter codes like USA, got {bad[0]!r}")
    return ",".join(dict.fromkeys(codes)) or None


def env_values(settings: Settings) -> dict[str, Any]:
    # Lazy: the tracker reads these switches, so a top-level import would loop.
    from .usage.tracker import (
        FREE_MONTHLY_LIMIT,
        FREE_MONTHLY_VOICE_LIMIT,
        PLUS_MONTHLY_VOICE_LIMIT,
        SUBSCRIBER_MONTHLY_LIMIT,
    )

    return {
        "min_version_app_store": settings.min_app_version_app_store,
        "min_version_testflight": settings.min_app_version_testflight,
        "orders_enabled": settings.pack_orders_enabled,
        "notice_sk": settings.app_notice_sk,
        "notice_cs": settings.app_notice_cs,
        "notice_en": settings.app_notice_en,
        "notice_uk": settings.app_notice_uk,
        # #214: DB-only switches (flipped live during a release or an
        # incident, never through a restarting env change); off by default.
        "recommended_version_app_store": None,
        "recommended_version_testflight": None,
        "maintenance_enabled": False,
        # #217: Together stays hidden in the App Store build until switched on.
        "multiplayer_enabled_app_store": False,
        # #218: events to the private triage repo; on unless switched off.
        "triage_bridge_enabled": True,
        # #225: quiz-pack-api copies a finished pack for an identical order;
        # on unless switched off (its env `PACK_REUSE_ENABLED` is the default).
        "pack_reuse_enabled": True,
        # #232: share a quiz by link; off until the founder has tested it.
        "shared_quiz_enabled": False,
        # #236: family mode „S deťmi“; off on both channels until switched on.
        "family_mode_enabled": False,
        "family_mode_enabled_app_store": False,
        "family_mode_hidden_storefronts": [],
        # #242: free rotating extra categories; off until the founder has tested.
        "extra_categories_enabled": False,
        # 2026-11-21: refuse voice past the free allowance also on builds
        # without the voice-allowance capability (``usage.voice_allowance``).
        "voice_limit_old_builds": False,
        "daily_challenge_beta_min_build": None,
        # #256 task 256.5b: the voice-only limit for builds at or above
        # ``voice_only_min_build``; off (and no build) until switched on.
        "voice_only_limit": False,
        "voice_only_min_build": None,
        # Highest build on that model (null = no upper bound): holds it to
        # the TestFlight beta while App Store builds are numbered above it.
        "voice_only_max_build": None,
        "voice_only_free_voice_answers": None,
        # Beta shadow comparison of OpenAI and Scribe (2026-12-10); DB-only
        # kill switch, off until switched on (env STT_SHADOW_ENABLED too).
        "stt_shadow_enabled": False,
        # #267: sound questions for builds that ask for them.
        "sound_questions_enabled": False,
        # #269: emoji puzzles in the mixed quiz.
        "emoji_questions_enabled": False,
        "room_partial_pack_min_build": None,
        # #257: lowest build that plays a kids topic together; older builds
        # cannot show an unranked game. 97 = first build after the newest one
        # in the field (96); 0 = no build check.
        "room_kids_min_build": 97,
        "maintenance_sk": None,
        "maintenance_cs": None,
        "maintenance_en": None,
        "maintenance_uk": None,
        "free_monthly_questions": FREE_MONTHLY_LIMIT,
        "free_monthly_voice_answers": FREE_MONTHLY_VOICE_LIMIT,
        "plus_monthly_questions": SUBSCRIBER_MONTHLY_LIMIT,
        "plus_monthly_voice_answers": PLUS_MONTHLY_VOICE_LIMIT,
    }


def effective(settings: Settings, overrides: dict[str, str | None]) -> dict[str, Any]:
    """Env values with every DB override applied on top."""
    out = env_values(settings)
    for key, raw in overrides.items():
        if key in ("orders_enabled", "triage_bridge_enabled", "pack_reuse_enabled"):
            out[key] = raw != "false"
        elif key in (
            "maintenance_enabled",
            "multiplayer_enabled_app_store",
            "shared_quiz_enabled",
            "family_mode_enabled",
            "family_mode_enabled_app_store",
            "voice_limit_old_builds",
            "extra_categories_enabled",
            "voice_only_limit",
            "stt_shadow_enabled",
            "sound_questions_enabled",
            "emoji_questions_enabled",
        ):
            out[key] = raw == "true"
        elif key in LIST_KEYS:
            out[key] = raw.split(",") if raw else []
        elif key in INT_KEYS:
            if raw is not None and raw.isdigit():
                out[key] = int(raw)
        elif key in out:
            out[key] = raw
    return out


async def read_overrides(sessionmaker) -> dict[str, str | None]:
    async with sessionmaker() as session:
        rows = (await session.execute(select(AppSwitch))).scalars().all()
    return {r.key: r.value for r in rows if r.key in KEYS}


async def cached_overrides(sessionmaker) -> dict[str, str | None]:
    """Overrides for ``GET /app-config``: cached, capped at 1 s, fail open."""
    global _cache
    if sessionmaker is None:
        return {}
    if _cache is not None and _cache[0] > time.monotonic():
        return _cache[1]
    async with _lock:
        if _cache is not None and _cache[0] > time.monotonic():
            return _cache[1]
        stale = _cache[1] if _cache is not None else {}
        try:
            value = await asyncio.wait_for(
                read_overrides(sessionmaker), READ_TIMEOUT_SECONDS
            )
        except Exception as e:  # never the reason app-config fails or stalls
            logger.warning("app switches read failed: %r", e)
            value = stale
        _cache = (time.monotonic() + CACHE_SECONDS, value)
        return value


async def is_on(settings: Settings, sessionmaker, key: str) -> bool:
    """One boolean switch as ``/app-config`` serves it (cached, fail open to
    the env value) — for server features gated by the same switch (#232)."""
    return bool(effective(settings, await cached_overrides(sessionmaker))[key])


async def write(
    sessionmaker, set_values: dict[str, Any], reset: list[str]
) -> dict[str, str | None]:
    """Upsert ``set_values`` (validated), delete ``reset`` keys, clear the cache."""
    encoded = {k: encode(k, v) for k, v in set_values.items()}
    unknown = [k for k in reset if k not in KEYS]
    if unknown:
        raise ValueError(f"unknown switch {unknown[0]!r}")
    async with sessionmaker() as session:
        for key, value in encoded.items():
            stmt = insert(AppSwitch).values(key=key, value=value)
            await session.execute(
                stmt.on_conflict_do_update(
                    index_elements=[AppSwitch.key],
                    set_={"value": stmt.excluded.value, "updated_at": func.now()},
                )
            )
        if reset:
            await session.execute(delete(AppSwitch).where(AppSwitch.key.in_(reset)))
        await session.commit()
    reset_cache()
    return await read_overrides(sessionmaker)
