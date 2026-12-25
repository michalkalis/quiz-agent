"""#255 (255.4) — pulled questions on the founder's "Hlásenia" page.

A question pulled after 3 reporters stays out of draws until the founder
decides. The tests guard that the decision is explicit (POST + admin key,
never a GET), happens once (a stale page or double click changes nothing),
and that a pulled question is shown once, in the decision section.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.api.conftest import TEST_ADMIN_KEY
from tests.api.test_web_reports_255 import _insert, reports_table  # noqa: F401

ADMIN = {"X-Admin-Key": TEST_ADMIN_KEY}
SECTION = "Stiahnuté, čaká na tvoje rozhodnutie"


async def _pull(
    session: AsyncSession, qid: str, status: str = "pulled", decided_days_ago=None
) -> None:
    now = datetime.now(timezone.utc)
    decided = (
        now - timedelta(days=decided_days_ago) if decided_days_ago is not None else None
    )
    await session.execute(
        text(
            "INSERT INTO question_pulls (id, question_id, pulled_at, reason_counts,"
            " reporter_count, status, decided_at) VALUES (:i, :q, :p,"
            " CAST(:rc AS jsonb), 3, :s, :d)"
        ),
        {
            "i": uuid.uuid4(),
            "q": qid,
            "p": now - timedelta(days=5),
            "rc": json.dumps({"wrong_fact": 3}),
            "s": status,
            "d": decided,
        },
    )
    await session.commit()


async def _row(session: AsyncSession, qid: str):
    return (
        await session.execute(
            text("SELECT status, decided_at FROM question_pulls WHERE question_id=:q"),
            {"q": qid},
        )
    ).one()


async def _three_reports(session: AsyncSession, qid: str) -> None:
    for u in ("u1", "u2", "u3"):
        await _insert(session, question_id=qid, subject=u, reasons=["wrong_fact"])


async def test_section_hidden_when_nothing_is_pulled(
    ratings_client: httpx.AsyncClient, reports_table: AsyncSession
) -> None:
    await _insert(reports_table, question_id="plain", subject="u1")
    html = (await ratings_client.get("/web/reports", headers=ADMIN)).text
    assert SECTION not in html and "Vrátiť do hry" not in html
    assert "ID: plain" in html


async def test_pulled_question_shown_once_in_decision_section(
    ratings_client: httpx.AsyncClient, reports_table: AsyncSession
) -> None:
    """Listing it twice would let the founder decide from the wrong copy."""
    await _three_reports(reports_table, "pulled-1")
    await _insert(reports_table, question_id="other", subject="u9")
    await _pull(reports_table, "pulled-1")
    html = (await ratings_client.get("/web/reports", headers=ADMIN)).text
    assert SECTION in html
    assert html.count("ID: pulled-1") == 1
    assert html.index("ID: pulled-1") < html.index("ID: other")
    assert "Vrátiť do hry" in html and "Vyradiť" in html and "confirm(" in html
    assert "Stiahnutá " in html


async def test_pulled_question_stays_when_testers_hidden(
    ratings_client: httpx.AsyncClient, reports_table: AsyncSession
) -> None:
    for u in ("t1", "t2", "t3"):
        await _insert(
            reports_table, question_id="tpull", subject=u, channel="testflight"
        )
    await _pull(reports_table, "tpull")
    html = (
        await ratings_client.get("/web/reports?hide_testers=true", headers=ADMIN)
    ).text
    assert html.count("ID: tpull") == 1


async def test_return_and_retire_set_status_and_decided_at(
    ratings_client: httpx.AsyncClient, reports_table: AsyncSession
) -> None:
    await _pull(reports_table, "r-1")
    await _pull(reports_table, "r-2")
    back = await ratings_client.post(
        "/web/reports/pulls/r-1/return", headers=ADMIN, follow_redirects=False
    )
    assert back.status_code == 303 and back.headers["location"] == "/web/reports"
    await ratings_client.post("/web/reports/pulls/r-2/retire", headers=ADMIN)
    r1, r2 = await _row(reports_table, "r-1"), await _row(reports_table, "r-2")
    assert r1.status == "returned" and r1.decided_at is not None
    assert r2.status == "retired" and r2.decided_at is not None


async def test_deciding_twice_changes_nothing(
    ratings_client: httpx.AsyncClient, reports_table: AsyncSession
) -> None:
    """A stale page must not flip a decision already taken."""
    await _pull(reports_table, "twice")
    await ratings_client.post("/web/reports/pulls/twice/retire", headers=ADMIN)
    first = await _row(reports_table, "twice")
    resp = await ratings_client.post(
        "/web/reports/pulls/twice/return", headers=ADMIN, follow_redirects=True
    )
    assert resp.status_code == 200  # redirected to the normal page
    assert tuple(await _row(reports_table, "twice")) == tuple(first)
    assert first.status == "retired"


async def test_post_without_admin_key_is_rejected_and_changes_nothing(
    ratings_client: httpx.AsyncClient, reports_table: AsyncSession
) -> None:
    await _pull(reports_table, "locked")
    resp = await ratings_client.post("/web/reports/pulls/locked/retire")
    assert resp.status_code == 401
    assert (await _row(reports_table, "locked")).status == "pulled"


async def test_get_cannot_change_status(
    ratings_client: httpx.AsyncClient, reports_table: AsyncSession
) -> None:
    """A link, prefetch or crawler issues GETs; a decision must not hide there."""
    await _pull(reports_table, "getonly")
    resp = await ratings_client.get("/web/reports/pulls/getonly/retire", headers=ADMIN)
    assert resp.status_code in (404, 405)
    assert (await _row(reports_table, "getonly")).status == "pulled"


async def test_history_lists_last_20_decided_with_slovak_status(
    ratings_client: httpx.AsyncClient, reports_table: AsyncSession
) -> None:
    for n in range(22):
        await _pull(
            reports_table,
            f"h-{n:02d}",
            status="retired" if n == 0 else "returned",
            decided_days_ago=n + 1,
        )
    html = (await ratings_client.get("/web/reports", headers=ADMIN)).text
    assert "Rozhodnuté (20)" in html
    assert "vyradená" in html and "vrátená" in html
    assert "h-00" in html and "h-19" in html and "h-20" not in html
