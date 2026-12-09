"""#255 — the founder's "Hlásenia" page (players report a problem with a question).

The page exists so the founder sees, in one place, which questions several
different people flagged. The tests guard the two numbers he acts on: the
count of DISTINCT accounts (one pushy player must not look like a crowd) and
the tester filter (TestFlight noise must not drown real players).
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.web.routes import group_reports, players_label
from tests.api.conftest import TEST_ADMIN_KEY

ADMIN = {"X-Admin-Key": TEST_ADMIN_KEY}
NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)


def _row(
    question_id,
    subject,
    *,
    channel="app_store",
    reasons=None,
    minutes=0,
    body=None,
    answer=None,
    verdict=None,
):
    return {
        "question_id": question_id,
        "subject_id": subject,
        "language": "sk",
        "build_channel": channel,
        "reasons": reasons or [],
        "text": body,
        "player_answer": answer,
        "verdict": verdict,
        "created_at": NOW - timedelta(minutes=minutes),
        "question_text": f"Otázka {question_id}",
        "correct_answer": None,
        "source_url": None,
        "correct_answer": None,
        "source_url": None,
    }


def test_two_reports_from_one_account_count_once() -> None:
    """One pushy player is one voice; the founder's "3 people" must mean 3."""
    rows = [
        _row("a", "u1", reasons=["wrong_fact"]),
        _row("a", "u1", reasons=["unclear"], minutes=1),
        _row("b", "u2", reasons=["wrong_fact"]),
        _row("b", "u3", reasons=["wrong_fact"], minutes=2),
    ]
    groups = group_reports(rows, hide_testers=False)
    assert [(g["question_id"], g["count"]) for g in groups] == [("b", 2), ("a", 1)]


def test_players_label_uses_slovak_plural_forms() -> None:
    """Slovak has three forms; the founder reads this page, 5 hráči is wrong."""
    assert [players_label(n) for n in (1, 2, 4, 5, 11)] == [
        "hráč",
        "hráči",
        "hráči",
        "hráčov",
        "hráčov",
    ]


def test_verdict_and_reasons_use_exact_slovak_labels() -> None:
    rows = [
        _row(
            "a",
            "u1",
            reasons=["wrong_fact", "language"],
            answer="x",
            verdict="incorrect",
        ),
        _row("a", "u2", reasons=["source"], answer="y", verdict="correct"),
    ]
    g = group_reports(rows, False)[0]
    assert {k for k, _ in g["reason_list"]} == {
        "Odpoveď alebo fakt nesedí",
        "Chyba v jazyku alebo preklade",
        "Problém so zdrojom",
    }
    assert {a["verdict"] for a in g["answers"]} == {"uznaná", "neuznaná"}


def test_ties_are_broken_by_newest_report() -> None:
    rows = [_row("old", "u1", minutes=60), _row("new", "u2", minutes=1)]
    assert [g["question_id"] for g in group_reports(rows, False)] == ["new", "old"]


def test_no_reason_report_is_a_plain_flag_not_a_reason_chip() -> None:
    g = group_reports([_row("a", "u1"), _row("a", "u2", reasons=["language"])], False)[
        0
    ]
    assert g["flags_only"] == 1
    assert dict(g["reason_list"]) == {"Chyba v jazyku alebo preklade": 1}


def test_tester_filter_removes_testflight_reports_from_counts() -> None:
    rows = [
        _row("a", "u1"),
        _row("a", "t1", channel="testflight"),
        _row("a", "t2", channel="testflight"),
        _row("b", "t3", channel="testflight"),
    ]
    shown = group_reports(rows, hide_testers=False)
    assert shown[0]["count"] == 3 and shown[0]["testers"] == 2
    hidden = group_reports(rows, hide_testers=True)
    assert [(g["question_id"], g["count"]) for g in hidden] == [("a", 1)]


@pytest_asyncio.fixture
async def reports_table(test_session: AsyncSession):
    """The table belongs to quiz-agent's migrations; pack-api tests create a
    stand-in (same pattern as test_orders_pack_reuse)."""
    await test_session.execute(
        text(
            "CREATE TABLE IF NOT EXISTS question_reports ("
            " id uuid PRIMARY KEY, subject_id text NOT NULL, question_id text NOT NULL,"
            " session_id text NOT NULL, language text NOT NULL, app_version text,"
            " build_channel text NOT NULL, screen text NOT NULL, game_kind text NOT NULL,"
            " reasons jsonb NOT NULL, text text, player_answer text, verdict text,"
            " late boolean NOT NULL DEFAULT false,"
            " created_at timestamptz NOT NULL, updated_at timestamptz NOT NULL)"
        )
    )
    await test_session.execute(
        text(
            "CREATE TABLE IF NOT EXISTS question_pulls ("
            " id uuid PRIMARY KEY, question_id text NOT NULL,"
            " pulled_at timestamptz NOT NULL, reason_counts jsonb NOT NULL,"
            " reporter_count integer NOT NULL, status text NOT NULL,"
            " decided_at timestamptz)"
        )
    )
    await test_session.execute(
        text(
            "CREATE TABLE IF NOT EXISTS answer_acceptances ("
            " id uuid PRIMARY KEY, account_id text NOT NULL, question_id text NOT NULL,"
            " session_id text NOT NULL, submitted_text text NOT NULL,"
            " created_at timestamptz NOT NULL)"
        )
    )
    await test_session.execute(text("DELETE FROM question_reports"))
    await test_session.execute(text("DELETE FROM question_pulls"))
    await test_session.execute(text("DELETE FROM answer_acceptances"))
    await test_session.commit()
    yield test_session
    await test_session.execute(text("DELETE FROM question_reports"))
    await test_session.execute(text("DELETE FROM question_pulls"))
    await test_session.execute(text("DELETE FROM answer_acceptances"))
    await test_session.commit()


async def _insert(session: AsyncSession, **kw) -> None:
    r = _row(kw.pop("question_id", "q-1"), kw.pop("subject"), **kw)
    await session.execute(
        text(
            "INSERT INTO question_reports (id, subject_id, question_id, session_id,"
            " language, build_channel, screen, game_kind, reasons, text, player_answer,"
            " verdict, created_at, updated_at) VALUES (:id, :s, :q, 'sess', :l, :c,"
            " 'result', 'solo', CAST(:reasons AS jsonb), :t, :a, :v, :ts, :ts)"
        ),
        {
            "id": uuid.uuid4(),
            "s": r["subject_id"],
            "q": r["question_id"],
            "l": r["language"],
            "c": r["build_channel"],
            "reasons": json.dumps(r["reasons"]),
            "t": r["text"],
            "a": r["player_answer"],
            "v": r["verdict"],
            "ts": r["created_at"],
        },
    )
    await session.commit()


async def test_page_lists_most_reported_first_with_details(
    ratings_client: httpx.AsyncClient, reports_table: AsyncSession
) -> None:
    await _insert(reports_table, question_id="few", subject="u1")
    await _insert(
        reports_table,
        question_id="many",
        subject="u2",
        reasons=["wrong_fact"],
        body="Rok je zlý",
        answer="1969",
        verdict="incorrect",
    )
    await _insert(
        reports_table, question_id="many", subject="u3", reasons=["wrong_fact"]
    )
    resp = await ratings_client.get("/web/reports", headers=ADMIN)
    assert resp.status_code == 200, resp.text
    html = resp.text
    assert html.index("ID: many") < html.index("ID: few")
    assert "Odpoveď alebo fakt nesedí × 2" in html
    assert "Rok je zlý" in html and "1969" in html and "neuznaná" in html


async def test_page_tester_toggle(
    ratings_client: httpx.AsyncClient, reports_table: AsyncSession
) -> None:
    await _insert(
        reports_table, question_id="tonly", subject="t1", channel="testflight"
    )
    shown = await ratings_client.get("/web/reports", headers=ADMIN)
    assert "ID: tonly" in shown.text and "tester" in shown.text
    hidden = await ratings_client.get("/web/reports?hide_testers=true", headers=ADMIN)
    assert "ID: tonly" not in hidden.text
    assert "Zatiaľ žiadne hlásenia" in hidden.text


async def test_page_empty_state(
    ratings_client: httpx.AsyncClient, reports_table: AsyncSession
) -> None:
    resp = await ratings_client.get("/web/reports", headers=ADMIN)
    assert resp.status_code == 200
    assert "Zatiaľ žiadne hlásenia" in resp.text


async def test_page_requires_admin_key(ratings_client: httpx.AsyncClient) -> None:
    assert (await ratings_client.get("/web/reports")).status_code == 401


async def _insert_question(session: AsyncSession, answer: str, source_url) -> str:
    qid = uuid.uuid4()
    await session.execute(
        text(
            "INSERT INTO questions (id, question, correct_answer, topic, category,"
            " difficulty, language, source_url) VALUES (:i, 'Otázka?',"
            " CAST(:a AS jsonb), 't255x', 'c255x', 'medium', 'sk', :u)"
        ),
        {"i": qid, "a": json.dumps(answer), "u": source_url},
    )
    await session.commit()
    return str(qid)


async def _drop_questions(session: AsyncSession) -> None:
    await session.execute(text("DELETE FROM questions WHERE topic = 't255x'"))
    await session.commit()


async def test_card_shows_answer_source_link_and_id_but_no_review_button(
    ratings_client: httpx.AsyncClient, reports_table: AsyncSession
) -> None:
    """The review page cannot open live questions, so the card itself must
    carry what the founder needs to judge a report: answer, source, id."""
    qid = await _insert_question(
        reports_table, "Canberra", "https://example.org/a?b=1&c=2"
    )
    await _insert(reports_table, question_id=qid, subject="u1")
    html = (await ratings_client.get("/web/reports", headers=ADMIN)).text
    await _drop_questions(reports_table)
    assert "Správna odpoveď: <strong>Canberra</strong>" in html
    assert 'href="https://example.org/a?b=1&amp;c=2"' in html
    assert 'rel="noopener noreferrer"' in html and 'target="_blank"' in html
    assert f"ID: {qid}" in html
    assert "Otvoriť kontrolu otázky" not in html and "/web/review/" not in html


async def test_non_http_source_is_not_a_link_and_text_is_escaped(
    ratings_client: httpx.AsyncClient, reports_table: AsyncSession
) -> None:
    qid = await _insert_question(
        reports_table, "<script>x</script>", "javascript:alert(1)"
    )
    await _insert(reports_table, question_id=qid, subject="u1", body="<b>hi</b>")
    html = (await ratings_client.get("/web/reports", headers=ADMIN)).text
    await _drop_questions(reports_table)
    assert "javascript:" not in html and ">Zdroj<" not in html
    assert "<script>x</script>" not in html and "&lt;script&gt;" in html
    assert "<b>hi</b>" not in html


async def test_missing_question_row_shows_just_the_id(
    ratings_client: httpx.AsyncClient, reports_table: AsyncSession
) -> None:
    await _insert(reports_table, question_id="gone-1", subject="u1")
    html = (await ratings_client.get("/web/reports", headers=ADMIN)).text
    assert "ID: gone-1" in html
    assert "Správna odpoveď" not in html and ">Zdroj<" not in html
