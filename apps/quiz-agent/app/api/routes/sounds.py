"""The clip of a sound question on its own (#267 — sound questions).

The question audio already ends with the clip; this route is for the "play the
sound" button on the question and on the result. Public like any static file:
the name says nothing about the answer.
"""

from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel

from ...rate_limit import limiter
from ...sounds.library import all_credits, clip_bytes

router = APIRouter(tags=["Sounds"])


class SoundCredit(BaseModel):
    author: str
    license: str
    license_url: Optional[str] = None
    source_page: Optional[str] = None
    changes: Optional[str] = None


class SoundCreditsResponse(BaseModel):
    credits: list[SoundCredit]


@router.get("/sound-credits", response_model=SoundCreditsResponse)
@limiter.limit("60/minute")
async def get_sound_credits(request: Request) -> SoundCreditsResponse:
    """Authors and licences of the borrowed clips, for the app's settings."""
    return SoundCreditsResponse(credits=all_credits())


@router.get("/sounds/{name}")
@limiter.limit("60/minute")
async def get_sound(request: Request, name: str) -> Response:
    """One clip by the name in the question's ``media_url``."""
    audio = clip_bytes(name)
    if audio is None:
        raise HTTPException(status_code=404, detail="Sound not found")
    return Response(
        content=audio,
        media_type="audio/mpeg",
        # One hour: a clip taken down must be gone from phones the same day.
        headers={"Cache-Control": "public, max-age=3600"},
    )
