"""#255 255.4 — a pulled question leaves NEW draws only, in real SQL.

Founder rule (2026-12-02): pulling a question never changes a set that is
already fixed. A daily challenge drawn for today keeps its questions, a quiz
shared with a friend gives the friend the same questions in the same order,
and only new draws (a normal quiz's next question, the availability count,
tomorrow's daily set, a family round's pool) leave the question out. A
question the founder returns is drawn again; a retired one stays out.

Why the shared-quiz case matters: a shared quiz re-checks every question
through ``shared_question()``, which builds the same filters as a draw. If the
exclusion were hard-wired into ``_build_metadata_filters`` instead of switched
on by the drawing paths, the friend would silently lose the question.
"""

from __future__ import annotations

import uuid

import pytest
from app.db.base import utcnow
from app.db.models import QuestionPull
from app.question_pulls import set_pull_status
from app.retrieval.question_retriever import QuestionRetriever
from quiz_shared.models.session import QuizSession

from tests.db.test_question_stock_counts import _question, store  # noqa: F401

pytestmark = pytest.mark.asyncio


async def _put(store, **overrides):  # noqa: F811
    q = _question(**overrides)
    assert await store.upsert(q) is True
    return q.id


async def _pull(store, question_id: str, status: str = "pulled") -> None:  # noqa: F811
    async with store._session_factory() as db:
        db.add(
            QuestionPull(
                id=uuid.uuid4(),
                question_id=question_id,
                pulled_at=utcnow(),
                reason_counts={"wrong_fact": 3},
                reporter_count=3,
                status=status,
            )
        )
        await db.commit()


async def _play_out(retriever: QuestionRetriever, session: QuizSession) -> list[str]:
    served: list[str] = []
    for _ in range(20):
        question = await retriever.get_next_question(session)
        if question is None:
            return served
        served.append(question.id)
        session.asked_question_ids.append(question.id)
    raise AssertionError("retriever never ran dry")


async def test_new_draw_and_count_leave_a_pulled_question_out(store):  # noqa: F811
    """The count must match what can be drawn, or the app promises a quiz
    length the retriever cannot deliver (#174)."""
    kept, pulled = await _put(store), await _put(store)
    await _pull(store, pulled)
    retriever = QuestionRetriever(question_store=store)

    session = QuizSession(session_id="s")
    assert await retriever.count_available(session) == 1
    assert await _play_out(retriever, session) == [kept]
    assert await retriever.count_available(session) == 0


async def test_fixed_sets_keep_a_pulled_question_in_order(store):  # noqa: F811
    """Today's daily set and an existing shared quiz were fixed before the
    pull, so both still play it, in the stored order."""
    pulled, after = await _put(store), await _put(store)
    await _pull(store, pulled)
    retriever = QuestionRetriever(question_store=store)

    daily = QuizSession(
        session_id="d",
        daily_challenge_date="2026-12-08",
        fixed_question_ids=[pulled, after],
        max_questions=2,
    )
    assert await _play_out(retriever, daily) == [pulled, after]

    shared = QuizSession(
        session_id="f",
        user_id="friend",
        shared_quiz_id="share",
        fixed_question_ids=[pulled, after],
        max_questions=2,
    )
    assert await _play_out(retriever, shared) == [pulled, after]


async def test_shared_question_still_returns_a_pulled_question(store):  # noqa: F811
    """Fails if the exclusion moves into ``_build_metadata_filters`` itself."""
    pulled = await _put(store)
    await _pull(store, pulled)
    retriever = QuestionRetriever(question_store=store)

    session = QuizSession(session_id="f", shared_quiz_id="share")
    assert (await retriever.shared_question(session, pulled)).id == pulled


async def test_next_days_daily_set_and_family_pool_leave_it_out(store):  # noqa: F811
    kept, pulled = await _put(store), await _put(store)
    band_kept = await _put(store, age_band="kids_7_9", language="en")
    band_pulled = await _put(store, age_band="kids_7_9", language="en")
    for qid in (pulled, band_pulled):
        await _pull(store, qid)
    retriever = QuestionRetriever(question_store=store)

    assert {q.id for q in await retriever.daily_candidates("en")} == {kept}
    family = QuizSession(session_id="k", language="en", age_band="kids_7_9")
    assert await retriever.band_pool_ids(family) == [band_kept]


async def test_returned_question_is_drawn_again_retired_stays_out(store):  # noqa: F811
    returned, retired = await _put(store), await _put(store)
    await _pull(store, returned)
    await _pull(store, retired)
    retriever = QuestionRetriever(question_store=store)
    assert await retriever.count_available(QuizSession(session_id="s")) == 0

    assert await set_pull_status(store._session_factory, returned, "returned")
    assert await set_pull_status(store._session_factory, retired, "retired")

    session = QuizSession(session_id="s")
    assert await retriever.count_available(session) == 1
    assert await _play_out(retriever, session) == [returned]
    assert [q.id for q in await retriever.daily_candidates("en")] == [returned]
