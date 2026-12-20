"""Committed content of the custom product pages and the In-App Events, and Apple's limits for it
(#220 — App Store listing). Pure: no App Store Connect access, so the tests and the workflow check it first.
"""

from __future__ import annotations

import hashlib
import json
import re
import struct
from datetime import UTC, datetime, timedelta
from pathlib import Path

# Apple limits, checked before anything is written:
#   event texts, duration, publish lead: https://developer.apple.com/help/app-store-connect/offer-in-app-events/offer-in-app-events
#   promotional text: https://developer.apple.com/help/app-store-connect/reference/app-information/platform-version-information
#   event media: https://developer.apple.com/help/app-store-connect/reference/in-app-events/in-app-event-media-and-audio-specifications
#   10 screenshots per set: https://developer.apple.com/help/app-store-connect/reference/app-information/screenshot-specifications
#   70 pages per app: https://developer.apple.com/help/app-store-connect/create-custom-product-pages/configure-multiple-product-page-versions
LIMITS = {"promotional_text": 170, "reference_name": 64, "name": 30, "short": 50, "long": 120}
MAX_PAGES, MAX_SHOTS = 70, 10
SHOT_SIZE, CARD_SIZE, DETAILS_SIZE = (1320, 2868), (1920, 1080), (1080, 1920)
MAX_EVENT, MIN_EVENT, MAX_LEAD = timedelta(days=31), timedelta(minutes=15), timedelta(days=14)
# Enums of AppEventCreateRequest in Apple's App Store Connect API OpenAPI spec 4.6.1.
BADGES = {"LIVE_EVENT", "PREMIERE", "CHALLENGE", "COMPETITION", "NEW_SEASON", "MAJOR_UPDATE", "SPECIAL_EVENT"}
PURPOSES = {"APPROPRIATE_FOR_ALL_USERS", "ATTRACT_NEW_USERS", "KEEP_ACTIVE_USERS_INFORMED", "BRING_BACK_LAPSED_USERS"}
PRIORITIES = {"HIGH", "NORMAL"}
# purchaseRequirement is a plain string in Apple's spec and docs; these two are what API clients send.
PURCHASE = {"NO_COST_ASSOCIATED", "IN_APP_PURCHASE"}

# Public text rules: no dashes as punctuation, no prices.
DASH = re.compile(r"\s-\s|[–—]")
PRICE = re.compile(r"[€$£]|\bEUR\b|\bKč\b|\d+[.,]\d\d\b")


def load(fl: Path) -> dict:
    return json.loads((fl / "store_marketing.json").read_text())


def lang(locale: str) -> str:
    return locale.split("-")[0]


def md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def image_size(path: Path) -> tuple[int, int] | None:
    """(width, height) of a PNG or baseline/progressive JPEG; None for anything else."""
    data = path.read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", data[16:24])
    i = 2
    while data[:2] == b"\xff\xd8" and i + 9 < len(data) and data[i] == 0xFF:
        if data[i + 1] in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack(">HH", data[i + 5: i + 9])
            return w, h
        i += 2 + struct.unpack(">H", data[i + 2: i + 4])[0]
    return None


def text_problems(where: str, text: str, limit: int) -> list[str]:
    out = [f"{where}: {len(text)} characters, Apple allows {limit}"] if len(text) > limit else []
    out += [f"{where}: dash as punctuation"] if DASH.search(text) else []
    return out + ([f"{where}: looks like a price"] if PRICE.search(text) else [])


def check(content: dict, fl: Path, locales: list[str]) -> list[str]:
    """Everything Apple or the public text rules would refuse, before a single write."""
    out, langs = [], sorted({lang(loc) for loc in locales})
    pages = content["custom_pages"]
    if len(pages) > MAX_PAGES or len({p["name"] for p in pages}) != len(pages):
        out.append(f"custom pages: at most {MAX_PAGES}, names unique")
    for p in pages:
        if not 1 <= len(p["screenshots"]) <= MAX_SHOTS:
            out.append(f"{p['name']}: 1 to {MAX_SHOTS} screenshots")
        for lg in langs:
            out += text_problems(f"{p['name']} {lg} promotional text", p["promotional_text"].get(lg, ""), LIMITS["promotional_text"])
            for name in p["screenshots"]:
                f = fl / "screenshots" / lg / name
                if not f.exists() or image_size(f) != SHOT_SIZE:
                    out.append(f"{p['name']} {lg}: {name} missing or not {SHOT_SIZE[0]}x{SHOT_SIZE[1]}")
    events = content["events"]
    if len({e["reference_name"] for e in events}) != len(events):
        out.append("events: reference names unique (the steps find an event by it)")
    for ev in events:
        out += event_problems(ev, fl, langs)
    return out


def image_path(fl: Path, ev: dict, key: str, lg: str) -> Path:
    """An event image; a path with {lang} has one file per language (the picture shows the app in it)."""
    return fl / ev[key].format(lang=lg)


def event_problems(ev: dict, fl: Path, langs: list[str]) -> list[str]:
    out, ref = [], ev["reference_name"]
    out += text_problems(f"event {ref} reference name", ev["reference_name"], LIMITS["reference_name"])
    if not (ev.get("deep_link") or "").startswith("https://"):
        out.append(f"event {ref} deep_link: App Store Connect requires one before review (a universal link)")
    for key, allowed in (("badge", BADGES), ("purpose", PURPOSES), ("priority", PRIORITIES), ("purchase_requirement", PURCHASE)):
        if ev[key] not in allowed:
            out.append(f"event {ref} {key}: {ev[key]} not one of {sorted(allowed)}")
    for lg in langs:
        t = ev["texts"].get(lg, {})
        for key in ("name", "short", "long"):
            out += text_problems(f"event {ref} {lg} {key}", t.get(key, ""), LIMITS[key])
    length = when(ev["event_end"]) - when(ev["event_start"])
    if not MIN_EVENT <= length <= MAX_EVENT:
        out.append(f"event {ref} lasts {length}, Apple allows 15 minutes to 31 days")
    if ev["publish_start"] != "earliest" and not timedelta(0) <= when(ev["event_start"]) - when(ev["publish_start"]) <= MAX_LEAD:
        out.append(f"event {ref} publish_start must be 0 to 14 days before the start")
    for key, size in (("card_image", CARD_SIZE), ("details_image", DETAILS_SIZE)):
        for path in sorted({image_path(fl, ev, key, lg) for lg in langs}):
            if not path.exists() or image_size(path) != size:
                out.append(f"event {ref} {key}: {path.relative_to(fl)} missing or not {size[0]}x{size[1]}")
    return out


def when(value: str) -> datetime:
    return datetime.fromisoformat(value).astimezone(UTC)


def stamp(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def publish_start(ev: dict, now: datetime) -> datetime:
    """'earliest' = Apple's 14-day maximum before the start, or the next full hour when that is past."""
    if ev["publish_start"] != "earliest":
        return when(ev["publish_start"])
    next_hour = now.astimezone(UTC).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    return max(when(ev["event_start"]) - MAX_LEAD, next_hour)
