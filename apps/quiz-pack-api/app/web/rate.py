"""`GET /web/rate/{link_token}` — the multi-rater blind rating page (issue #154).

A SEPARATE router from `web/routes.py` on purpose. That module gates every
route with `require_admin` at the router level, which is exactly right for the
admin question tool and exactly wrong here: raters are people the founder sends
a link to, and D25 rules out any auth system. The secret in the link is the
capability — it expires and dies when the round is closed (#266) — so this router carries no dependency — and because the gate is expressed as a
router-level dependency rather than per-route, the split is what keeps the
admin pages gated while this one is open.

The page only ever receives `RatingBatch.questions` (already blinded);
`mapping` stays on the row.
"""

from __future__ import annotations

import json
import os
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession

from ..api.v1.ratings_store import load_batch_by_link
from ..db.session import get_session

templates = Jinja2Templates(directory=os.path.join(os.path.dirname(__file__), "templates"))

# No `dependencies=[Depends(require_admin)]` — see the module docstring.
router = APIRouter(prefix="/web", tags=["web"])

# The URL is the secret: keep it out of caches, search engines and the Referer
# of the source links on the cards.
_PRIVATE_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex, nofollow",
}


def _json_for_script(value: object) -> str:
    """JSON safe to embed in a `<script>` block (no `</script>` breakout)."""
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


@router.get("/rate/{link_token}", response_class=HTMLResponse)
async def rate_page(
    request: Request,
    link_token: str,
    session: Annotated[AsyncSession, Depends(get_session)],
    rater: Optional[str] = None,
) -> HTMLResponse:
    """Serve the rating page; a dead link gets a readable page, not raw JSON."""
    try:
        batch = await load_batch_by_link(session, link_token)
    except HTTPException as exc:
        return templates.TemplateResponse(
            request,
            "rate_closed.html",
            status_code=exc.status_code,
            headers=_PRIVATE_HEADERS,
        )

    # Starlette 1.x signature is (request, name, context). The legacy
    # (name, {"request": ...}) form the admin pages in `routes.py` still use
    # was REMOVED in Starlette 1.0 and now raises — see the note in the #154
    # report; fixing those pages is out of this issue's scope.
    return templates.TemplateResponse(
        request,
        "rate.html",
        {
            "title": batch.title,
            # Blinded payload only. `batch.mapping` is deliberately not passed.
            "boot_json": _json_for_script(
                {
                    "batch_id": str(batch.id),
                    "link_token": link_token,
                    "rater": (rater or "").strip(),
                    "questions": batch.questions,
                }
            ),
        },
        headers=_PRIVATE_HEADERS,
    )
