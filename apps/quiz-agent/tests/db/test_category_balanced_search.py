"""#229 fix 3 in real SQL: the balanced draw keeps every serving rule.

Language, difficulty, category choice, played questions, expiry and a stored
embedding still gate the draw; only the similarity ranking is gone. Runs on the
private scratch database of the stock-count tests (skips without
`TEST_DATABASE_URL`).
"""

from __future__ import annotations

import random
from collections import Counter
from datetime import timedelta

import pytest
import uuid
from sqlalchemy import text
from app.retrieval.question_retriever import QuestionRetriever
from quiz_shared.models.session import QuizSession

from tests.db.test_question_stock_counts import NOW, _question, store  # noqa: F401

pytestmark = pytest.mark.asyncio


async def test_balanced_draw_is_even_and_obeys_the_filters(store):  # noqa: F811
    rows = []
    for cat, n in {"entertainment": 60, "science": 30, "sports": 3}.items():
        rows += [_question(category=cat) for _ in range(n)]
    hard = _question(category="sports", difficulty="hard")
    sk = _question(category="sports", language="sk")
    expired = _question(category="sports", expires_at=NOW - timedelta(days=1))
    played = rows[-1]  # a sports row
    no_vector = _question(category="sports")
    for q in [*rows, hard, sk, expired, no_vector]:
        assert await store.upsert(q) is True
    async with store._session_factory() as db:
        await db.execute(
            text("UPDATE questions SET embedding = NULL WHERE id = :id"),
            {"id": uuid.UUID(no_vector.id)},
        )
        await db.commit()

    retriever = QuestionRetriever(store, rng=random.Random(4))
    session = QuizSession(
        session_id="s",
        language="en",
        current_difficulty="easy",
        asked_question_ids=[played.id],
    )
    filters = retriever._build_metadata_filters("easy", session)
    got = await store.search(
        filters=filters,
        n_results=30,
        excluded_ids=[played.id],
        category_balanced=True,
        rng=random.Random(4),
    )
    ids = {q.id for q in got}
    assert len(got) == 30
    assert not ids & {hard.id, sk.id, expired.id, played.id, no_vector.id}
    counts = Counter(q.category for q in got)
    # sports has only 2 playable rows: it gives both, the others split the rest.
    assert counts["sports"] == 2
    assert counts["entertainment"] == counts["science"] == 14

    only_sci = await store.search(
        filters={**filters, "category": {"$in": ["science"]}},
        n_results=30,
        category_balanced=True,
        rng=random.Random(1),
    )
    assert {q.category for q in only_sci} == {"science"}
