"""#268.5: a player's very first quiz opens with two easy questions of any type.

Why: the first questions decide whether a new player stays. Somebody who has
played before, or who chose a difficulty, must not get a different game.
"""

from __future__ import annotations

import random
from datetime import UTC, datetime

import pytest
from app.retrieval.question_retriever import FIRST_QUIZ_OPENING, QuestionRetriever
from quiz_shared.models.question import Question
from quiz_shared.models.session import QuizSession


def _question(qid: str, difficulty: str, type: str) -> Question:
    return Question(
        id=qid,
        question=f"Question {qid}?",
        type=type,
        possible_answers={"a": "One", "b": "Two"} if type != "text" else None,
        correct_answer="a" if type != "text" else "One",
        topic=qid,
        category="nature",
        difficulty=difficulty,
        created_at=datetime.now(UTC),
    )


OPENERS = [
    _question(f"open{i}", "easy", t)
    for i, t in enumerate(["text", "text_multichoice"] * 2)
]
# The openers are the only easy ones, so any other pick is visible.
REST = [_question(f"rest{i}", d, "text") for d in ("medium", "hard") for i in range(9)]


class Store:
    def __init__(self, rows):
        self.rows = rows

    async def search(self, query_text, filters, n_results, excluded_ids, **_):
        types = filters["type"]
        types = types["$in"] if isinstance(types, dict) else [types]
        return [
            q
            for q in self.rows
            if q.id not in excluded_ids
            and q.type in types
            and q.difficulty == filters["difficulty"]
        ]

    async def get(self, qid):
        return next((q for q in self.rows if q.id == qid), None)


async def _play(rows=(*OPENERS, *REST), rounds=4, **session) -> list[bool]:
    """Which of the first questions were easy."""
    s = QuizSession(
        session_id="s", language="en", **{"current_difficulty": "random", **session}
    )
    r = QuestionRetriever(question_store=Store(list(rows)), rng=random.Random(1))

    async def nothing_pending(_):
        return []

    async def equally_different(*_):
        return 1.0

    r._structure_fix_pending = nothing_pending
    r._calculate_semantic_diversity = equally_different  # needs a paid API
    r._determine_difficulty = lambda _: "medium"
    out = []
    for _ in range(rounds):
        q = await r.get_next_question(s)
        assert q is not None and q.id not in s.asked_question_ids
        s.asked_question_ids.append(q.id)
        out.append(q.id.startswith("open"))
    return out


@pytest.mark.asyncio
async def test_the_first_quiz_opens_easy_and_then_goes_on_as_usual():
    assert await _play() == [True] * FIRST_QUIZ_OPENING + [False, False]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "known",
    [
        {"client_excluded_ids": ["old"]},  # the phone remembers a question
        {"server_excluded_ids": ["old"]},  # reinstalled, the server remembers
        {"current_difficulty": "hard"},  # chose a difficulty
    ],
)
async def test_everybody_else_plays_as_before(known):
    assert await _play(**known) == [False] * 4


@pytest.mark.asyncio
@pytest.mark.parametrize("only", ["text", "text_multichoice"])
async def test_any_type_of_easy_question_can_open(only):
    """Founder 2026-12-29: not only questions with options."""
    openers = [q for q in OPENERS if q.type == only]
    assert await _play(rows=[*openers, *REST]) == [True, True, False, False]


@pytest.mark.asyncio
async def test_no_fitting_question_still_starts_the_quiz():
    assert await _play(rows=REST) == [False] * 4
