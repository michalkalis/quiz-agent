"""#229 — same-fact judge for the corpus gray zone and cross-language twins.

Why: a native sk/cs question is often the same fact as an English one the
player also hears (audit: 18% of native questions), and pairs at 0.70-0.85 in
one language slip under the 0.85 cosine. The judge decides both. It must never
drop on its own failure, never ask for more than 5 verdicks per candidate, and
never compare sk with cs or look at archived rows.
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Any

import pytest
from app.orchestrator import OrderContext
from app.orchestrator.stages.dedup import DedupStage
from app.orchestrator.stages.grayzone_judge import GrayZoneJudge
from langchain_core.messages import AIMessage
from quiz_shared.models.question import Question


class _Sink:
    async def start_step(self, step: str, info: Any = None) -> int:
        return 0

    async def finish_step(self, step: str, event_id: int, info: Any = None) -> None:
        return None

    async def publish(
        self, event_id: int, step: str, progress: int, info: Any = None
    ) -> None:
        return None


def _q(
    idx: str, text: str, answer: str, lang: str = "en", status: str = "approved"
) -> Question:
    return Question(
        id=idx,
        question=text,
        correct_answer=answer,
        topic="t",
        category="culture",
        difficulty="medium",
        language=lang,
        review_status=status,
    )


class _Store:
    """Language-aware stand-in for the corpus store; archived rows are
    filtered the way ``live_only`` does in SQL."""

    def __init__(self, rows: list[tuple[Question, float]]) -> None:
        self.rows = rows

    @staticmethod
    def _ok(q, servable_to_non_english):
        return not servable_to_non_english or not q.language_dependent

    async def find_duplicates(
        self,
        question_text,
        threshold=0.85,
        language=None,
        live_only=False,
        query_embedding=None,
        servable_to_non_english=False,
    ):
        return [
            (q, s)
            for q, s in self.rows
            if s >= threshold
            and self._ok(q, servable_to_non_english)
            and (language is None or (q.language or "en") == language)
            and (not live_only or q.review_status in ("approved", "pending_review"))
        ]

    async def find_by_answer_key(
        self, language, answer_key, limit=5, servable_to_non_english=False
    ):
        return [
            q
            for q, _ in self.rows
            if self._ok(q, servable_to_non_english)
            and (q.language or "en") == language
            and q.review_status in ("approved", "pending_review")
            and str(q.correct_answer).lower() == answer_key
        ][:limit]


class _Client:
    def __init__(self, verdict: str = "YES", fail: bool = False) -> None:
        self.verdict, self.fail, self.prompts = verdict, fail, []

    async def ainvoke(self, prompt: str) -> AIMessage:
        self.prompts.append(prompt)
        if self.fail:
            raise RuntimeError("judge backend down")
        return AIMessage(content=self.verdict)


async def _run(store, candidate, client, tmp: Path, cross=True):
    gold = tmp / "g.json"
    gold.write_text("[]")
    judge = GrayZoneJudge(model="m", client=client)
    stage = DedupStage(
        store,
        gold_standard_path=gold,
        grayzone_judge=judge,
        corpus_scope=True,
        cross_language=cross,
    )
    ctx = OrderContext(
        order_id=uuid.uuid4(), prompt="p", language=candidate.language, target_count=1
    )
    ctx.questions = [candidate]
    result = await stage.run(ctx, _Sink())  # type: ignore[arg-type]
    return stage, ctx, result


@pytest.mark.asyncio
async def test_gray_zone_same_language_pair_dropped_by_judge(tmp_path, caplog):
    stored = _q("old", "Which planet has most moons?", "Saturn")
    cand = _q("new", "Which planet is orbited by most moons?", "Saturn")
    with caplog.at_level(logging.INFO):
        _, ctx, result = await _run(
            _Store([(stored, 0.78)]), cand, _Client("YES"), tmp_path
        )
    assert ctx.questions == []
    assert result.info["drop_reasons"]["grayzone_judge"] == 1
    # The drop log names the matched id, the similarity and the rule.
    assert "corpus id=old" in caplog.text and "0.780" in caplog.text
    assert "rule=grayzone_judge" in caplog.text


@pytest.mark.asyncio
async def test_sk_candidate_with_english_twin_is_dropped(tmp_path, caplog):
    twin = _q("en1", "Whose lasso forces people to tell the truth?", "Wonder Woman")
    cand = _q("sk1", "Čie laso núti ľudí hovoriť pravdu?", "Wonder Woman", lang="sk")
    with caplog.at_level(logging.INFO):
        # 0.55 is far below the 0.70 gray zone: only the twin rule sees it.
        _, ctx, result = await _run(
            _Store([(twin, 0.55)]), cand, _Client("YES"), tmp_path
        )
    assert ctx.questions == []
    assert result.info["drop_reasons"]["cross_language_judge"] == 1
    assert "corpus id=en1" in caplog.text
    assert "rule=cross_language" in caplog.text


@pytest.mark.asyncio
async def test_same_answer_english_twin_found_even_with_low_similarity(tmp_path):
    twin = _q("en1", "What colour was the Hulk originally?", "Grey")
    cand = _q("sk1", "Akej farby bol pôvodne Hulk?", "grey", lang="sk")
    _, ctx, _ = await _run(_Store([(twin, 0.10)]), cand, _Client("YES"), tmp_path)
    assert ctx.questions == []


@pytest.mark.asyncio
async def test_sk_and_cs_are_never_compared(tmp_path):
    sk_row = _q("sk1", "Aké je hlavné mesto Českej republiky?", "Praha", lang="sk")
    cand = _q("cs1", "Jaké je hlavní město České republiky?", "Praha", lang="cs")
    client = _Client("YES")
    _, ctx, _ = await _run(_Store([(sk_row, 0.95)]), cand, client, tmp_path)
    assert [q.id for q in ctx.questions] == ["cs1"]
    assert client.prompts == []


@pytest.mark.asyncio
async def test_judge_failure_keeps_candidate_and_logs_loudly(tmp_path, caplog):
    stored = _q("old", "Which planet has most moons?", "Saturn")
    cand = _q("new", "Which planet is orbited by most moons?", "Saturn")
    with caplog.at_level(logging.ERROR):
        _, ctx, _ = await _run(
            _Store([(stored, 0.78)]), cand, _Client(fail=True), tmp_path
        )
    assert [q.id for q in ctx.questions] == ["new"]
    assert "judge unavailable" in caplog.text


@pytest.mark.asyncio
async def test_judge_failure_on_twin_check_keeps_candidate(tmp_path, caplog):
    twin = _q("en1", "Lasso question", "Wonder Woman")
    cand = _q("sk1", "Laso otázka", "Wonder Woman", lang="sk")
    with caplog.at_level(logging.ERROR):
        _, ctx, _ = await _run(
            _Store([(twin, 0.6)]), cand, _Client(fail=True), tmp_path
        )
    assert [q.id for q in ctx.questions] == ["sk1"]
    assert "judge unavailable" in caplog.text


@pytest.mark.asyncio
async def test_archived_question_does_not_block(tmp_path):
    archived = _q("arch", "Which planet has most moons?", "Saturn", status="archived")
    cand = _q("new", "Which planet is orbited by most moons?", "Saturn")
    client = _Client("YES")
    _, ctx, _ = await _run(_Store([(archived, 0.78)]), cand, client, tmp_path)
    assert [q.id for q in ctx.questions] == ["new"]
    assert client.prompts == []


@pytest.mark.asyncio
async def test_at_most_five_judge_calls_per_candidate(tmp_path):
    rows = [(_q(f"en{i}", f"Q{i}", f"A{i}"), 0.80 - i * 0.01) for i in range(8)]
    client = _Client("NO")
    _, ctx, _ = await _run(
        _Store(rows), _q("new", "Something", "Other"), client, tmp_path
    )
    assert len(client.prompts) == 5
    assert [q.id for q in ctx.questions] == ["new"]


@pytest.mark.asyncio
async def test_cross_language_off_does_not_look_at_english(tmp_path):
    twin = _q("en1", "Lasso question", "Wonder Woman")
    cand = _q("sk1", "Laso otázka", "Wonder Woman", lang="sk")
    client = _Client("YES")
    _, ctx, _ = await _run(_Store([(twin, 0.6)]), cand, client, tmp_path, cross=False)
    assert [q.id for q in ctx.questions] == ["sk1"]
    assert client.prompts == []


@pytest.mark.asyncio
async def test_untranslated_but_servable_english_twin_is_compared(tmp_path):
    """The game machine-translates non-language-dependent English rows at serve
    time, so a sk player hears this one with no stored translation: it must
    count as a twin, or the same fact reaches the player twice."""
    twin = _q("en1", "Whose lasso forces people to tell the truth?", "Wonder Woman")
    cand = _q("sk1", "Čie laso núti ľudí hovoriť pravdu?", "Wonder Woman", lang="sk")
    client = _Client("YES")
    _, ctx, _ = await _run(_Store([(twin, 0.7)]), cand, client, tmp_path)
    assert ctx.questions == []
    assert len(client.prompts) >= 1


@pytest.mark.asyncio
async def test_language_dependent_english_row_is_not_compared(tmp_path):
    """A language-dependent English row (wordplay) is never served to sk/cs, so
    the player never meets it next to the native question."""
    twin = _q("en1", "Whose lasso forces people to tell the truth?", "Wonder Woman")
    twin.language_dependent = True
    cand = _q("sk1", "Čie laso núti ľudí hovoriť pravdu?", "Wonder Woman", lang="sk")
    client = _Client("YES")
    _, ctx, _ = await _run(_Store([(twin, 0.7)]), cand, client, tmp_path)
    assert [q.id for q in ctx.questions] == ["sk1"]
    assert client.prompts == []
