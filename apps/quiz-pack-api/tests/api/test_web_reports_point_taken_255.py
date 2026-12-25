"""Reports page: badge when a reporter gave themself the point (#255, step 255.5).

Why it matters: a player who reports "my answer was refused" and then took the
point is a different signal from one who only reported. The founder reads those
first, so the badge must sit on the right player and the card must rise to the top.
"""

import uuid
from datetime import UTC, datetime

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.api.test_web_reports_255 import ADMIN, _insert, reports_table  # noqa: F401

BADGE = "Hráč si pripísal bod"


async def _accept(session: AsyncSession, account: str, question_id: str) -> None:
    await session.execute(
        text(
            "INSERT INTO answer_acceptances (id, account_id, question_id, session_id,"
            " submitted_text, created_at) VALUES (:id, :a, :q, 's', 'x', :ts)"
        ),
        {"id": uuid.uuid4(), "a": account, "q": question_id, "ts": datetime.now(UTC)},
    )
    await session.commit()


async def test_badge_only_on_the_reporter_who_took_the_point(
    ratings_client: httpx.AsyncClient,
    reports_table: AsyncSession,  # noqa: F811
) -> None:
    """Badging every reporter of the question would blame players who did not."""
    await _insert(reports_table, question_id="q", subject="u1", body="Prvý text")
    await _insert(reports_table, question_id="q", subject="u2", body="Druhý text")
    await _accept(reports_table, "u2", "q")
    html = (await ratings_client.get("/web/reports", headers=ADMIN)).text
    assert html.count(BADGE) == 1
    assert BADGE in html.split("Druhý text")[1].split("</li>")[0]
    assert BADGE not in html.split("Prvý text")[1].split("</li>")[0]


async def test_acceptance_by_non_reporter_shows_nothing(
    ratings_client: httpx.AsyncClient,
    reports_table: AsyncSession,  # noqa: F811
) -> None:
    """Someone who took the point but never reported is not part of this page."""
    await _insert(reports_table, question_id="q", subject="u1", body="Text")
    await _accept(reports_table, "other", "q")
    await _accept(reports_table, "u1", "different-question")
    html = (await ratings_client.get("/web/reports", headers=ADMIN)).text
    assert BADGE not in html


async def test_cards_with_badge_come_first(
    ratings_client: httpx.AsyncClient,
    reports_table: AsyncSession,  # noqa: F811
) -> None:
    """Point-takers are the cases to read first, even with fewer reporters."""
    await _insert(reports_table, question_id="many", subject="u1")
    await _insert(reports_table, question_id="many", subject="u2")
    await _insert(reports_table, question_id="few", subject="u3", answer="abc")
    await _accept(reports_table, "u3", "few")
    html = (await ratings_client.get("/web/reports", headers=ADMIN)).text
    assert html.index("ID: few") < html.index("ID: many")


async def test_page_renders_with_no_acceptances(
    ratings_client: httpx.AsyncClient,
    reports_table: AsyncSession,  # noqa: F811
) -> None:
    """The common case: nobody took a point; order and page stay as before."""
    await _insert(reports_table, question_id="many", subject="u1")
    await _insert(reports_table, question_id="many", subject="u2")
    await _insert(reports_table, question_id="few", subject="u3")
    resp = await ratings_client.get("/web/reports", headers=ADMIN)
    assert resp.status_code == 200
    assert BADGE not in resp.text
    assert resp.text.index("ID: many") < resp.text.index("ID: few")
