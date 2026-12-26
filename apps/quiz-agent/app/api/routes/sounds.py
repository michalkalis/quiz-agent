"""The clip of a sound question on its own (#267 — sound questions).

The question audio already ends with the clip; this route is for the "play the
sound" button on the question and on the result. Public like any static file:
the name says nothing about the answer.
"""

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from ...rate_limit import limiter
from ...sounds.library import clip_bytes

router = APIRouter(tags=["Sounds"])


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
