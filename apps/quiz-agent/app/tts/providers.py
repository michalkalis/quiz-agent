"""Pluggable TTS synthesis backends (ElevenLabs / OpenAI).

Founder call 2026-07-26: ElevenLabs becomes the primary voice (George reads
both English and Slovak well), with the incumbent OpenAI TTS kept as a live
backup rather than deleted — so the two must be swappable by config, not by
code change. `TTS_PROVIDER` picks the primary; `TTS_FALLBACK_PROVIDER` picks
who covers a synthesis failure (quota exhausted, upstream 5xx). Caching,
volume boost and the static-feedback tier stay in `TTSService`, which is
provider-agnostic — a provider here only turns text into MP3 bytes.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Optional, Protocol, runtime_checkable

import httpx
import openai
from quiz_shared.llm import factory as llm_factory

from ..monitoring.provider_alerts import (
    report_elevenlabs_refusal,
    report_openai_refusal,
)
from .voices import (
    ELEVENLABS_CYRILLIC_MODEL,
    ELEVENLABS_CYRILLIC_STABILITY,
    ELEVENLABS_CYRILLIC_STABILITY_MODEL,
    ELEVENLABS_DEFAULT_MODEL,
    ELEVENLABS_DEFAULT_VOICE,
    ELEVENLABS_OUTPUT_FORMAT,
    OPENAI_DEFAULT_MODEL,
    OPENAI_DEFAULT_VOICE,
    TTS_FORMAT,
    ELEVENLABS_NO_SPEED_MODELS,
    TTS_SPEED,
    SpeechStyle,
)

logger = logging.getLogger(__name__)

_CYRILLIC_RE = re.compile(r"[\u0400-\u04FF]")

ELEVENLABS_TTS_URL = "https://api.elevenlabs.io/v1/text-to-speech"

# A long question plus network round-trip; ElevenLabs streams the whole clip
# before returning, so this is generous on purpose. With a backup configured
# the primary is cut off sooner (`PRIMARY_TTS_TIMEOUT_S`); this full wait only
# applies when nothing else could speak the text.
ELEVENLABS_TIMEOUT_SECONDS = 30.0

# #235: how long the primary voice may take before the backup voice speaks
# instead. The app stops waiting for question audio after 10 s
# (iOS `audioDownloadTimeout`), and a slow, not failed, ElevenLabs used to hold
# the request for the whole 30 s above, so the player heard nothing. 6 s leaves
# the backup (OpenAI tts-1, a question-length clip in a couple of seconds) about
# 4 s plus the volume boost and cache write inside those 10 s. It is the same
# split the answer path uses: Claude gets 6 s, its fallback the rest
# (`CLAUDE_TIMEOUT_S` in hot_path_llm). A healthy primary answers a question in
# a second or two, so the limit only trips when it is truly slow.
PRIMARY_TTS_TIMEOUT_S = 6.0


def is_cyrillic(text: str) -> bool:
    """Cyrillic text means Ukrainian (#231), the only Cyrillic quiz language."""
    return bool(_CYRILLIC_RE.search(text))


@runtime_checkable
class TTSProvider(Protocol):
    """Turns text into MP3 bytes. One implementation per vendor."""

    name: str
    default_voice: str

    async def synthesize(
        self, text: str, voice: str, style: Optional[SpeechStyle] = None
    ) -> bytes: ...


class OpenAITTSProvider:
    """The incumbent backend (kept as backup, see module docstring)."""

    name = "openai"

    def __init__(self, model: str = OPENAI_DEFAULT_MODEL, voice: Optional[str] = None):
        # TTS is direct-only: OpenRouter does not serve OpenAI TTS (issue #53).
        self.client = llm_factory.openai_client(async_=True, direct=True)
        self.model = model
        self.default_voice = voice or OPENAI_DEFAULT_VOICE

    async def synthesize(
        self, text: str, voice: str, style: Optional[SpeechStyle] = None
    ) -> bytes:
        # The backup reads at the language's speed too, so a fallback clip
        # does not sound slower than the George clips around it.
        speed = style.speed if style and style.speed else TTS_SPEED
        try:
            response = await self.client.audio.speech.create(
                model=self.model,
                voice=voice,
                input=text,
                response_format=TTS_FORMAT,
                speed=speed,
            )
        except openai.APIStatusError as exc:
            report_openai_refusal("tts", exc)
            raise
        return response.content


class ElevenLabsTTSProvider:
    """Primary backend. Shares `ELEVENLABS_API_KEY` with realtime STT.

    That shared key is why a synthesis failure must not be fatal: the key
    carries one credit budget for both reading questions *and* transcribing
    answers, so exhausting it would otherwise take the whole voice loop down.
    """

    name = "elevenlabs"

    def __init__(
        self,
        model: str = ELEVENLABS_DEFAULT_MODEL,
        voice: Optional[str] = None,
        api_key: Optional[str] = None,
        cyrillic_model: str = ELEVENLABS_CYRILLIC_MODEL,
    ):
        self.model = model
        self.cyrillic_model = cyrillic_model
        self.default_voice = voice or ELEVENLABS_DEFAULT_VOICE
        self._api_key = api_key

    @property
    def api_key(self) -> Optional[str]:
        # Read late, not at construction: tests and the RC-style env reloads
        # mutate the environment after services are wired up.
        return self._api_key or os.environ.get("ELEVENLABS_API_KEY")

    def model_for(self, text: str, style: Optional[SpeechStyle] = None) -> str:
        """The language is in the text: Cyrillic means Ukrainian (#231).
        Otherwise the language's style may name its own model."""
        if is_cyrillic(text):
            return self.cyrillic_model
        return (style.model if style else None) or self.model

    def payload_for(self, text: str, style: Optional[SpeechStyle] = None) -> dict:
        """Request body; Ukrainian on v3 also pins v3's most stable setting."""
        model = self.model_for(text, style)
        payload = {"text": text, "model_id": model}
        voice_settings = {}
        if is_cyrillic(text) and model == ELEVENLABS_CYRILLIC_STABILITY_MODEL:
            voice_settings["stability"] = ELEVENLABS_CYRILLIC_STABILITY
        if style and style.speed and model not in ELEVENLABS_NO_SPEED_MODELS:
            voice_settings["speed"] = style.speed
        if voice_settings:
            payload["voice_settings"] = voice_settings
        if style and style.language_code:
            payload["language_code"] = style.language_code
        return payload

    def cache_variant(
        self, text: str, style: Optional[SpeechStyle] = None
    ) -> Optional[str]:
        """What shapes Cyrillic audio besides (text, voice): the model and every
        setting sent, so a change to any makes new clips instead of replaying
        old ones (#231). None for Latin text keeps its cache keys unchanged."""
        if not is_cyrillic(text):
            return None
        # `language_code` only pins the language (Ukrainian must never be guessed
        # as Russian); it does not change the voice's sound, so already cached
        # clips keep their key.
        sent = {
            k: v
            for k, v in self.payload_for(text, style).items()
            if k not in ("text", "language_code")
        }
        return json.dumps(sent, sort_keys=True)

    async def synthesize(
        self, text: str, voice: str, style: Optional[SpeechStyle] = None
    ) -> bytes:
        api_key = self.api_key
        if not api_key:
            raise RuntimeError("ELEVENLABS_API_KEY is not set")

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{ELEVENLABS_TTS_URL}/{voice}",
                params={"output_format": ELEVENLABS_OUTPUT_FORMAT},
                headers={"xi-api-key": api_key, "Content-Type": "application/json"},
                json=self.payload_for(text, style),
                timeout=ELEVENLABS_TIMEOUT_SECONDS,
            )

        if response.status_code != 200:
            # #200: a quota/auth refusal is silent otherwise — the fallback
            # voice keeps the quiz going, so only an alert gets it noticed.
            report_elevenlabs_refusal("tts", response.status_code, response.text)
            # Quota exhaustion arrives as 401 quota_exceeded, not 429 — surface
            # the upstream body so the log says *why* the fallback kicked in.
            raise RuntimeError(
                f"ElevenLabs TTS {response.status_code}: {response.text[:200]}"
            )

        return response.content


_BUILDERS = {
    "elevenlabs": ElevenLabsTTSProvider,
    "openai": OpenAITTSProvider,
}


def build_provider(
    name: str,
    model: Optional[str] = None,
    voice: Optional[str] = None,
    cyrillic_model: Optional[str] = None,
) -> TTSProvider:
    """Instantiate a provider by name (`elevenlabs` / `openai`)."""
    builder = _BUILDERS.get(name.strip().lower())
    if builder is None:
        raise ValueError(
            f"Unknown TTS provider {name!r} (expected one of {sorted(_BUILDERS)})"
        )
    kwargs = {}
    if model:
        kwargs["model"] = model
    if cyrillic_model and builder is ElevenLabsTTSProvider:
        kwargs["cyrillic_model"] = cyrillic_model
    if voice:
        kwargs["voice"] = voice
    return builder(**kwargs)
