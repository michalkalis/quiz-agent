"""#229 fix 3 — the game start is varied and the category mix is even.

Before, candidates were the 50 rows nearest a fixed sentence, so every new
player began with the same questions and the mix followed that sentence (sports
26% of the start vs 9% of the pool). Founder 2026-12-04: only a varied start;
the category ratio must not depend on how many questions the pool has.
"""

import random
from collections import Counter

import pytest
from app.retrieval.question_retriever import QuestionRetriever
from quiz_shared.database.pgvector_client import _even_share_draw
from quiz_shared.models.question import Question
from quiz_shared.models.session import QuizSession

pytestmark = pytest.mark.asyncio

# A 10x skewed pool: entertainment is the big one, sports the tiny one.
POOL_SHAPE = {"entertainment": 400, "science": 200, "history": 80, "sports": 40}


# Distinct embeddings, like real rows (equal ones would tie the diversity step).
_EMB = random.Random(123)


def _q(qid: str, category: str) -> Question:
    return Question(
        id=qid,
        question=f"Question {qid}?",
        type="text",
        correct_answer="a",
        topic=f"t-{qid}",
        category=category,
        difficulty="medium",
        review_status="approved",
        embedding=[_EMB.random(), _EMB.random()],
    )


def _pool() -> list[Question]:
    return [_q(f"{cat}-{i}", cat) for cat, n in POOL_SHAPE.items() for i in range(n)]


class _DrawStore:
    """Stands in for the SQL: same exclusions, same draw function."""

    def __init__(self, pool):
        self.pool = pool
        self.calls = []

    async def search(
        self,
        query_text=None,
        filters=None,
        n_results=10,
        excluded_ids=None,
        category_balanced=False,
        rng=None,
    ):
        self.calls.append(
            {"query_text": query_text, "balanced": category_balanced, "rng": rng}
        )
        if not category_balanced:
            return self.pool[:n_results]
        excluded = set(excluded_ids or [])
        rows = [q for q in self.pool if q.id not in excluded]
        by_cat: dict = {}
        for q in rows:
            by_cat.setdefault(q.category, []).append(q.id)
        ids = set(_even_share_draw(by_cat, n_results, rng))
        return [q for q in rows if q.id in ids]

    async def get(self, qid):
        return next((q for q in self.pool if q.id == qid), None)

    async def count(self, *a, **k):
        return len(self.pool)


def _session(**kw) -> QuizSession:
    return QuizSession(session_id="s", current_difficulty="medium", language="en", **kw)


def test_draw_gives_every_category_the_same_share_whatever_its_size():
    by_cat = {c: [f"{c}{i}" for i in range(n)] for c, n in POOL_SHAPE.items()}
    chosen = _even_share_draw(by_cat, 48, random.Random(1))
    counts = Counter(i.rstrip("0123456789") for i in chosen)
    assert set(counts.values()) == {12}


def test_tiny_category_gives_what_it_has_and_the_rest_is_spread():
    by_cat = {
        "a": ["a1"],
        "b": [f"b{i}" for i in range(30)],
        "c": [f"c{i}" for i in range(30)],
    }
    chosen = _even_share_draw(by_cat, 21, random.Random(2))
    counts = Counter(i[0] for i in chosen)
    assert len(chosen) == 21 and len(set(chosen)) == 21
    assert counts["a"] == 1 and counts["b"] == counts["c"] == 10


def test_draw_never_exceeds_what_exists():
    assert len(_even_share_draw({"a": ["1", "2"]}, 50, random.Random(3))) == 2
    assert _even_share_draw({}, 50, random.Random(3)) == []


async def test_different_seeds_start_with_different_questions():
    firsts = set()
    for seed in range(8):
        r = QuestionRetriever(_DrawStore(_pool()), rng=random.Random(seed))
        firsts.add((await r.get_next_question(_session())).id)
    # The fixed-sentence ranking returned the same row for everyone.
    assert len(firsts) >= 5


async def test_start_of_a_game_is_evenly_mixed_on_a_skewed_pool():
    r = QuestionRetriever(_DrawStore(_pool()), rng=random.Random(7))
    session = _session()
    cats = Counter()
    for _ in range(40):
        q = await r.get_next_question(session)
        session.asked_question_ids.append(q.id)
        cats[q.category] += 1
    # Pool shares are 55/27/11/5 %; an even mix keeps each near 25 %.
    for cat in POOL_SHAPE:
        assert 6 <= cats[cat] <= 14, cats


async def test_same_category_never_twice_in_a_row_while_others_exist():
    r = QuestionRetriever(_DrawStore(_pool()), rng=random.Random(11))
    session = _session()
    seq = []
    for _ in range(30):
        q = await r.get_next_question(session)
        session.asked_question_ids.append(q.id)
        seq.append(q.category)
    assert all(a != b for a, b in zip(seq, seq[1:])), seq


async def test_played_questions_are_never_returned():
    r = QuestionRetriever(_DrawStore(_pool()), rng=random.Random(5))
    session = _session()
    seen = set()
    for _ in range(60):
        q = await r.get_next_question(session)
        assert q.id not in seen
        seen.add(q.id)
        session.asked_question_ids.append(q.id)


async def test_general_pool_asks_for_a_balanced_draw_without_a_query():
    store = _DrawStore(_pool())
    r = QuestionRetriever(store, rng=random.Random(0))
    await r.get_next_question(_session())
    assert store.calls[0]["balanced"] is True
    assert store.calls[0]["query_text"] is None


async def test_custom_pack_keeps_the_old_unbalanced_path():
    store = _DrawStore(_pool())
    r = QuestionRetriever(store, rng=random.Random(0))
    await r.get_next_question(_session(pack_id="11111111-1111-1111-1111-111111111111"))
    assert store.calls[0]["balanced"] is False


async def test_empty_difficulty_falls_back_to_a_balanced_draw_not_fixed_sentence_order():
    """When the chosen difficulty is exhausted the fallback must stay varied:
    no query text, balanced draw, and no same-filter step (it could only
    return what the draw rejected)."""
    pool = _pool()

    class _OnlyHard(_DrawStore):
        async def search(self, query_text=None, filters=None, **kw):
            if (filters or {}).get("difficulty") == "medium":
                self.calls.append({"query_text": query_text, "balanced": True})
                return []
            return await super().search(query_text, filters, **kw)

    store = _OnlyHard(pool)
    r = QuestionRetriever(store, rng=random.Random(0))
    q = await r.get_next_question(_session())
    assert q is not None
    assert all(c["query_text"] is None and c["balanced"] for c in store.calls)
    # primary (empty) + one fallback draw; the old same-filter step is skipped
    assert len(store.calls) == 2
