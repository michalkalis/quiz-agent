"""The picture of an emoji puzzle (#269). Public like any static file: the name
says nothing about the answer."""

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from ...emoji.library import picture_bytes
from ...rate_limit import limiter

router = APIRouter(tags=["Emoji puzzles"])


@router.get("/emoji/{name}")
@limiter.limit("60/minute")
async def get_emoji_picture(request: Request, name: str) -> Response:
    """One picture by the name in the question's ``media_url``."""
    picture = picture_bytes(name)
    if picture is None:
        raise HTTPException(status_code=404, detail="Picture not found")
    return Response(
        content=picture,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=3600"},
    )
