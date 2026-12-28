"""#268: the player journey report.

Why: the founder decides what to work on from these numbers. A tester counted
as a player, a sign-in counted as a lost player, or players who have had no
chance to return counted as gone would each send the work the wrong way.
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, date, datetime, timedelta

import pytest
from app.analytics.journey import metrics as m
from app.analytics.journey.load import load
from app.analytics.journey.render import page
from app.db.models import AnonymousIdentity
from sqlalchemy import text

from tests._stats_helpers import event, store

NOW = datetime(2026, 12, 28, 12, tzinfo=UTC)


def ago(days: int, minutes: int = 0) -> datetime:
    return NOW - timedelta(days=days) + timedelta(minutes=minutes)


def visit(pid, sid, when, *, answers=5, done=True, channel="app_store", **started):
    rows = [
        event("app_opened", pid, None, when, "ios", build_channel=channel, language="sk"),
        event(
            "quiz_started", pid, sid, when + timedelta(seconds=30),
            game_kind="solo", max_questions=5, build_channel=channel, **started,
        ),
    ]  # fmt: skip
    rows += [
        event(
            "answer_evaluated", pid, sid, when + timedelta(seconds=60 + i),
            question_id=f"q{i}", result="correct", difficulty="easy", route="voice",
        )
        for i in range(answers)
    ]  # fmt: skip
    if done:
        rows.append(
            event(
                "quiz_completed",
                pid,
                sid,
                when + timedelta(minutes=5),
                reason="max_questions",
            )
        )
    return rows


async def _report(db, rows, audience="store", custom_pack=()):
    """The question bank belongs to quiz-pack-api, so its table is there or not
    depending on the test database. A temporary one hides either case."""
    await store(db, rows)
    async with db.kw["bind"].connect() as conn:
        await conn.execute(
            text(
                "CREATE TEMP TABLE questions "
                "(id text, question text, language text, pack_id text)"
            )
        )
        await conn.execute(
            text("INSERT INTO questions VALUES (:id, 'Text ' || :id, 'sk', :pack)"),
            [
                {"id": q, "pack": "own" if q in custom_pack else None}
                for q in (f"q{i}" for i in range(5))
            ],
        )
        await conn.commit()
        async with db(bind=conn) as s:
            return m.build(await load(s, audience), NOW)


def steps(r):
    return {s.key: s.n for s in r.funnel}


# ── growth accounting ───────────────────────────────────────────────────────
def test_every_day_has_one_state_and_the_borders_are_a_week_and_a_month():
    """The borders decide who counts as a regular; off by one moves people
    between "we kept them" and "we won them back"."""
    states = m.player_states({0, 7, 15, 46}, 80, m.DAILY)
    assert [states[u] for u in (0, 7, 15, 46)] == [
        m.NEW,
        m.CURRENT,  # exactly 7 days later still a regular
        m.REACTIVATED,  # 8 days
        m.RESURRECTED,  # 31 days
    ]
    assert (states[6], states[14], states[44], states[45]) == (
        m.COOLING,
        m.FADING,
        m.FADING,
        m.DORMANT,
    )
    assert sorted(states) == list(range(81))


def test_weekly_retention_counts_only_weeks_that_are_over():
    g = m.growth(
        {"a": {10, 11}, "b": {10}, "c": {12}}, end=12, cadence=m.WEEKLY, window=3
    )
    assert g.retention[m.NEW] == m.Share(1, 2)  # c has no next week yet
    assert g.retention[m.CURRENT] == m.Share(0, 1)
    assert g.counts[12] == Counter({m.NEW: 1, m.FADING: 2})


def test_lever_ranks_the_rate_that_really_moves_active_players():
    """All players are loyal regulars, few are new: keeping regulars must beat
    getting more installs, which is the question the table answers."""
    active = {f"r{i}": set(range(12)) - {i % 12} for i in range(40)}
    active |= {f"n{i}": {i} for i in range(1, 12)}
    ranked = m.levers(m.growth(active, end=11, cadence=m.WEEKLY, window=12))
    order = [x.key for x in ranked]
    assert order.index(m.CURRENT) < order.index("installs")
    assert all(x.change >= 0 for x in ranked)


def test_small_samples_are_marked_and_their_interval_is_wide():
    s = m.Share(1, 1)
    low, high = s.interval
    assert not s.enough and low < 0.25 and high == 1.0


def test_calendar_weeks_start_on_monday():
    monday = date(2026, 12, 28)
    assert m.week_start(m.week_index(monday)) == monday
    assert m.week_index(date(2026, 12, 27)) == m.week_index(monday) - 1


# ── from the database ───────────────────────────────────────────────────────
@pytest.mark.asyncio
async def test_testers_reviewers_and_unknown_builds_are_not_players(db_sessionmaker):
    """The founder plays the store build too; one TestFlight launch gives him away.
    App Review buys in the sandbox: that must never read as a sale."""
    rows = visit("player", "s1", ago(20))
    rows += visit("tester", "s2", ago(20))
    rows += visit("tester", "s3", ago(19), channel="testflight")
    rows += visit("reviewer", "s4", ago(20))
    rows.append(
        event("purchase_result", "reviewer", None, ago(20), "ios", outcome="success")
    )
    rows.append(
        event("store_event", "reviewer", None, ago(20), type="INITIAL_PURCHASE",
              environment="SANDBOX")
    )  # fmt: skip
    rows.append(event("app_opened", "old", None, ago(60), "ios", launch="cold"))
    r = await _report(db_sessionmaker, rows)
    assert (r.players, r.unknown_channel) == (1, 1)
    assert dict(r.money)["bought"] == 0


@pytest.mark.asyncio
async def test_signing_in_continues_the_same_player(db_sessionmaker):
    """After Sign in with Apple the id changes. Read naively that is one player
    lost and one gained; it is a player who came back."""
    await store(
        db_sessionmaker,
        [AnonymousIdentity(anon_id="anon", upgraded_to_user_id="account")],
    )
    r = await _report(
        db_sessionmaker, visit("anon", "s1", ago(20)) + visit("account", "s2", ago(18))
    )
    assert r.players == 1
    assert steps(r)["came_back"] == 1


@pytest.mark.asyncio
async def test_funnel_waits_a_week_and_each_step_needs_the_previous_one(
    db_sessionmaker,
):
    """Yesterday's player has had no time to return; counting them makes the
    app look worse every time marketing works."""
    rows = visit("back", "s1", ago(20)) + visit("back", "s2", ago(17))
    rows += visit("quit", "s3", ago(20), answers=2, done=False)
    rows += visit("fresh", "s4", ago(1))
    rows.append(
        event("app_opened", "looker", None, ago(20), "ios", build_channel="app_store")
    )
    r = await _report(db_sessionmaker, rows)
    assert steps(r) == {
        "opened": 3, "started": 2, "answered": 2, "finished": 1,
        "second_round": 1, "came_back": 1,
    }  # fmt: skip
    assert dict(r.survival)[3] == m.Share(3, 4)
    assert r.ends == Counter(finished=3, vanished=1)
    # Newest first, each player's rounds in the order they were played.
    told = [[(x.day_after, x.answers, x.end) for x in s.rounds] for s in r.stories]
    assert told[0] == [(0, 5, "finished")]
    assert [(0, 5, "finished"), (3, 5, "finished")] in told
    assert [(0, 2, "vanished")] in told and [] in told


@pytest.mark.asyncio
async def test_time_that_ran_out_is_not_read_as_a_skip(db_sessionmaker):
    """The server records both as "skipped". One says the question was dull,
    the other that the clock is too fast: opposite fixes."""
    rows = visit("p", "s1", ago(20), answers=4, done=False)
    results = {"q0": "skipped", "q1": "skipped", "q3": "partially_correct"}
    for row in rows:
        if row.properties.get("question_id") in results:
            result = results[row.properties["question_id"]]
            row.properties = {**row.properties, "result": result}
    rows.append(
        event(
            "quick_answer_timed_out",
            "p",
            "s1",
            ago(20, 1),
            "ios",
            mode="voice",
            draft_sent=False,
        )
    )
    rows.append(event("quiz_context", "p", "s1", ago(20), "ios", quick_game=True))
    rows.append(
        event("quiz_abandoned", "p", "s1", ago(20, 2), "ios", reason="end_quiz")
    )
    r = await _report(db_sessionmaker, rows)
    assert r.answer_kinds == Counter(correct=1, partly=1, late=1, skipped=1)
    assert r.first_question.stayed == {"skipped": m.Share(1, 1)}
    assert r.difficulty["easy"] == m.Share(1, 2)
    played = r.stories[0].rounds[0]
    assert (played.results, played.timed, played.timeouts, played.seconds) == (
        ("skipped", "skipped", "correct", "partially_correct"), True, 1, 90.0,
    )  # fmt: skip


@pytest.mark.asyncio
async def test_a_players_own_pack_never_reaches_the_question_lists(db_sessionmaker):
    """The text of a custom pack is the player's own topic: it is private, and
    it says nothing about how hard our questions are."""
    r = await _report(
        db_sessionmaker, visit("p", "s1", ago(20), answers=3), custom_pack={"q1"}
    )
    assert r.difficulty["easy"] == m.Share(2, 2)


@pytest.mark.asyncio
async def test_page_shows_shares_but_never_who_played(db_sessionmaker):
    """The page leaves the server; an id on it would tie a person to habits."""
    rows = visit("secret-player-id", "secret-session", ago(20))
    offer = event("paywall_viewed", "secret-player-id", None, ago(20), "ios")
    offer.properties = {"source": "<b>x"}
    rows.append(offer)
    html = page(await _report(db_sessionmaker, rows))
    assert "secret" not in html
    assert "<b>x" not in html and "&lt;b&gt;x" in html
    assert "Dohrali kvíz do konca" in html


@pytest.mark.asyncio
async def test_nobody_played_yet_still_gives_a_page(db_sessionmaker):
    assert "Zatiaľ nikto nehral" in page(await _report(db_sessionmaker, []))
