"""When a rater link works and when it must not (#266).

The rating page needs no sign-in, so the link is the whole access control. Two
things made that unsafe: the link was the batch id, which exports and docs quote
freely, and it worked forever. These tests pin what replaced it: a separate
secret, an expiry, and a round that ends when its ratings are taken for
processing. Every "refused" case is checked on all three rater routes, because
leaving one open leaves the round open.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import pytest
from app.db.models.rating import Rating, RatingBatch
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from tests.api.conftest import TEST_ADMIN_KEY

ADMIN = {"X-Admin-Key": TEST_ADMIN_KEY}
QUESTION = "Which planet has the shortest day?"
SCORE = {"rater": "Michal", "qid": "q01", "score": 8}


async def _create(client: httpx.AsyncClient, **extra: Any) -> dict[str, Any]:
    resp = await client.post(
        "/v1/ratings/batches",
        json={
            "title": "Kolo 3",
            "questions": [{"qid": "q01", "question": QUESTION, "answer": "Jupiter"}],
            **extra,
        },
        headers=ADMIN,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _assert_works(client: httpx.AsyncClient, link: str) -> None:
    page = await client.get(f"/web/rate/{link}?rater=Michal")
    assert page.status_code == 200 and QUESTION in page.text
    assert (await client.get(f"/v1/ratings/batches/{link}")).status_code == 200
    saved = await client.put(f"/v1/ratings/batches/{link}/ratings", json=SCORE)
    assert saved.status_code == 200, saved.text


async def _assert_dead(
    client: httpx.AsyncClient, session: AsyncSession, link: str, expected: int
) -> None:
    """No route shows a question, and a write changes nothing in the store."""
    snapshot = select(func.count(Rating.id), func.sum(Rating.score))
    before = (await session.execute(snapshot)).one()

    page = await client.get(f"/web/rate/{link}?rater=Michal")
    view = await client.get(f"/v1/ratings/batches/{link}?rater=Michal")
    write = await client.put(
        f"/v1/ratings/batches/{link}/ratings", json={**SCORE, "score": 1}
    )

    assert [page.status_code, view.status_code, write.status_code] == [expected] * 3
    assert QUESTION not in page.text and QUESTION not in view.text
    # The founder opens links on a phone: he gets a sentence, not raw JSON.
    assert "Tento odkaz už neplatí" in page.text
    assert (await session.execute(snapshot)).one() == before


async def test_fresh_link_works_without_sign_in(
    ratings_client: httpx.AsyncClient,
) -> None:
    await _assert_works(ratings_client, (await _create(ratings_client))["link_token"])


async def test_batch_id_opens_nothing(
    ratings_client: httpx.AsyncClient, test_session: AsyncSession
) -> None:
    """The id is quoted in exports and docs; it must not be a way in."""
    created = await _create(ratings_client)
    await _assert_dead(ratings_client, test_session, created["batch_id"], 404)


async def test_batches_from_before_the_link_secret_are_unreachable(
    ratings_client: httpx.AsyncClient, test_session: AsyncSession
) -> None:
    """The migration leaves old rows with no link, which must mean no access."""
    old = RatingBatch(
        title="Old round", questions=[{"qid": "q01", "question": QUESTION}], mapping={}
    )
    test_session.add(old)
    await test_session.commit()
    await _assert_dead(ratings_client, test_session, str(old.id), 404)


async def test_expired_link_is_refused(
    ratings_client: httpx.AsyncClient, test_session: AsyncSession
) -> None:
    created = await _create(ratings_client)
    await _assert_works(ratings_client, created["link_token"])
    await test_session.execute(
        update(RatingBatch).values(
            link_expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)
        )
    )
    await test_session.commit()
    await _assert_dead(ratings_client, test_session, created["link_token"], 410)


async def test_closed_round_is_refused_and_keeps_its_ratings(
    ratings_client: httpx.AsyncClient, test_session: AsyncSession
) -> None:
    created = await _create(ratings_client)
    await _assert_works(ratings_client, created["link_token"])
    url = f"/v1/ratings/batches/{created['batch_id']}/close"

    closed = await ratings_client.post(url, headers=ADMIN)
    assert closed.status_code == 200, closed.text
    # A retried export closes again; the original end of the round must stand.
    assert (await ratings_client.post(url, headers=ADMIN)).json() == closed.json()

    await _assert_dead(ratings_client, test_session, created["link_token"], 410)
    assert await test_session.scalar(select(Rating.score)) == SCORE["score"]


async def test_new_link_resumes_the_round_and_kills_the_old_one(
    ratings_client: httpx.AsyncClient, test_session: AsyncSession
) -> None:
    created = await _create(ratings_client)
    base = f"/v1/ratings/batches/{created['batch_id']}"
    await ratings_client.post(f"{base}/close", headers=ADMIN)

    renewed = await ratings_client.post(f"{base}/link", json={}, headers=ADMIN)
    assert renewed.status_code == 200, renewed.text
    await _assert_works(ratings_client, renewed.json()["link_token"])
    await _assert_dead(ratings_client, test_session, created["link_token"], 404)


@pytest.mark.parametrize("action", ["close", "link"])
async def test_managing_a_round_needs_admin(
    ratings_client: httpx.AsyncClient, action: str
) -> None:
    created = await _create(ratings_client)
    url = f"/v1/ratings/batches/{created['batch_id']}/{action}"
    assert (await ratings_client.post(url, json={})).status_code == 401
    await _assert_works(ratings_client, created["link_token"])

    unknown = f"/v1/ratings/batches/{uuid.uuid4()}/{action}"
    resp = await ratings_client.post(unknown, json={}, headers=ADMIN)
    assert resp.status_code == 404


async def test_link_lifetime_defaults_to_two_weeks_and_is_capped(
    ratings_client: httpx.AsyncClient,
) -> None:
    created = await _create(ratings_client)
    left = datetime.fromisoformat(created["link_expires_at"]) - datetime.now(
        timezone.utc
    )
    assert timedelta(days=13) < left <= timedelta(days=14)
    too_long = await ratings_client.post(
        "/v1/ratings/batches",
        json={
            "title": "x",
            "questions": [{"qid": "q01", "question": QUESTION}],
            "expires_in_days": 365,
        },
        headers=ADMIN,
    )
    assert too_long.status_code == 422


async def test_database_never_holds_the_link_itself(
    ratings_client: httpx.AsyncClient, test_session: AsyncSession
) -> None:
    """A database dump must not hand out working links."""
    link = (await _create(ratings_client))["link_token"]
    row = (await test_session.execute(select(RatingBatch))).scalars().one()
    assert link not in {str(getattr(row, c.key)) for c in RatingBatch.__table__.columns}


async def test_page_does_not_leak_its_own_url(
    ratings_client: httpx.AsyncClient,
) -> None:
    """Cards link out to question sources; the Referer must not carry the link."""
    link = (await _create(ratings_client))["link_token"]
    headers = (await ratings_client.get(f"/web/rate/{link}")).headers
    assert headers["Referrer-Policy"] == "no-referrer"
    assert headers["Cache-Control"] == "no-store"
    assert "noindex" in headers["X-Robots-Tag"]
