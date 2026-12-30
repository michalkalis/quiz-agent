"""Emoji puzzles: a few emoji stand for a film, a song or a town (#269).

The pictures are drawn from Google's open Noto Color Emoji (OFL 1.1), never
from Apple's set, which App Review has refused as game content. They ship with
the server next to ``manifest.json``, which also holds the words the voice says
for each picture, so the puzzle can be played without looking (founder
2026-12-30). A picture that is not in the manifest is never asked about.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

PICTURES_DIR = Path(__file__).parent / "pictures"
MANIFEST_PATH = Path(__file__).parent / "manifest.json"
URL_PREFIX = "/api/v1/emoji/"
SUBTYPE = "emoji"

# Installed apps load a question's picture straight from its URL, so the
# address they get has to be a full one.
SITE = "https://api.trubbo.app"


@lru_cache(maxsize=1)
def manifest() -> dict[str, dict[str, Any]]:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def picture_name(media_url: Optional[str]) -> Optional[str]:
    """The picture a question's ``media_url`` points at; None = not one of ours."""
    path = (media_url or "").removeprefix(SITE)
    if not path.startswith(URL_PREFIX):
        return None
    name = path.removeprefix(URL_PREFIX)
    return name if name in manifest() else None


def picture_bytes(name: str) -> Optional[bytes]:
    """The picture itself. Only a name from the manifest ever reaches the disk."""
    if name not in manifest():
        return None
    return (PICTURES_DIR / name).read_bytes()


def public_url(media_url: Optional[str]) -> Optional[str]:
    """The full address of one of our pictures; anything else unchanged."""
    name = picture_name(media_url)
    return f"{SITE}{URL_PREFIX}{name}" if name else media_url


def spoken_pictures(media_url: Optional[str]) -> str:
    """What the voice says before the question, "" when it is no puzzle."""
    name = picture_name(media_url)
    return manifest()[name]["spoken"] if name else ""
