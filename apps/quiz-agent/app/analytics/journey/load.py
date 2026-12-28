"""Reads the rows behind the player journey report (#268).

Read-only. Every query folds a player's anonymous ids into their account
(``anonymous_identities.upgraded_to_user_id``), otherwise signing in would look
like one player leaving and a new one arriving. Ids stay inside the process:
nothing here is printed or rendered.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.types import Text

# Days and weeks are the founder's: almost all players live in this zone.
ZONE = "Europe/Bratislava"

_EV = """
WITH ev AS (
  SELECT coalesce(a.upgraded_to_user_id, e.subject_id) AS pid,
         e.name, e.occurred_at, e.received_at, e.session_id, e.app_version,
         e.properties AS p
  FROM analytics_events e
  LEFT JOIN anonymous_identities a ON a.anon_id = e.subject_id
  WHERE e.subject_id IS NOT NULL
)
"""

MONEY_EVENTS = (
    "paywall_viewed",
    "paywall_products_missing",
    "purchase_result",
    "quota_hit",
    "voice_quota_hit",
    "voice_limit_notice_shown",
    "store_event",
)


@dataclass(frozen=True)
class Player:
    pid: str
    first_seen: datetime
    first_open: datetime | None
    tester: bool
    store: bool
    language: str | None
    app_version: str | None


@dataclass(frozen=True)
class Play:
    """One player's answers in one round (a guest in a game together too)."""

    pid: str
    session_id: str
    day: date
    first_at: datetime
    answers: int
    correct: int
    skipped: int
    voice_answers: int
    results: tuple[str, ...]  # result of each question, in the order played
    first_difficulty: str | None


@dataclass(frozen=True)
class Round:
    """One started round, under the player who started it."""

    pid: str
    session_id: str
    started_at: datetime
    game_kind: str | None
    language: str | None
    max_questions: int | None
    completed_reason: str | None
    abandon_reason: str | None
    abandoned: bool
    error_shown: bool
    audio_route: str | None
    silent: bool
    timed: bool  # the game against the clock was on
    timeouts: int  # questions whose time ran out; the server calls them skipped
    seconds: float | None  # from the start to the recorded end


@dataclass(frozen=True)
class Voice:
    """Voice capture in one (player, round, question)."""

    pid: str
    session_id: str
    at: datetime
    failed: bool


@dataclass(frozen=True)
class Money:
    pid: str
    name: str
    at: datetime
    source: str | None
    kind: str | None
    outcome: str | None
    type: str | None
    environment: str | None


@dataclass(frozen=True)
class FirstDayEvent:
    pid: str
    name: str


@dataclass(frozen=True)
class QuestionStat:
    text: str | None
    language: str | None
    difficulty: str | None
    qtype: str | None
    players: int
    answers: int
    correct: int
    skipped: int


@dataclass(frozen=True)
class Data:
    players: list[Player]
    plays: list[Play]
    rounds: list[Round]
    voice: list[Voice]
    money: list[Money]
    first_day: list[FirstDayEvent]
    questions: list[QuestionStat]
    # Players whose build never said which channel it is (before 2026-12).
    unknown_channel: int = 0


async def _rows(session: AsyncSession, sql: str, **params):
    stmt = text(sql)
    if "pids" in params:
        stmt = stmt.bindparams(bindparam("pids", type_=ARRAY(Text)))
    return (await session.execute(stmt, params)).all()


async def load_players(session: AsyncSession) -> list[Player]:
    sql = (
        _EV
        + """
SELECT pid, min(occurred_at),
       min(occurred_at) FILTER (WHERE name = 'app_opened'),
       coalesce(bool_or(p->>'build_channel' IN ('testflight', 'debug')), false)
         OR coalesce(bool_or(p->>'environment' = 'SANDBOX'), false),
       coalesce(bool_or(p->>'build_channel' = 'app_store'), false),
       (array_agg(p->>'language' ORDER BY occurred_at DESC)
         FILTER (WHERE name IN ('app_opened', 'quiz_started') AND p ? 'language'))[1],
       (array_agg(app_version ORDER BY occurred_at)
         FILTER (WHERE app_version IS NOT NULL))[1]
FROM ev GROUP BY pid
"""
    )
    return [Player(*r) for r in await _rows(session, sql)]


def pick_audience(players: Iterable[Player], audience: str) -> tuple[list[Player], int]:
    """(players of the audience, players whose channel is unknown).

    One TestFlight or debug event makes a player a tester for good: the founder
    and testers also run the store build, and their habits are not a player's. So
    does one sandbox purchase: that is App Review or a tester, never a sale.
    """
    players = list(players)
    unknown = sum(1 for p in players if not p.tester and not p.store)
    if audience == "all":
        return players, unknown
    if audience == "testers":
        return [p for p in players if p.tester], unknown
    return [p for p in players if p.store and not p.tester], unknown


async def _plays(session, pids) -> list[Play]:
    sql = (
        _EV
        + """
, ans AS (
  SELECT DISTINCT ON (pid, session_id, p->>'question_id')
         pid, session_id, occurred_at, p->>'result' AS result, p->>'route' AS route,
         p->>'difficulty' AS difficulty
  FROM ev
  WHERE name = 'answer_evaluated' AND pid = ANY(:pids) AND session_id IS NOT NULL
  ORDER BY pid, session_id, p->>'question_id', occurred_at DESC, received_at DESC
)
SELECT pid, session_id, (min(occurred_at) AT TIME ZONE :zone)::date,
       min(occurred_at), count(*),
       count(*) FILTER (WHERE result = 'correct'),
       count(*) FILTER (WHERE result = 'skipped'),
       count(*) FILTER (WHERE route = 'voice'),
       array_agg(coalesce(result, '?') ORDER BY occurred_at),
       (array_agg(difficulty ORDER BY occurred_at))[1]
FROM ans GROUP BY pid, session_id
"""
    )
    rows = await _rows(session, sql, pids=pids, zone=ZONE)
    return [Play(*r[:8], tuple(r[8]), r[9]) for r in rows]


async def _rounds(session, pids) -> list[Round]:
    sql = (
        _EV
        + """
, s AS (
  SELECT DISTINCT ON (session_id) pid, session_id, occurred_at, p
  FROM ev WHERE name = 'quiz_started' AND pid = ANY(:pids) AND session_id IS NOT NULL
  ORDER BY session_id, occurred_at
), rest AS (
  SELECT session_id,
         max(p->>'reason') FILTER (WHERE name = 'quiz_completed') AS completed,
         max(p->>'reason') FILTER (WHERE name = 'quiz_abandoned') AS abandon,
         bool_or(name = 'quiz_abandoned') AS abandoned,
         bool_or(name = 'error_shown') AS err,
         max(p->>'audio_route') FILTER (WHERE name = 'quiz_context') AS route,
         coalesce(bool_or((p->>'silent_mode') = 'true')
                  FILTER (WHERE name = 'quiz_context'), false) AS silent,
         coalesce(bool_or((p->>'quick_game') = 'true')
                  FILTER (WHERE name = 'quiz_context'), false) AS timed,
         count(*) FILTER (WHERE name = 'quick_answer_timed_out'
                          AND (p->>'draft_sent') IS DISTINCT FROM 'true') AS timeouts,
         min(occurred_at) FILTER (WHERE name IN ('quiz_completed', 'quiz_abandoned'))
           AS ended_at
  FROM ev
  WHERE name IN ('quiz_completed', 'quiz_abandoned', 'error_shown', 'quiz_context',
                 'quick_answer_timed_out')
    AND session_id IN (SELECT session_id FROM s)
  GROUP BY session_id
)
SELECT s.pid, s.session_id, s.occurred_at, s.p->>'game_kind', s.p->>'language',
       CASE WHEN jsonb_typeof(s.p->'max_questions') = 'number'
            THEN (s.p->>'max_questions')::float::int END,
       rest.completed, rest.abandon, coalesce(rest.abandoned, false),
       coalesce(rest.err, false), rest.route, coalesce(rest.silent, false),
       coalesce(rest.timed, false), coalesce(rest.timeouts, 0),
       extract(epoch FROM rest.ended_at - s.occurred_at)::float
FROM s LEFT JOIN rest USING (session_id)
"""
    )
    return [Round(*r) for r in await _rows(session, sql, pids=pids)]


async def _voice(session, pids) -> list[Voice]:
    # First try captured = no failure for the question and no retry
    # (docs/product/analytics-events.md, "Voice first-try capture").
    sql = (
        _EV
        + """
SELECT pid, session_id, min(occurred_at),
       bool_or(name IN ('voice_capture_failed', 'transcription_failed', 'answer_retry')
               OR (p->>'is_retry') = 'true')
FROM ev
WHERE pid = ANY(:pids) AND session_id IS NOT NULL AND p->>'question_id' IS NOT NULL
  AND (name IN ('voice_capture_failed', 'transcription_failed')
       OR (name = 'answer_submitted' AND p->>'input_mode' = 'voice'))
  AND coalesce(p->>'reason', '') NOT IN ('daily_cap', 'voice_limit')
GROUP BY pid, session_id, p->>'question_id'
"""
    )
    return [Voice(*r) for r in await _rows(session, sql, pids=pids)]


async def _money(session, pids) -> list[Money]:
    sql = (
        _EV
        + """
SELECT pid, name, occurred_at, p->>'source', p->>'kind', p->>'outcome', p->>'type',
       p->>'environment'
FROM ev WHERE pid = ANY(:pids) AND name = ANY(:names) ORDER BY occurred_at
"""
    )
    stmt = text(sql).bindparams(
        bindparam("pids", type_=ARRAY(Text)), bindparam("names", type_=ARRAY(Text))
    )
    rows = await session.execute(stmt, {"pids": pids, "names": list(MONEY_EVENTS)})
    return [Money(*r) for r in rows.all()]


async def _first_day(session, pids) -> list[FirstDayEvent]:
    sql = (
        _EV
        + """
, f AS (SELECT pid, min(occurred_at) AS at FROM ev WHERE pid = ANY(:pids) GROUP BY pid)
SELECT DISTINCT ev.pid, ev.name FROM ev JOIN f USING (pid)
WHERE ev.occurred_at < f.at + interval '24 hours'
"""
    )
    return [FirstDayEvent(*r) for r in await _rows(session, sql, pids=pids)]


async def _questions(session, pids) -> list[QuestionStat]:
    has_table = (
        await session.execute(text("SELECT to_regclass('questions') IS NOT NULL"))
    ).scalar()
    if has_table:
        cols, join = (
            "q.question, coalesce(q.language, 'en')",
            "LEFT JOIN questions q ON q.id::text = g.qid AND q.pack_id IS NULL",
        )
    else:
        cols, join = "NULL, NULL", ""
    # Custom packs are left out: their text is a player's own topic.
    where = "WHERE q.id IS NOT NULL" if has_table else ""
    sql = (
        _EV
        + f"""
, ans AS (
  SELECT DISTINCT ON (pid, session_id, p->>'question_id')
         pid, p->>'question_id' AS qid, p->>'result' AS result,
         p->>'difficulty' AS difficulty, p->>'question_type' AS qtype
  FROM ev
  WHERE name = 'answer_evaluated' AND pid = ANY(:pids) AND session_id IS NOT NULL
  ORDER BY pid, session_id, p->>'question_id', occurred_at DESC, received_at DESC
), g AS (
  SELECT qid, max(difficulty) AS difficulty, max(qtype) AS qtype,
         count(DISTINCT pid) AS players, count(*) AS n,
         count(*) FILTER (WHERE result = 'correct') AS ok,
         count(*) FILTER (WHERE result = 'skipped') AS skipped
  FROM ans GROUP BY qid
)
SELECT {cols}, g.difficulty, g.qtype, g.players, g.n, g.ok, g.skipped
FROM g {join} {where}
"""
    )
    return [QuestionStat(*r) for r in await _rows(session, sql, pids=pids)]


async def load(session: AsyncSession, audience: str = "store") -> Data:
    await session.execute(text("SET TRANSACTION READ ONLY"))
    players, unknown = pick_audience(await load_players(session), audience)
    pids = [p.pid for p in players]
    return Data(
        players=players,
        plays=await _plays(session, pids),
        rounds=await _rounds(session, pids),
        voice=await _voice(session, pids),
        money=await _money(session, pids),
        first_day=await _first_day(session, pids),
        questions=await _questions(session, pids),
        unknown_channel=unknown,
    )
