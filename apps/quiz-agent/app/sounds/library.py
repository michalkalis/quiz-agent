"""The clips sound questions play, with their rights (#267 — sound questions).

Every clip ships with the server next to ``manifest.json``, which names its
author, licence and source. The manifest is the gate: a clip that is not in it
has no recorded rights, so it is neither served nor asked about. File names
are neutral on purpose, because the URL reaches the phone before the answer.
"""

from __future__ import annotations

import asyncio
import io
import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

import sentry_sdk

logger = logging.getLogger(__name__)

CLIPS_DIR = Path(__file__).parent / "clips"
MANIFEST_PATH = Path(__file__).parent / "manifest.json"
URL_PREFIX = "/api/v1/sounds/"
OWN_WORK = "own work"

# The breath between the voice and the clip, so the clip is not heard as part
# of the sentence.
GAP_MS = 450
CLIP_PEAK_DBFS = -1.0


@lru_cache(maxsize=1)
def manifest() -> dict[str, dict[str, Any]]:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def clip_name(media_url: Optional[str]) -> Optional[str]:
    """The clip a question's ``media_url`` points at; None = no known clip."""
    if not media_url or not media_url.startswith(URL_PREFIX):
        return None
    name = media_url.removeprefix(URL_PREFIX)
    return name if name in manifest() else None


def clip_bytes(name: str) -> Optional[bytes]:
    """The clip itself. Only a name from the manifest ever reaches the disk."""
    if name not in manifest():
        return None
    return (CLIPS_DIR / name).read_bytes()


def media_credit(media_url: Optional[str]) -> Optional[dict[str, str]]:
    """The credit line shown with the result. None for our own sounds, which
    need no credit, and for anything that is not one of our clips."""
    name = clip_name(media_url)
    if name is None or manifest()[name]["license"] == OWN_WORK:
        return None
    keys = ("author", "license", "license_url", "source_page", "changes")
    return {k: manifest()[name][k] for k in keys if manifest()[name].get(k)}


def all_credits() -> list[dict[str, str]]:
    """Every credit we owe, for the list in the app's settings. The result card
    alone does not reach a player who skips the question."""
    credits = (media_credit(URL_PREFIX + name) for name in sorted(manifest()))
    return [c for c in credits if c is not None]


@lru_cache(maxsize=64)
def _joined(speech: bytes, name: str) -> bytes:
    from pydub import AudioSegment

    voice = AudioSegment.from_file(io.BytesIO(speech), format="mp3")
    clip = AudioSegment.from_file(io.BytesIO(clip_bytes(name) or b""), format="mp3")
    clip = clip.apply_gain(CLIP_PEAK_DBFS - clip.max_dBFS)
    # The clip's own rate wins: speech at 24 kHz would dull a bird or a bell.
    voice = voice.set_frame_rate(clip.frame_rate).set_channels(1)
    gap = AudioSegment.silent(duration=GAP_MS, frame_rate=clip.frame_rate)
    buffer = io.BytesIO()
    (voice + gap + clip.set_channels(1)).export(buffer, format="mp3", bitrate="96k")
    return buffer.getvalue()


async def speech_with_clip(speech: bytes, media_url: Optional[str]) -> bytes:
    """The question read aloud with its clip right after it, as one recording,
    so the phone's playback and microphone order stays what it is today.

    If joining fails the voice alone still plays (the clip has its own button),
    but never silently.
    """
    name = clip_name(media_url)
    if name is None:
        return speech
    try:
        return await asyncio.to_thread(_joined, speech, name)
    except Exception as e:
        logger.warning("Joining clip %s to the question failed: %r", name, e)
        sentry_sdk.capture_exception(e)
        return speech
