"""Mixed difficulty mix and the recorded difficulty fallback (founder 2026-12-15)."""

import logging
import random
from unittest.mock import AsyncMock, MagicMock

import pytest

from quiz_shared.models.session import QuizSession

from app.retrieval import question_retriever as qr
from app.retrieval.question_retriever import QuestionRetriever


def _retriever() -> QuestionRetriever:
    return QuestionRetriever(question_store=MagicMock())


def _session(difficulty: str) -> QuizSession:
    return QuizSession(session_id="s", current_difficulty=difficulty, language="en")


def test_mixed_difficulty_leans_easy_and_hard_is_rarest(monkeypatch):
    """WHY: the founder decided mixed should feel relaxed (40/45/15); a revert
    to equal thirds would make quizzes harder than promised."""
    assert qr.MIXED_DIFFICULTY_WEIGHTS == {"easy": 0.40, "medium": 0.45, "hard": 0.15}
    monkeypatch.setattr(qr, "random", random.Random(7))
    retriever = _retriever()
    picks = [retriever._determine_difficulty(_session("random")) for _ in range(4000)]
    share = {d: picks.count(d) / len(picks) for d in ("easy", "medium", "hard")}
    assert share["hard"] < 0.22 < 0.33 < share["easy"]
    assert share["medium"] > share["easy"] > share["hard"]


def test_fixed_difficulty_is_not_resampled():
    """WHY: only "random" is mixed; a chosen difficulty must stay as chosen."""
    assert _retriever()._determine_difficulty(_session("hard")) == "hard"


async def _run_fallback(search_results):
    retriever = _retriever()
    retriever._store.search = AsyncMock(side_effect=search_results)
    session = _session("hard")
    return await retriever._fallback_retrieval(
        session,
        "hard",
        n_candidates=5,
        excluded_ids=[],
        filters=retriever._build_metadata_filters("hard", session),
    )


@pytest.mark.asyncio
async def test_other_difficulty_fallback_is_recorded(caplog):
    """WHY: serving easy when hard was asked is silent today; the record lets
    the founder see how often the corpus is too thin for a difficulty."""
    q = MagicMock()
    with caplog.at_level(logging.WARNING, logger=qr.logger.name):
        # fallback 1 empty, fallback 2 first other difficulty ("easy") hits
        result = await _run_fallback([[], [q]])
    assert result == [q]
    rec = [
        r.getMessage()
        for r in caplog.records
        if "difficulty_fallback" in r.getMessage()
    ]
    assert len(rec) == 1
    assert "requested=hard" in rec[0] and "served=easy" in rec[0]
    assert "step=other_difficulty" in rec[0] and "language=en" in rec[0]


@pytest.mark.asyncio
async def test_dropped_difficulty_fallback_is_recorded(caplog):
    """WHY: the last resort ignores difficulty entirely; that must be visible too."""
    q = MagicMock()
    with caplog.at_level(logging.WARNING, logger=qr.logger.name):
        await _run_fallback([[], [], [], [q]])
    rec = [
        r.getMessage()
        for r in caplog.records
        if "difficulty_fallback" in r.getMessage()
    ]
    assert len(rec) == 1
    assert "served=any" in rec[0] and "step=difficulty_dropped" in rec[0]


@pytest.mark.asyncio
async def test_same_difficulty_fallback_records_nothing(caplog):
    """WHY: fallback 1 keeps the requested difficulty, so logging it would be noise
    and would hide the real signal."""
    with caplog.at_level(logging.WARNING, logger=qr.logger.name):
        await _run_fallback([[MagicMock()]])
    assert not [r for r in caplog.records if "difficulty_fallback" in r.getMessage()]


@pytest.mark.asyncio
async def test_unranked_path_records_dropped_difficulty(caplog):
    """WHY: the no-embedding last resort also drops difficulty silently."""
    retriever = _retriever()
    q = MagicMock(embedding=[0.1])
    q.is_expired.return_value = False
    retriever._store.sample = AsyncMock(side_effect=[[], [q]])
    with caplog.at_level(logging.WARNING, logger=qr.logger.name):
        rows = await retriever._unranked_candidates({"difficulty": "hard"}, 5, [], "sk")
    assert rows == [q]
    rec = [
        r.getMessage()
        for r in caplog.records
        if "difficulty_fallback" in r.getMessage()
    ]
    assert len(rec) == 1 and "requested=hard" in rec[0] and "language=sk" in rec[0]
