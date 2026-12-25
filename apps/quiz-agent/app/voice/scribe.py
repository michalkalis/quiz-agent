"""One ElevenLabs Scribe call, shared by the gameplay fallback (2026-12-07)
and the beta shadow comparison (``stt_shadow``).

Callers own the switch, the budget and what a miss means; this only talks
to the API. Never logs the text (#193).
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import httpx

SCRIBE_URL = "https://api.elevenlabs.io/v1/speech-to-text"
SCRIBE_MODEL_ID = (
    "scribe_v3"  # the model measured on the 79 recordings (2026-12-04 replay)
)


@dataclass
class ScribeResult:
    text: str  # stripped; "" when Scribe heard nothing
    language: str | None  # what Scribe says it heard


async def scribe_transcribe(
    audio: bytes,
    language: str | None,
    keyterms: list[str] | None,
    model_id: str,
    timeout: float,
    filename: str = "answer.wav",
) -> ScribeResult | None:
    """Recognise ``audio`` once. ``None`` = the API answered with a non-200
    status; transport errors and timeouts raise."""
    data: dict = {"model_id": model_id, "tag_audio_events": "false"}
    if language:
        data["language_code"] = language
    if keyterms:
        data["keyterms"] = keyterms
    async with httpx.AsyncClient() as client:
        response = await client.post(
            SCRIBE_URL,
            headers={"xi-api-key": os.environ.get("ELEVENLABS_API_KEY", "")},
            data=data,
            files={"file": (filename, audio)},
            timeout=timeout,
        )
    if response.status_code != 200:
        return None
    body = response.json()
    return ScribeResult(
        text=(body.get("text") or "").strip(),
        language=body.get("language_code"),
    )
