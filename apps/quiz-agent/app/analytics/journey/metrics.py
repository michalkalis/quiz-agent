"""Numbers of the player journey report (#268). Pure functions, no database.

The model is Duolingo's growth accounting
(https://blog.duolingo.com/growth-model-duolingo/): every player is in exactly
one state per day, and the daily chance of playing again from each state tells
which habit is worth working on. Trubbo is not a daily chore, so the same model
also runs on calendar weeks, and that is the one the page leads with.

"Active" always means answered at least one question. Opening the app is not
playing.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from statistics import median
from zoneinfo import ZoneInfo

from .load import ZONE, Data, Play

_TZ = ZoneInfo(ZONE)

# Under this many cases a share says more about luck than about players.
MIN_CASES = 20

NEW, CURRENT, REACTIVATED, RESURRECTED = "new", "current", "reactivated", "resurrected"
COOLING, FADING, DORMANT = "cooling", "fading", "dormant"
ACTIVE_STATES = (NEW, CURRENT, REACTIVATED, RESURRECTED)
STATES = (*ACTIVE_STATES, COOLING, FADING, DORMANT)


@dataclass(frozen=True)
class Share:
    hits: int
    n: int

    @property
    def value(self) -> float | None:
        return self.hits / self.n if self.n else None

    @property
    def enough(self) -> bool:
        return self.n >= MIN_CASES

    @property
    def interval(self) -> tuple[float, float] | None:
        """95 % Wilson interval: honest also for a handful of players."""
        if not self.n:
            return None
        z, n, p = 1.96, self.n, self.hits / self.n
        mid = (p + z * z / (2 * n)) / (1 + z * z / n)
        half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
        return max(0.0, mid - half), min(1.0, mid + half)


def share(items: Iterable, hit: Callable) -> Share:
    items = list(items)
    return Share(sum(1 for i in items if hit(i)), len(items))


def local_day(at: datetime) -> date:
    return at.astimezone(_TZ).date()


def week_index(day: date) -> int:
    """Calendar weeks (Monday first) as consecutive integers."""
    return (day.toordinal() - 1) // 7


def week_start(index: int) -> date:
    return date.fromordinal(index * 7 + 1)


# ── growth accounting ───────────────────────────────────────────────────────
@dataclass(frozen=True)
class Cadence:
    """How long a player stays warm. Days: a week and a month. Weeks: the week
    before and four weeks."""

    short: int
    long: int


DAILY, WEEKLY = Cadence(7, 30), Cadence(1, 4)


def resting_state(gap: int, cadence: Cadence) -> str:
    """State of a player who has not played for ``gap`` units."""
    if gap < cadence.short:
        return COOLING
    return FADING if gap < cadence.long else DORMANT


def player_states(units: set[int], end: int, cadence: Cadence) -> dict[int, str]:
    """State of one player for every unit from the first activity to ``end``."""
    out: dict[int, str] = {}
    first = min(units)
    last = first
    for u in range(first, end + 1):
        if u in units:
            gap = u - last
            if u == first:
                out[u] = NEW
            elif gap <= cadence.short:
                out[u] = CURRENT
            elif gap <= cadence.long:
                out[u] = REACTIVATED
            else:
                out[u] = RESURRECTED
            last = u
        else:
            out[u] = resting_state(u - last, cadence)
    return out


@dataclass(frozen=True)
class Growth:
    units: list[int]
    counts: dict[int, Counter]  # unit -> state -> players
    transitions: dict[str, Counter]  # state -> next state -> cases
    retention: dict[str, Share]  # state -> active in the next unit


def growth(
    active: dict[str, set[int]], end: int, cadence: Cadence, window: int
) -> Growth:
    """``end`` is the last complete unit; rates pool the last ``window`` units."""
    counts: dict[int, Counter] = defaultdict(Counter)
    transitions: dict[str, Counter] = defaultdict(Counter)
    start = end - window + 1
    for units in active.values():
        known = {u for u in units if u <= end}
        if not known:
            continue
        states = player_states(known, end, cadence)
        for u, s in states.items():
            if u < start:
                continue
            counts[u][s] += 1
            if u + 1 <= end:
                transitions[s][states[u + 1]] += 1
    retention = {
        s: Share(sum(transitions[s][a] for a in ACTIVE_STATES), transitions[s].total())
        for s in STATES
    }
    return Growth(
        list(range(start, end + 1)), dict(counts), dict(transitions), retention
    )


@dataclass(frozen=True)
class Lever:
    key: str  # a state, or "installs"
    active_after: float
    change: float  # against doing nothing, e.g. 0.12
    cases: int


def _run(now: Counter, new_per_unit: float, matrix, horizon: int) -> float:
    stock = {s: float(now[s]) for s in STATES}
    for _ in range(horizon):
        nxt = dict.fromkeys(STATES, 0.0)
        for s, amount in stock.items():
            row = matrix.get(s)
            if not row:  # a state never seen leaving: nobody comes back from it
                nxt[DORMANT] += amount
                continue
            for to, p in row.items():
                nxt[to] += amount * p
        nxt[NEW] = new_per_unit
        stock = nxt
    return sum(stock[s] for s in ACTIVE_STATES)


def levers(g: Growth, horizon: int = 12, lift: float = 0.10) -> list[Lever]:
    """What a 10 % better rate would do to active players after ``horizon``
    units, one rate at a time, everything else unchanged. Duolingo picked its
    main metric this way."""
    if len(g.units) < 2:
        return []
    matrix = {
        s: {to: c / row.total() for to, c in row.items()}
        for s, row in g.transitions.items()
        if row.total()
    }
    now = g.counts.get(g.units[-1], Counter())
    new = sum(g.counts.get(u, Counter())[NEW] for u in g.units) / len(g.units)
    base = _run(now, new, matrix, horizon)
    if base <= 0:
        return []

    def lifted(state: str) -> dict:
        row = matrix[state]
        back = sum(row.get(a, 0.0) for a in ACTIVE_STATES)
        if back <= 0 or back >= 1:
            return matrix
        up = min(1.0, back * (1 + lift))
        return {
            **matrix,
            state: {
                to: p * (up / back if to in ACTIVE_STATES else (1 - up) / (1 - back))
                for to, p in row.items()
            },
        }

    out = [
        Lever(
            "installs",
            after := _run(now, new * (1 + lift), matrix, horizon),
            after / base - 1,
            round(new * len(g.units)),
        )
    ]
    for s in STATES:
        if s in matrix:
            after = _run(now, new, lifted(s), horizon)
            out.append(Lever(s, after, after / base - 1, g.retention[s].n))
    return sorted(out, key=lambda x: -x.change)


# ── the first steps ─────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Step:
    key: str
    n: int
    of_start: Share
    of_previous: Share


@dataclass(frozen=True)
class Journey:
    """Facts about one player that every section is cut from."""

    pid: str
    language: str
    app_version: str
    opened: datetime
    started: bool
    answered: bool
    finished: bool
    second_round: bool
    came_back: bool  # played on a later day within 7 days of the first open
    paywall: bool
    bought: bool
    first_answer_after_s: float | None


FINISHED = ("max_questions", "no_more_questions")


def _bought(m) -> bool:
    """A real sale: the store said so, or the app saw the purchase succeed."""
    if m.name == "store_event":
        return m.environment == "PRODUCTION" and m.type in (
            "INITIAL_PURCHASE",
            "NON_RENEWING_PURCHASE",
        )
    return m.name == "purchase_result" and m.outcome == "success"


def journeys(data: Data) -> list[Journey]:
    plays, rounds, money = defaultdict(list), defaultdict(list), defaultdict(list)
    for x in data.plays:
        plays[x.pid].append(x)
    for r in data.rounds:
        rounds[r.pid].append(r)
    for m in data.money:
        money[m.pid].append(m)
    # By session, so a guest of a game together finished it as much as the host.
    finished = {r.session_id for r in data.rounds if r.completed_reason in FINISHED}
    out = []
    for p in data.players:
        if p.first_open is None:
            continue
        mine = plays[p.pid]
        opened_day = local_day(p.first_open)
        first_answer = min((x.first_at for x in mine), default=None)
        out.append(
            Journey(
                pid=p.pid,
                language=p.language or "?",
                app_version=p.app_version or "?",
                opened=p.first_open,
                started=bool(rounds[p.pid] or mine),
                answered=bool(mine),
                finished=any(x.session_id in finished for x in mine),
                second_round=len({x.session_id for x in mine}) >= 2,
                came_back=any(0 < (x.day - opened_day).days <= 7 for x in mine),
                paywall=any(m.name == "paywall_viewed" for m in money[p.pid]),
                bought=any(_bought(m) for m in money[p.pid]),
                first_answer_after_s=(
                    max(0.0, (first_answer - p.first_open).total_seconds())
                    if first_answer
                    else None
                ),
            )
        )
    return out


STEPS: tuple[tuple[str, Callable[[Journey], bool]], ...] = (
    ("opened", lambda j: True),
    ("started", lambda j: j.started),
    ("answered", lambda j: j.answered),
    ("finished", lambda j: j.finished),
    ("second_round", lambda j: j.second_round),
    ("came_back", lambda j: j.came_back),
)


def funnel(js: list[Journey]) -> list[Step]:
    """Every step counts only players who made all the steps before it."""
    left, out, start = js, [], len(js)
    for key, passed in STEPS:
        before = len(left)
        left = [j for j in left if passed(j)]
        out.append(
            Step(key, len(left), Share(len(left), start), Share(len(left), before))
        )
    return out


def mature(js: list[Journey], today: date, days: int = 7) -> list[Journey]:
    """Players who have had the full ``days`` to come back."""
    return [j for j in js if (today - local_day(j.opened)).days > days]


# ── coming back ─────────────────────────────────────────────────────────────
def play_days(plays: list[Play]) -> dict[str, set[int]]:
    out: dict[str, set[int]] = defaultdict(set)
    for x in plays:
        out[x.pid].add(x.day.toordinal())
    return dict(out)


def return_on_day(days: dict[str, set[int]], n: int, last: int) -> Share:
    """Played exactly ``n`` days after the first play; only players for whom
    that day is over."""
    old = [d for d in days.values() if min(d) + n <= last]
    return share(old, lambda d: min(d) + n in d)


def return_between(days: dict[str, set[int]], a: int, b: int, last: int) -> Share:
    old = [d for d in days.values() if min(d) + b <= last]
    return share(old, lambda d: any(min(d) + a <= x <= min(d) + b for x in d))


def weekly_cohorts(
    days: dict[str, set[int]], last_week: int, max_weeks: int = 12
) -> list[tuple[int, int, list[Share]]]:
    """(first week, players, share active in week 1, 2, …) newest last."""
    cohorts: dict[int, list[set[int]]] = defaultdict(list)
    for d in days.values():
        weeks = {week_index(date.fromordinal(x)) for x in d}
        cohorts[min(weeks)].append(weeks)
    return [
        (
            w,
            len(ps),
            [
                share(ps, lambda weeks, wk=w + k: wk in weeks)
                for k in range(1, last_week - w + 1)
            ],
        )
        for w, ps in sorted(cohorts.items())
        if last_week - max_weeks < w <= last_week
    ]


@dataclass(frozen=True)
class Habit:
    key: str
    with_it: Share
    without: Share

    @property
    def difference(self) -> float:
        return (self.with_it.value or 0) - (self.without.value or 0)

    @property
    def interval(self) -> tuple[float, float]:
        """95 % interval of the difference (Newcombe, from two Wilson ones)."""
        a, b = self.with_it.value or 0, self.without.value or 0
        (al, au), (bl, bu) = self.with_it.interval, self.without.interval
        d = a - b
        return (
            d - math.sqrt((a - al) ** 2 + (bu - b) ** 2),
            d + math.sqrt((au - a) ** 2 + (b - bl) ** 2),
        )

    @property
    def clear(self) -> bool:
        low, high = self.interval
        enough = min(self.with_it.n, self.without.n) >= 10
        return enough and (low > 0 or high < 0)


# First-day events worth comparing: something a player does or runs into.
FIRST_DAY_EVENTS = (
    "voice_command",
    "voice_capture_failed",
    "transcription_failed",
    "read_aloud_failed",
    "error_shown",
    "quiz_abandoned",
    "question_skipped",
    "home_category_picker_opened",
    "home_settings_opened",
    "family_mode_changed",
    "together_opened",
    "room_joined",
    "room_created",
    "profile_opened",
    "paywall_viewed",
    "quota_hit",
    "voice_quota_hit",
    "quiz_shared",
    "question_reported",
)


def first_day_habits(data: Data, last: int) -> list[Habit]:
    """Which first-day experiences go with playing again in the next 7 days.
    A link, not a cause: keen players do more of everything."""
    days = play_days(data.plays)
    old = {pid: d for pid, d in days.items() if min(d) + 7 <= last}
    back = {pid: any(min(d) < x <= min(d) + 7 for x in d) for pid, d in old.items()}
    had: dict[str, set[str]] = defaultdict(set)
    for e in data.first_day:
        if e.name in FIRST_DAY_EVENTS:
            had[e.name].add(e.pid)
    first: dict[str, list[Play]] = defaultdict(list)
    for x in data.plays:
        if x.pid in old and x.day.toordinal() == min(old[x.pid]):
            first[x.pid].append(x)
    finished = {r.session_id for r in data.rounds if r.completed_reason in FINISHED}
    kinds = {r.session_id: r.game_kind for r in data.rounds}
    for pid, xs in first.items():
        answers = sum(x.answers for x in xs)
        correct = sum(x.correct for x in xs)
        if any(x.session_id in finished for x in xs):
            had["*finished"].add(pid)
        if len(xs) >= 2:
            had["*two_rounds"].add(pid)
        if any(x.voice_answers for x in xs):
            had["*voice_answer"].add(pid)
        if answers >= 5 and correct / answers >= 0.6:
            had["*mostly_right"].add(pid)
        if any(kinds.get(x.session_id) == "daily" for x in xs):
            had["*daily"].add(pid)
    out = []
    for key, pids in had.items():
        inside = [back[p] for p in old if p in pids]
        outside = [back[p] for p in old if p not in pids]
        if inside and outside:
            out.append(Habit(key, share(inside, bool), share(outside, bool)))
    return sorted(out, key=lambda h: (-h.clear, -abs(h.difference)))


# ── rounds, voice, money, questions ─────────────────────────────────────────
def round_survival(data: Data, up_to: int = 10) -> list[tuple[int, Share]]:
    """Share of started solo-length rounds that got at least k answers. Rounds
    shorter than ``k`` leave the count, they could not get there."""
    answers = {(x.pid, x.session_id): x.answers for x in data.plays}
    out = []
    for k in range(1, up_to + 1):
        able = [r for r in data.rounds if (r.max_questions or up_to) >= k]
        out.append(
            (k, share(able, lambda r, k=k: answers.get((r.pid, r.session_id), 0) >= k))
        )
    return out


def round_ends(data: Data) -> Counter:
    return Counter(round_end(r) for r in data.rounds)


@dataclass(frozen=True)
class KindRow:
    kind: str
    rounds: int
    players: int
    finished: Share
    again: Share  # players who started this kind more than once


def round_kinds(data: Data) -> list[KindRow]:
    by: dict[str, list] = defaultdict(list)
    for r in data.rounds:
        by[r.game_kind or "?"].append(r)
    out = []
    for kind, rs in by.items():
        per_player = Counter(r.pid for r in rs)
        out.append(
            KindRow(
                kind,
                len(rs),
                len(per_player),
                share(rs, lambda r: r.completed_reason in FINISHED),
                share(per_player.values(), lambda n: n > 1),
            )
        )
    return sorted(out, key=lambda k: -k.rounds)


def voice_first_try(data: Data) -> dict[str, Share]:
    """First try captured, overall and per language."""
    lang = {p.pid: p.language or "?" for p in data.players}
    by: dict[str, list] = defaultdict(list)
    for v in data.voice:
        by["all"].append(v)
        by[lang[v.pid]].append(v)
    return {k: share(vs, lambda v: not v.failed) for k, vs in by.items()}


@dataclass(frozen=True)
class OfferRow:
    source: str
    players: int
    bought: Share


def offers(data: Data) -> list[OfferRow]:
    """Per place the offer opened from: who bought within a day of seeing it."""
    seen: dict[str, dict[str, list[datetime]]] = defaultdict(lambda: defaultdict(list))
    sales: dict[str, list[datetime]] = defaultdict(list)
    for m in data.money:
        if m.name == "paywall_viewed":
            seen[m.source or "?"][m.pid].append(m.at)
        elif _bought(m):
            sales[m.pid].append(m.at)

    def bought(item) -> bool:
        pid, views = item
        return any(
            timedelta(0) <= s - v <= timedelta(days=1)
            for v in views
            for s in sales[pid]
        )

    rows = [OfferRow(s, len(ps), share(ps.items(), bought)) for s, ps in seen.items()]
    return sorted(rows, key=lambda r: -r.players)


LIMIT_EVENTS = ("quota_hit", "voice_quota_hit", "voice_limit_notice_shown")
MONEY_STEPS = ("active", "limit", "paywall", "tried", "bought")


def money_steps(data: Data) -> list[tuple[str, int]]:
    """Players who ever got to each point. Not a chain: an offer can be opened
    without meeting a limit."""
    who: dict[str, set[str]] = defaultdict(set)
    who["active"] = {x.pid for x in data.plays}
    for m in data.money:
        if m.name in LIMIT_EVENTS:
            who["limit"].add(m.pid)
        elif m.name == "paywall_viewed":
            who["paywall"].add(m.pid)
        elif m.name == "purchase_result":
            who["tried"].add(m.pid)
        if _bought(m):
            who["tried"].add(m.pid)
            who["bought"].add(m.pid)
    return [(k, len(who[k])) for k in MONEY_STEPS]


def odd_questions(data: Data, min_answers: int = 8, limit: int = 12):
    """Questions whose label players disagree with: "easy" that few get right,
    "hard" that nearly everyone does. And the ones people skip."""
    good = [q for q in data.questions if q.answers >= min_answers and q.text]
    right = {id(q): q.correct / q.answers for q in good}
    hard = [q for q in good if q.difficulty == "easy" and right[id(q)] < 0.45]
    easy = [q for q in good if q.difficulty == "hard" and right[id(q)] > 0.75]
    skipped = [q for q in good if q.skipped / q.answers >= 0.3]
    return (
        sorted(hard, key=lambda q: right[id(q)])[:limit],
        sorted(easy, key=lambda q: -right[id(q)])[:limit],
        sorted(skipped, key=lambda q: -q.skipped / q.answers)[:limit],
    )


def answer_kinds(data: Data) -> Counter:
    """What becomes of the questions people see. The server cannot tell a tap on
    "skip" from time that ran out, only the app can."""
    out: Counter = Counter()
    timeouts = {r.session_id: r.timeouts for r in data.rounds}
    for x in data.plays:
        late = min(x.skipped, timeouts.get(x.session_id, 0))
        out["correct"] += x.correct
        out["late"] += late
        out["skipped"] += x.skipped - late
        partly = x.results.count("partially_correct")
        out["partly"] += partly
        out["wrong"] += x.answers - x.correct - x.skipped - partly
    return +out


@dataclass(frozen=True)
class FirstQuestion:
    """The very first question of a player's life in the app."""

    results: Counter
    stayed: dict[str, Share]  # result -> went on to a second question


def first_question(data: Data) -> FirstQuestion:
    first: dict[str, Play] = {}
    for x in sorted(data.plays, key=lambda x: x.first_at):
        first.setdefault(x.pid, x)
    by: dict[str, list[Play]] = defaultdict(list)
    for x in first.values():
        by[x.results[0]].append(x)
    return FirstQuestion(
        Counter({k: len(v) for k, v in by.items()}),
        {k: share(v, lambda x: x.answers > 1) for k, v in by.items()},
    )


def difficulty_truth(data: Data) -> dict[str, Share]:
    """Right answers among the questions somebody tried to answer."""
    out: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for q in data.questions:
        if q.difficulty:
            out[q.difficulty][0] += q.correct
            out[q.difficulty][1] += q.answers - q.skipped
    return {k: Share(*v) for k, v in out.items()}


# ── one player at a time ────────────────────────────────────────────────────
@dataclass(frozen=True)
class StoryRound:
    day_after: int  # days since the first open
    kind: str | None
    answers: int
    correct: int
    planned: int | None
    voice_answers: int
    voice_failed: int
    results: tuple[str, ...]
    timed: bool
    timeouts: int
    seconds: float | None
    end: str  # as in round_ends, or "guest" for somebody else's game


@dataclass(frozen=True)
class Story:
    """What one player went through, without anything that says who it was."""

    first_day: date
    language: str
    app_version: str
    rounds: list[StoryRound]
    first_day_events: list[str]
    limit: bool
    paywall: bool
    bought: bool


def round_end(r) -> str:
    """ "vanished" = no end was ever recorded: the app was closed or the phone
    put away."""
    if r.completed_reason == "usage_limit":
        return "limit"
    if r.completed_reason in FINISHED:
        return "finished"
    if r.abandoned:
        return "error" if r.abandon_reason == "error_screen" else "quit"
    return "vanished"


def stories(data: Data, newest: int = 40) -> list[Story]:
    """The newest players one by one. While a handful of people install the app
    each week, reading ten journeys says more than any percentage of them."""
    plays: dict[str, dict[str, Play]] = defaultdict(dict)
    for x in data.plays:
        plays[x.pid][x.session_id] = x
    own = defaultdict(dict)
    for r in data.rounds:
        own[r.pid][r.session_id] = r
    failed = Counter((v.pid, v.session_id) for v in data.voice if v.failed)
    events = defaultdict(set)
    for e in data.first_day:
        events[e.pid].add(e.name)
    money = defaultdict(list)
    for x in data.money:
        money[x.pid].append(x)
    out = []
    for p in sorted(data.players, key=lambda p: p.first_seen, reverse=True)[:newest]:
        first = local_day(p.first_seen)
        rows = []
        for sid in own[p.pid].keys() | plays[p.pid].keys():
            r, x = own[p.pid].get(sid), plays[p.pid].get(sid)
            at = r.started_at if r else x.first_at
            rows.append(
                (
                    at,
                    StoryRound(
                        day_after=(local_day(at) - first).days,
                        kind=r.game_kind if r else "together",
                        answers=x.answers if x else 0,
                        correct=x.correct if x else 0,
                        planned=r.max_questions if r else None,
                        voice_answers=x.voice_answers if x else 0,
                        voice_failed=failed[p.pid, sid],
                        results=x.results if x else (),
                        timed=r.timed if r else False,
                        timeouts=r.timeouts if r else 0,
                        seconds=r.seconds if r else None,
                        end=round_end(r) if r else "guest",
                    ),
                )
            )
        mine = money[p.pid]
        out.append(
            Story(
                first_day=first,
                language=p.language or "?",
                app_version=p.app_version or "?",
                rounds=[r for _, r in sorted(rows, key=lambda i: i[0])],
                first_day_events=sorted(events[p.pid]),
                limit=any(m.name in LIMIT_EVENTS for m in mine),
                paywall=any(m.name == "paywall_viewed" for m in mine),
                bought=any(_bought(m) for m in mine),
            )
        )
    return out


# ── all of it ───────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Report:
    today: date
    players: int
    unknown_channel: int
    answers: int
    top_player_share: float | None
    active_7: int
    active_7_before: int
    active_28: int
    new_7: int
    new_7_before: int
    funnel: list[Step]
    funnel_by_language: dict[str, list[Step]]
    funnel_by_version: dict[str, list[Step]]
    first_answer_median_s: float | None
    weekly: Growth
    daily: Growth
    weekly_levers: list[Lever]
    returns: list[tuple[str, Share]]
    cohorts: list[tuple[int, int, list[Share]]]
    habits: list[Habit]
    survival: list[tuple[int, Share]]
    ends: Counter
    kinds: list[KindRow]
    voice: dict[str, Share]
    money: list[tuple[str, int]]
    offers: list[OfferRow]
    odd: tuple[list, list, list]
    difficulty: dict[str, Share]
    stories: list[Story]
    played: int
    answer_kinds: Counter
    first_question: FirstQuestion


def build(data: Data, now: datetime) -> Report:
    today = local_day(now)
    last = today.toordinal() - 1  # today is not over yet
    days = play_days(data.plays)
    weeks = {p: {week_index(date.fromordinal(x)) for x in d} for p, d in days.items()}
    last_week = week_index(today) - 1
    ready = mature(journeys(data), today)

    def split(key: Callable[[Journey], str]) -> dict[str, list[Step]]:
        groups: dict[str, list[Journey]] = defaultdict(list)
        for j in ready:
            groups[key(j)].append(j)
        return {
            k: funnel(v) for k, v in sorted(groups.items(), key=lambda i: -len(i[1]))
        }

    def active(a: int, b: int) -> int:
        return sum(1 for d in days.values() if any(last - a >= x > last - b for x in d))

    def new(a: int, b: int) -> int:
        return sum(1 for d in days.values() if last - a >= min(d) > last - b)

    per_player = Counter()
    for x in data.plays:
        per_player[x.pid] += x.answers
    answers = per_player.total()
    waits = [
        j.first_answer_after_s for j in ready if j.first_answer_after_s is not None
    ]
    weekly = growth(weeks, last_week, WEEKLY, 12)
    return Report(
        today=today,
        players=len(data.players),
        unknown_channel=data.unknown_channel,
        answers=answers,
        top_player_share=max(per_player.values()) / answers if answers else None,
        active_7=active(0, 7),
        active_7_before=active(7, 14),
        active_28=active(0, 28),
        new_7=new(0, 7),
        new_7_before=new(7, 14),
        funnel=funnel(ready),
        funnel_by_language=split(lambda j: j.language),
        funnel_by_version=split(lambda j: j.app_version),
        first_answer_median_s=median(waits) if waits else None,
        weekly=weekly,
        daily=growth(days, last, DAILY, 60),
        weekly_levers=levers(weekly),
        returns=[
            ("1", return_on_day(days, 1, last)),
            ("7", return_on_day(days, 7, last)),
            ("30", return_on_day(days, 30, last)),
            ("1-7", return_between(days, 1, 7, last)),
            ("8-30", return_between(days, 8, 30, last)),
        ],
        cohorts=weekly_cohorts(days, last_week),
        habits=first_day_habits(data, last),
        survival=round_survival(data),
        ends=round_ends(data),
        kinds=round_kinds(data),
        voice=voice_first_try(data),
        money=money_steps(data),
        offers=offers(data),
        odd=odd_questions(data),
        difficulty=difficulty_truth(data),
        stories=stories(data),
        played=len(days),
        answer_kinds=answer_kinds(data),
        first_question=first_question(data),
    )
