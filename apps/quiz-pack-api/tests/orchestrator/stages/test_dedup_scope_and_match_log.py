"""#229 — vector search and duplicate check audit, fixes 4 and 5.

Why: the corpus check compared a candidate with every row of every language,
so a Czech question written after its Slovak twin (sk and cs embed 0.80-0.94
apart) was dropped for a row no Czech player would ever hear. And a dropped
candidate left no trace of WHICH stored question it hit, so wrongly dropped
questions could not be counted. Customer orders keep the old, unscoped query.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

import pytest
from app.orchestrator import OrderContext
from app.orchestrator.offline_stages import build_dedup_stage
from app.orchestrator.stages.dedup import DedupStage
from quiz_shared.models.question import Question


class _NullSink:
    async def start_step(self, step: str, info: Any = None) -> int:
        return 0

    async def finish_step(self, step: str, event_id: int, info: Any = None) -> None:
        return None

    async def publish(self, event_id: int, step: str, progress: int, info: Any = None) -> None:
        return None


def _q(qid: str, text: str, language: str) -> Question:
    return Question(
        id=qid,
        question=text,
        correct_answer="Saturn",
        topic="Space",
        category="science-nature",
        difficulty="medium",
        language=language,
    )


SK_TWIN = _q("sk_1", "Ktorá planéta má najviac mesiacov?", "sk")
CS_TWIN = _q("cs_1", "Která planeta má nejvíce měsíců?", "cs")
CS_CANDIDATE = _q("new_cs", "Která planeta má nejvíc měsíců?", "cs")


class _CorpusStore:
    """Stands in for the pgvector store; honours the same `language` /
    `live_only` narrowing (done in SQL by the real one)."""

    def __init__(self, rows: list[tuple[Question, float]]) -> None:
        self._rows = rows
        self.kwargs: list[dict[str, Any]] = []

    async def find_duplicates(
        self,
        question_text: str,
        threshold: float = 0.85,
        language: str | None = None,
        live_only: bool = False,
        **_: Any,
    ) -> list[tuple[Question, float]]:
        self.kwargs.append({"language": language, "live_only": live_only})
        return [
            (q, s)
            for q, s in self._rows
            if s >= threshold and (language is None or (q.language or "en") == language)
        ]


def _ctx(q: Question) -> OrderContext:
    ctx = OrderContext(
        order_id=uuid.uuid4(), prompt="space", language=q.language or "en", target_count=1
    )
    ctx.questions = [q]
    return ctx


@pytest.mark.asyncio
async def test_czech_candidate_is_not_dropped_for_its_slovak_twin() -> None:
    store = _CorpusStore([(SK_TWIN, 0.91)])
    stage = build_dedup_stage(store)  # type: ignore[arg-type]
    ctx = _ctx(CS_CANDIDATE)

    result = await stage.run(ctx, _NullSink())  # type: ignore[arg-type]

    assert [q.id for q in ctx.questions] == ["new_cs"], "a Czech player never hears the sk row"
    assert result.info["dropped"] == 0
    assert store.kwargs == [{"language": "cs", "live_only": True}]


@pytest.mark.asyncio
async def test_same_language_twin_still_drops() -> None:
    """The scope must not blunt the check: a Czech twin still blocks."""
    stage = build_dedup_stage(_CorpusStore([(SK_TWIN, 0.91), (CS_TWIN, 0.90)]))  # type: ignore[arg-type]
    ctx = _ctx(CS_CANDIDATE)

    await stage.run(ctx, _NullSink())  # type: ignore[arg-type]

    assert ctx.questions == []


@pytest.mark.asyncio
async def test_customer_order_stage_keeps_the_unscoped_query() -> None:
    """Customer packs (DedupStage built directly) must ask exactly as before."""
    store = _CorpusStore([(SK_TWIN, 0.91)])
    ctx = _ctx(CS_CANDIDATE)

    await DedupStage(store, None).run(ctx, _NullSink())  # type: ignore[arg-type]

    assert store.kwargs == [{"language": None, "live_only": False}]
    assert ctx.questions == []  # legacy behaviour, untouched


@pytest.mark.asyncio
async def test_similarity_drop_records_matched_question_and_score(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Without the pair, wrongly dropped questions cannot be counted later."""
    stage = build_dedup_stage(_CorpusStore([(CS_TWIN, 0.9123)]))  # type: ignore[arg-type]
    ctx = _ctx(CS_CANDIDATE)

    with caplog.at_level(logging.INFO, logger="app.orchestrator.stages.dedup"):
        await stage.run(ctx, _NullSink())  # type: ignore[arg-type]

    row = stage.last_decisions[0]
    assert (row["reason"], row["match_id"], row["score"]) == ("cosine", "cs_1", 0.9123)
    assert row["match_question"] == CS_TWIN.question
    assert any(
        "id=new_cs" in r.getMessage()
        and "corpus id=cs_1" in r.getMessage()
        and "0.912" in r.getMessage()
        for r in caplog.records
    )
