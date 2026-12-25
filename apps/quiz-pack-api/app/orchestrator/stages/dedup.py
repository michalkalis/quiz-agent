"""DedupStage — drops near-duplicate questions before persistence (issue #36 task 2.8).

Two independent checks, either of which is enough to drop a question:

- **Cosine similarity ≥ 0.85** against the existing question corpus, via
  `QuestionStore.find_duplicates`. Catches questions that paraphrase an
  already-stored question (semantic dup).
- **Jaccard token overlap ≥ 0.80** against `gold_standard.json`. Catches
  near-verbatim copies of the curated gold-standard set we use as a
  reviewer baseline — we never want a generated pack to mirror that
  list (it would pollute eval signal and look lazy to reviewers).
- **Jaccard token overlap ≥ 0.60** against earlier questions of the SAME
  batch (#72, 2026-07-10). The corpus lookup cannot see not-yet-persisted
  batchmates, so without this a single batch can repeat itself; stricter
  than the gold threshold because same-batch dupes share one quiz.
- **Same-fact reuse in the SAME batch (#153 Phase 0.1)** — a fact may back
  only ONE question per pack. Two checks, either drops the later question:
  identical fact key (normalized ``source_url`` + normalized answer), which
  catches open-vs-MCQ rephrasings of one fact; and content-token Jaccard
  ≥ 0.35 over question+answer with stopwords removed, which catches
  paraphrases sharing the same substance (the 2026-08-07 batch's dup pairs
  measured 0.39–0.52 on this metric while its noisiest non-dup pair sat at
  0.21). Known residual: the same fact arriving from two different sources
  with disjoint wording (pair 15/17 of that batch, 0.12 here and 0.735 on
  embedding cosine vs a 0.738 non-dup pair) is NOT separable by any
  threshold — accepted gap, documented in issue #153.
- **QA cosine similarity ≥ 0.90 (#170 D2, ``qa_embedding=True`` only)** —
  closes exactly that gap: the candidate's question+answer text is compared
  against the corpus's ``embedding_qa`` column, where same-fact pairs sit
  higher than on question-only vectors. Default OFF; when ON the stage first
  refuses to run over a corpus whose QA backfill is incomplete, because a
  half-covered column would silently lose recall.
- **Gray-zone judge (#170 D7, ``grayzone_judge`` injected only)** — a
  candidate whose nearest corpus match sits in ``[0.70, cosine threshold)``
  gets one pairwise "same fact?" model verdict (``GrayZoneJudge``); "yes"
  drops under its own reason, everything else falls back to today's
  below-threshold pass. Bounded per run, warns when the budget is gone.
- **In-pack cosine (#203 203.9, ``in_pack_cosine=True``, worker with
  ``PACK_SUBTHEMES`` only)** — the question's embedding against every question
  already in the pack and earlier batchmates, same threshold as the corpus
  check. Embeddings live in ``ctx.pack_embeddings`` (memory only).
- **In-pack same-fact judge (``in_pack_judge``, customer orders)** — the
  gray-zone judge's pairwise "same fact?" verdict, asked of each new question
  against its ``IN_PACK_JUDGE_NEIGHBOURS`` nearest questions already in the
  pack, with no cosine floor. One customer pack is one topic, so every pair
  sits close on cosine and a true/false statement of a fact ("...and you
  could really drive it. True or false?") shares few words and only part of
  its meaning with the open question it answers; neither word overlap nor a
  threshold separates them (2026-11-18 LEGO kids pack). "yes" drops the later
  question; an outage, a parse failure or a spent budget keeps it.

The dropped count is published via `StageResult.info["dropped"]` so SSE
clients see the filter activity, mirroring `VerificationStage`'s shape.

The constructor takes an **async** duplicate finder; in production that is
`PgvectorQuestionStore` itself, awaited directly on the worker loop (#150).
It used to take the sync `QuestionStore` Protocol, which in the worker meant
`SyncPgvectorStore` — a `future.result()` bridge that parked the whole worker
event loop for the duration of every embedding + query, making #139's
heartbeat, per-stage belt and sweep inert exactly where a stall was most
likely. The `pack_id` filter (`WHERE pack_id IS NULL OR pack_id =
ctx.pack_id`) belongs inside the store's query implementation, not here.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any, Protocol

from quiz_shared.database.pgvector_client import DEFAULT_QA_COSINE_THRESHOLD
from quiz_shared.models.question import Question

from app.orchestrator.context import OrderContext, StageResult
from app.orchestrator.progress_sink import ProgressSink
from app.orchestrator.stages.grayzone_judge import GRAYZONE_LOW, GrayZoneJudge
from app.orchestrator.stages.strictness import NO_STRICTNESS, Strictness

DEFAULT_COSINE_THRESHOLD = 0.85
DEFAULT_JACCARD_THRESHOLD = 0.80
# Stricter than the gold-standard threshold: two same-fact rewordings in ONE
# batch land in the same quiz, and the June-18 audit variants ("record as the
# longest" vs "record for being the longest") overlap at ~0.7 — 0.80 would
# miss them. 0.60 still clears genuinely distinct questions that merely share
# a topic (measured ~0.36 on same-topic pairs).
DEFAULT_IN_BATCH_JACCARD_THRESHOLD = 0.60
# #153 Phase 0.1 — same-fact paraphrase check: question+answer tokens with
# stopwords removed. Calibrated on the 2026-08-07 rated batch: true dup pairs
# 0.39/0.46/0.52, noisiest non-dup pair 0.21 → 0.35 keeps a wide margin both
# ways.
DEFAULT_FACT_JACCARD_THRESHOLD = 0.35
# In-pack same-fact judge: pairs asked per new question (its nearest earlier
# pack questions by cosine), and the per-order call budget. Two neighbours,
# because a true/false rewording need not be the single nearest; 150 calls
# covers a 30-pack's ~60 candidates (about $0.09 at most on DEDUP_JUDGE).
IN_PACK_JUDGE_NEIGHBOURS = 2
IN_PACK_JUDGE_MAX_CALLS = 150
# #229 — vector search and duplicate check audit, fixes 1 and 2 (corpus runs):
# at most this many same-fact judge calls per candidate (gray-zone neighbours
# of its own language, or cross-language twin candidates), and the lowest
# similarity at which an English neighbour is worth asking the judge about
# (audit: native sk/cs twins of English questions sat at 0.38-0.80).
JUDGE_CALLS_PER_CANDIDATE = 5
CROSS_LANGUAGE_MIN_SIMILARITY = 0.50
CROSS_LANGUAGE_SOURCE = "en"
TWIN_LANGUAGES = frozenset({"sk", "cs"})

# #192: letters of any alphabet, so Slovak/Czech words keep their diacritic
# letters ("[a-z0-9]+" cut "čokoláda" into "okol", "d", "a"). ASCII text
# tokenizes exactly as before.
_TOKEN_RE = re.compile(r"[^\W_]+")

logger = logging.getLogger(__name__)

# Function words only — topical content words must survive so the fact check
# compares substance, not phrasing.
_STOPWORDS = frozenset(
    ["a", "an", "the", "of", "in", "on", "at", "to", "for", "is", "are", "was", "were", "be", "been", "do", "does", "did", "doing", "what", "which", "who", "whom", "whose", "how", "when", "where", "why", "your", "you", "it", "its", "not", "no", "but", "and", "or", "as", "by", "with", "from", "this", "that", "these", "those", "there", "here", "have", "has", "had", "can", "could", "will", "would", "may", "might", "most", "more"]
)


class AsyncDuplicateFinder(Protocol):
    """The single async method `DedupStage` needs from a question store.

    Deliberately narrower than `quiz_shared.database.question_store.
    QuestionStore`: the stage never reads or writes questions, so requiring
    the full (sync) protocol is what pushed this call onto the blocking
    `SyncPgvectorStore` bridge in the first place.
    """

    async def find_duplicates(
        self, question_text: str, threshold: float = 0.85
    ) -> list[tuple[Question, float]]: ...


class AsyncQaDuplicateFinder(Protocol):
    """#170 D2 — the question+answer branch of the corpus lookup.

    Only required when ``qa_embedding=True``; the customer-pack worker never
    turns it on, so the plain ``AsyncDuplicateFinder`` stays sufficient there.
    """

    async def find_duplicates_qa(
        self,
        question_text: str,
        correct_answer: Any,
        possible_answers: dict[str, str] | None = None,
        threshold: float = DEFAULT_QA_COSINE_THRESHOLD,
    ) -> list[tuple[Question, float]]: ...

    async def count_qa_backfill_gap(self) -> int: ...

    async def count_missing_language(self) -> int: ...


class AsyncAnswerFinder(Protocol):
    """#229 fix 2 — live corpus rows of one language with a normalized answer."""

    async def find_by_answer_key(
        self,
        language: str,
        answer_key: str,
        limit: int = 5,
        servable_to_non_english: bool = False,
    ) -> list[Question]: ...


QA_BACKFILL_INSTRUCTION = (
    "run `python scripts/backfill_embedding_qa.py --execute` (apps/quiz-pack-api) "
    "over this database before enabling DEDUP_QA_EMBEDDING"
)


class AsyncAnswerCounter(Protocol):
    """#170 D6 — how many *live corpus* rows already carry this normalized answer.

    Scope is the store's: ``pack_id IS NULL`` (customer packs never count,
    locked 3) and live review states only (gate F1 R2). The stage adds the
    answers it kept in the current batch on top.
    """

    async def count_answer_key(
        self, language: str, category: str, answer_key: str
    ) -> int: ...


class DedupStage:
    """Drops near-duplicate questions via cosine + Jaccard checks.

    #170 D5/D6: ``strictness`` and ``answer_counter`` are constructor
    parameters with defaults that reproduce today's behaviour exactly. Only
    ``scripts/generate_pack.py`` (corpus runs) ever fills them; the customer
    pack worker never does, so a mis-set prod secret cannot change a pack.
    """

    name = "dedup"

    def __init__(
        self,
        question_store: AsyncDuplicateFinder,
        gold_standard_path: str | Path | None,
        cosine_threshold: float = DEFAULT_COSINE_THRESHOLD,
        jaccard_threshold: float = DEFAULT_JACCARD_THRESHOLD,
        in_batch_threshold: float = DEFAULT_IN_BATCH_JACCARD_THRESHOLD,
        fact_jaccard_threshold: float = DEFAULT_FACT_JACCARD_THRESHOLD,
        strictness: Strictness | None = None,
        answer_counter: AsyncAnswerCounter | None = None,
        qa_embedding: bool = False,
        qa_cosine_threshold: float = DEFAULT_QA_COSINE_THRESHOLD,
        grayzone_judge: GrayZoneJudge | None = None,
        in_pack_cosine: bool = False,
        in_pack_judge: GrayZoneJudge | None = None,
        corpus_scope: bool = False,
        cross_language: bool = False,
    ) -> None:
        self._store = question_store
        # #229 fix 2 (corpus runs with a judge only): a native sk/cs candidate
        # is also put to the same-fact judge against English twins.
        self._cross_language = cross_language
        if cross_language and not hasattr(question_store, "find_by_answer_key"):
            raise ValueError(
                "DedupStage: cross_language is ON but the question store has no "
                "find_by_answer_key — the twin check would silently never run"
            )
        # #229 — vector search and duplicate check audit, fix 4 (corpus runs
        # only; customer orders keep the unscoped query): compare a candidate
        # only with live rows of its own language, so a Czech candidate is
        # never dropped for its Slovak twin.
        self._corpus_scope = corpus_scope
        # Customer orders only (worker, `--customer-order`): see module doc.
        self._in_pack_judge = in_pack_judge
        if in_pack_judge is not None and not hasattr(question_store, "embed"):
            raise ValueError(
                "DedupStage: in_pack_judge is set but the question store has no "
                "embed() — the same-fact judge would silently never run"
            )
        # #203 203.9 change 4 (worker only, PACK_SUBTHEMES): the corpus check
        # never sees the pack's own questions (pack rows carry no embedding),
        # and concurrent sub-theme calls cannot see each other. ON, every
        # question's embedding is kept in memory (`ctx.pack_embeddings`) and a
        # question at or above the corpus cosine threshold to one already in
        # the pack is dropped.
        self._in_pack_cosine = in_pack_cosine
        if in_pack_cosine and not hasattr(question_store, "embed"):
            raise ValueError(
                "DedupStage: in_pack_cosine is ON but the question store has no "
                "embed() — the in-pack check would silently never run"
            )
        self._gold_standard_path = (
            Path(gold_standard_path) if gold_standard_path is not None else None
        )
        self._cosine_threshold = cosine_threshold
        self._jaccard_threshold = jaccard_threshold
        self._in_batch_threshold = in_batch_threshold
        self._fact_jaccard_threshold = fact_jaccard_threshold
        self._strictness = strictness if strictness is not None else NO_STRICTNESS
        self._answer_counter = answer_counter
        if self._strictness.answer_cap and answer_counter is None:
            raise ValueError(
                "DedupStage: answer_cap is ON but no answer_counter was injected — "
                "the cap would silently count only the current batch"
            )
        self._qa_embedding = qa_embedding
        self._qa_cosine_threshold = qa_cosine_threshold
        if qa_embedding and not hasattr(question_store, "find_duplicates_qa"):
            raise ValueError(
                "DedupStage: qa_embedding is ON but the question store has no "
                "find_duplicates_qa — the QA branch would silently never run"
            )
        self._grayzone_judge = grayzone_judge
        self._judge_down = False
        self._gold_tokens: list[frozenset[str]] | None = None
        # Per-candidate trace of the last `run` (id, kept, reason, nearest
        # corpus pair + score). An attribute, not `StageResult.info`, so the
        # SSE payload of the customer path is untouched; the replay harness
        # (170.14b) and Session K's diff read it after the run.
        self.last_decisions: list[dict[str, Any]] = []

    # Per-candidate thresholds (D6): resolved by the candidate's category at
    # check time; a category without a profile gets the constructor scalar.
    def _scope(self, q: Question) -> dict[str, Any]:
        """Extra ``find_duplicates`` arguments for the corpus scope (none off)."""
        if not self._corpus_scope:
            return {}
        return {"language": q.language or "en", "live_only": True}

    def _cosine_for(self, q: Question) -> float:
        return self._strictness.cosine_for(q.category, self._cosine_threshold)

    def _in_batch_for(self, q: Question) -> float:
        return self._strictness.in_batch_for(q.category, self._in_batch_threshold)

    def _fact_for(self, q: Question) -> float:
        return self._strictness.fact_for(q.category, self._fact_jaccard_threshold)

    async def run(self, ctx: OrderContext, sink: ProgressSink) -> StageResult:
        if not ctx.questions:
            return StageResult(info={"kept": 0, "dropped": 0}, cost_cents=0)

        gold_tokens = self._load_gold_tokens()
        if self._qa_embedding:
            await self._assert_qa_corpus_ready()

        kept: list[Question] = []
        kept_tokens: list[frozenset[str]] = []
        kept_in_batch: list[float] = []  # each kept row's own in-batch threshold
        kept_fact_keys: set[tuple[str, str]] = set()
        kept_fact_tokens: list[frozenset[str]] = []
        kept_answer_counts: dict[tuple[str, str, str], int] = {}
        dropped = 0
        fact_dropped = 0
        cap_dropped = 0
        decisions: list[dict[str, Any]] = []
        reasons = {
            "cosine": 0,
            "cosine_qa": 0,
            "grayzone_judge": 0,
            "cross_language_judge": 0,
            "jaccard": 0,
            "in_batch": 0,
            "fact_key": 0,
            "fact_content": 0,
        }
        if self._in_pack_cosine:
            reasons["in_pack_cosine"] = 0
        if self._in_pack_judge is not None:
            reasons["in_pack_judge"] = 0
        embed = self._in_pack_cosine or self._in_pack_judge is not None
        kept_embeddings: list[tuple[list[float], float]] = []  # (vector, norm)
        # Aligned with `kept`, for the in-pack judge: each kept row's vector
        # (None after an embedding outage) and its index in `ctx.questions`.
        kept_vectors: list[tuple[list[float], float] | None] = []
        kept_index: list[int] = []
        for index, q in enumerate(ctx.questions):
            embedding = await self._pack_embedding(ctx, q) if embed else None
            verdict, pair = await self._cosine_verdict(
                q, self._cosine_for(q), embedding
            )
            if verdict is not None:
                dropped += 1
                reasons[verdict] += 1
                decisions.append(_decision(q, verdict, pair))
                continue
            if self._qa_embedding:
                qa_pair = await self._qa_match(q)
                if qa_pair is not None:
                    dropped += 1
                    reasons["cosine_qa"] += 1
                    decisions.append(_decision(q, "cosine_qa", qa_pair))
                    continue
            if self._is_jaccard_duplicate(q, gold_tokens):
                dropped += 1
                reasons["jaccard"] += 1
                decisions.append(_decision(q, "jaccard", None))
                continue
            # In-batch check (#72, 2026-07-10): the corpus lookup cannot see
            # questions from the same not-yet-persisted batch, so without this
            # a batch can carry near-verbatim repeats of itself (the June-18
            # audit batch had the same bridge question 3×). First occurrence
            # wins; later near-copies drop. #170 D6: a pairwise check between
            # two categories uses the STRICTER (lower) of the two thresholds,
            # so relaxing one category never loosens the other.
            q_tokens = _tokenize(q.question)
            q_in_batch = self._in_batch_for(q)
            if q_tokens and any(
                _jaccard(q_tokens, k) >= min(q_in_batch, k_thr)
                for k, k_thr in zip(kept_tokens, kept_in_batch)
            ):
                dropped += 1
                reasons["in_batch"] += 1
                decisions.append(_decision(q, "in_batch", None))
                continue
            # #203 203.9 change 4: same meaning as a question already in the
            # pack (any round) or an earlier batchmate. A persisted question
            # (#182 locked prefix) is never dropped — it may be mid-play.
            vector = _with_norm(embedding)
            if (
                self._in_pack_cosine
                and vector is not None
                and index >= ctx.locked_count
            ):
                threshold = self._cosine_for(q)
                similarity = max(
                    (_cosine(vector, k) for k in kept_embeddings), default=0.0
                )
                if similarity >= threshold:
                    dropped += 1
                    reasons["in_pack_cosine"] += 1
                    logger.info(
                        "DedupStage in-pack cosine dropped id=%s (%.3f >= %.2f)",
                        q.id,
                        similarity,
                        threshold,
                    )
                    decisions.append(_decision(q, "in_pack_cosine", None))
                    continue
            # Same-fact reuse (#153 Phase 0.1): one fact backs one question
            # per pack, across formats and top-up rounds (top-up merges
            # survivors before this stage re-runs, so earlier rounds are in
            # `kept_*` here). First occurrence wins. The exact fact-key match
            # stays global (D6); only the content threshold is per category.
            fact_key = _fact_key(q)
            fact_tokens = _fact_tokens(q)
            if fact_key is not None and fact_key in kept_fact_keys:
                fact_dropped += 1
                reasons["fact_key"] += 1
                logger.warning(
                    "DedupStage same-fact dropped id=%s (fact key reuse "
                    "url=%s answer=%s)",
                    q.id,
                    fact_key[0],
                    fact_key[1],
                )
                decisions.append(_decision(q, "fact_key", None))
                continue
            fact_threshold = self._fact_for(q)
            if fact_tokens and any(
                _jaccard(fact_tokens, k) >= fact_threshold for k in kept_fact_tokens
            ):
                fact_dropped += 1
                reasons["fact_content"] += 1
                logger.warning(
                    "DedupStage same-fact dropped id=%s (content overlap "
                    ">= %.2f with an earlier batchmate)",
                    q.id,
                    fact_threshold,
                )
                decisions.append(_decision(q, "fact_content", None))
                continue
            # #170 D6 — per-category repeated-answer cap (ANSWER_CAP). Not a
            # quality gate but a waste brake (locked 2): the candidate simply
            # drops, nothing is regenerated. Counted over live corpus rows
            # (store scope) plus what this batch already kept.
            if self._strictness.answer_cap and self._answer_counter is not None:
                cell = (
                    (q.language or "en"),
                    (q.category or ""),
                    _normalize_answer(q.correct_answer),
                )
                if cell[2]:
                    if cell not in kept_answer_counts:
                        kept_answer_counts[
                            cell
                        ] = await self._answer_counter.count_answer_key(*cell)
                    if kept_answer_counts[cell] >= self._strictness.cap_for(q.category):
                        cap_dropped += 1
                        logger.warning(
                            "DedupStage answer-cap dropped id=%s (%s/%s answer=%r "
                            "already at %d)",
                            q.id,
                            cell[0],
                            cell[1],
                            cell[2],
                            kept_answer_counts[cell],
                        )
                        decisions.append(_decision(q, "answer_cap", None))
                        continue
                    kept_answer_counts[cell] += 1
            decisions.append(_decision(q, None, pair))
            kept.append(q)
            kept_tokens.append(q_tokens)
            kept_in_batch.append(q_in_batch)
            kept_fact_tokens.append(fact_tokens)
            if fact_key is not None:
                kept_fact_keys.add(fact_key)
            if vector is not None:
                kept_embeddings.append(vector)
            kept_vectors.append(vector)
            kept_index.append(index)

        if self._in_pack_judge is not None:
            judged_out = await self._judge_in_pack(
                ctx, kept, kept_vectors, kept_index, decisions
            )
            if judged_out:
                fact_dropped += len(judged_out)
                reasons["in_pack_judge"] += len(judged_out)
                kept = [q for q in kept if q.id not in judged_out]
        ctx.questions = kept
        self.last_decisions = decisions
        judge = self._grayzone_judge
        return StageResult(
            info={
                "kept": len(kept),
                "dropped": dropped + fact_dropped + cap_dropped,
                "fact_dropped": fact_dropped,
                # #170: own counter so cap drops never blend into cosine drops
                # in the quality-guard metrics; `drop_reasons` is the full split.
                "answer_cap": cap_dropped,
                "drop_reasons": {**reasons, "answer_cap": cap_dropped},
                # #170 D7 — budget accounting; zeros when no judge is injected.
                "grayzone_judge_calls": judge.calls if judge else 0,
                "grayzone_judge_skipped": judge.skipped if judge else 0,
                **(
                    {
                        "in_pack_judge_calls": self._in_pack_judge.calls,
                        "in_pack_judge_skipped": self._in_pack_judge.skipped,
                    }
                    if self._in_pack_judge is not None
                    else {}
                ),
            },
            cost_cents=0,
        )

    async def _judge_in_pack(
        self,
        ctx: OrderContext,
        kept: list[Question],
        vectors: list[tuple[list[float], float] | None],
        indices: list[int],
        decisions: list[dict[str, Any]],
    ) -> set[str]:
        """Ids of kept questions that test the same fact as an earlier one.

        Each new question (not persisted, not cleared by an earlier run) is
        put to the judge against its nearest earlier kept questions; the calls
        run concurrently, so a round waits for one judge round-trip. The
        earlier question wins: it may already be persisted, and with the
        judge panel off (`JUDGE_GATE`, the worker default) there is no score
        yet at this point, so generation order is the pack's only ranking. A
        "yes" against a question that is itself dropped here still drops:
        both repeat the same fact.
        """
        judge = self._in_pack_judge
        assert judge is not None
        jobs: list[tuple[Question, Question, float]] = []
        judged: list[Question] = []
        for pos, q in enumerate(kept):
            vector = vectors[pos]
            if indices[pos] < ctx.locked_count or q.id in ctx.same_fact_cleared:
                continue
            judged.append(q)
            if vector is None:  # embedding outage: kept, like every outage
                continue
            nearest = sorted(
                (
                    (_cosine(vector, v), earlier)
                    for earlier, v in zip(kept[:pos], vectors[:pos])
                    if v is not None
                ),
                key=lambda pair: pair[0],
                reverse=True,
            )[:IN_PACK_JUDGE_NEIGHBOURS]
            jobs += [(q, earlier, score) for score, earlier in nearest]

        async def verdict(q: Question, earlier: Question, score: float) -> bool | None:
            try:
                return await judge.same_fact(q, earlier, score)
            except Exception:  # an outage never drops
                logger.warning(
                    "DedupStage in-pack judge failed for id=%s vs id=%s — kept",
                    q.id,
                    earlier.id,
                    exc_info=True,
                )
                return None

        verdicts = await asyncio.gather(*(verdict(*job) for job in jobs))
        dropped: dict[str, Question] = {}
        for (q, earlier, score), same in zip(jobs, verdicts):
            if same and q.id not in dropped:
                dropped[q.id] = earlier
                logger.warning(
                    "DedupStage in-pack judge dropped id=%s (same fact as id=%s, "
                    "cosine %.3f)",
                    q.id,
                    earlier.id,
                    score,
                )
        # Every question looked at here and kept is final, whatever the reason
        # (a "no", no verdict, no vector): a re-run never re-judges it.
        ctx.same_fact_cleared.update(q.id for q in judged if q.id not in dropped)
        for row in decisions:
            if row["id"] in dropped and row["kept"]:
                match = dropped[row["id"]]
                row.update(
                    kept=False,
                    reason="in_pack_judge",
                    match_id=match.id,
                    match_question=match.question,
                    score=None,
                )
        return set(dropped)

    async def _pack_embedding(
        self, ctx: OrderContext, question: Question
    ) -> list[float] | None:
        """#203 203.9: the question's embedding, computed once per order and
        kept in memory. A resumed attempt re-embeds what it loaded. An
        embedding outage skips the in-pack check for that question (same
        fail-safe as the corpus lookup: an outage never drops)."""
        cached = ctx.pack_embeddings.get(question.id)
        if cached is not None:
            return cached
        try:
            embedding = list(await self._store.embed(question.question))  # type: ignore[attr-defined]
        except Exception:
            logger.warning(
                "DedupStage could not embed id=%s for the in-pack check",
                question.id,
                exc_info=True,
            )
            return None
        ctx.pack_embeddings[question.id] = embedding
        return embedding

    async def _cosine_verdict(
        self,
        question: Question,
        threshold: float,
        embedding: list[float] | None = None,
    ) -> tuple[str | None, tuple[Question, float] | None]:
        """Question-only corpus check → (drop reason or None, nearest pair).

        Without a gray-zone judge this is exactly the legacy
        ``_cosine_match`` call. With one, the store is asked down to
        ``GRAYZONE_LOW`` so the nearest below-threshold match is visible; only
        the single nearest gray-zone pair is judged (one call per candidate).
        ``embedding`` (in-pack check on) is handed to the store so the text is
        not embedded twice.
        """
        reuse = {"query_embedding": embedding} if embedding is not None else {}
        reuse.update(self._scope(question))
        if self._grayzone_judge is None:
            match = await self._cosine_match(question, threshold, reuse)
            if match is None:
                return None, None
            logger.info(
                "DedupStage cosine dropped id=%s (%.3f vs corpus id=%s, "
                "rule=cosine>=%.2f)",
                question.id,
                match[1],
                match[0].id,
                threshold,
            )
            return "cosine", match
        try:
            matches = await self._store.find_duplicates(
                question.question, threshold=GRAYZONE_LOW, **reuse
            )
        except Exception:  # noqa: BLE001 — mirrors the legacy store fail-safe
            # Same fail-safe as the legacy branch: a store outage never drops.
            return None, None
        others = sorted(
            ((m, s) for m, s in matches if m.id != question.id),
            key=lambda pair: pair[1],
            reverse=True,
        )
        if not others:
            twin = await self._cross_language_verdict(question, embedding)
            return ("cross_language_judge", twin) if twin else (None, None)
        nearest = others[0]
        if nearest[1] >= threshold:
            logger.info(
                "DedupStage cosine dropped id=%s (%.3f vs corpus id=%s, "
                "rule=cosine>=%.2f)",
                question.id,
                nearest[1],
                nearest[0].id,
                threshold,
            )
            return "cosine", nearest
        # #229 fix 1: every gray-zone neighbour (nearest first), at most
        # JUDGE_CALLS_PER_CANDIDATE calls, the first "yes" drops.
        gray = [p for p in others if GRAYZONE_LOW <= p[1] < threshold]
        for match, score in gray[:JUDGE_CALLS_PER_CANDIDATE]:
            outcome = await self._ask_judge(question, match, score, "grayzone_judge")
            if outcome is True:
                return "grayzone_judge", (match, score)
            if outcome is None and self._judge_down:
                break
        twin = await self._cross_language_verdict(question, embedding)
        if twin is not None:
            return "cross_language_judge", twin
        return None, nearest

    async def _ask_judge(
        self, question: Question, match: Question, score: float, rule: str
    ) -> bool | None:
        """One same-fact call. ``True`` = drop. An outage keeps the candidate
        (never drops, never falls back to another model) and says so loudly."""
        judge = self._grayzone_judge
        assert judge is not None
        self._judge_down = False
        try:
            same = await judge.same_fact(question, match, score)
        except Exception:  # noqa: BLE001 — a judge outage must never drop
            self._judge_down = True
            logger.error(
                "DedupStage judge unavailable — candidate id=%s KEPT unjudged "
                "(rule=%s, vs corpus id=%s at %.3f)",
                question.id,
                rule,
                match.id,
                score,
                exc_info=True,
            )
            return None
        if same:
            logger.info(
                "DedupStage same-fact judge dropped id=%s (%.3f vs corpus id=%s, "
                "rule=%s)",
                question.id,
                score,
                match.id,
                rule,
            )
        return same

    async def _cross_language_verdict(
        self, question: Question, embedding: list[float] | None
    ) -> tuple[Question, float] | None:
        """#229 fix 2 — English twins of a native sk/cs candidate that the
        candidate's players also hear (English corpus rows the game serves to
        sk/cs: not language-dependent, no stored translation needed): rows
        with the same normalized answer, then the nearest English neighbours at
        similarity >= 0.50, at most 5 judge calls in total. sk and cs are never
        compared with each other (their players never meet). Store trouble or
        a judge outage keeps the candidate."""
        language = question.language or "en"
        if not (
            self._cross_language
            and self._grayzone_judge is not None
            and language in TWIN_LANGUAGES
        ):
            return None
        candidates: dict[str, tuple[Question, float, str]] = {}
        try:
            answer_key = _normalize_answer(question.correct_answer)
            if answer_key:
                for m in await self._store.find_by_answer_key(  # type: ignore[attr-defined]
                    CROSS_LANGUAGE_SOURCE,
                    answer_key,
                    limit=JUDGE_CALLS_PER_CANDIDATE,
                    servable_to_non_english=True,
                ):
                    candidates[m.id] = (m, 0.0, "cross_language_same_answer")
            kwargs: dict[str, Any] = {
                "language": CROSS_LANGUAGE_SOURCE,
                "live_only": True,
                # Only English rows a sk/cs player can be served (not
                # language-dependent; translated at serve time).
                "servable_to_non_english": True,
            }
            if embedding is not None:
                kwargs["query_embedding"] = embedding
            near = await self._store.find_duplicates(
                question.question, threshold=CROSS_LANGUAGE_MIN_SIMILARITY, **kwargs
            )
        except Exception:  # noqa: BLE001 — store outage never drops
            logger.warning(
                "DedupStage cross-language lookup failed for id=%s — kept",
                question.id,
                exc_info=True,
            )
            return None
        for m, score in sorted(near, key=lambda p: p[1], reverse=True):
            if m.id in candidates:
                candidates[m.id] = (m, score, "cross_language_same_answer")
            else:
                candidates[m.id] = (m, score, "cross_language_neighbour")
        for match, score, rule in list(candidates.values())[:JUDGE_CALLS_PER_CANDIDATE]:
            outcome = await self._ask_judge(question, match, score, rule)
            if outcome is True:
                return match, score
            if outcome is None and self._judge_down:
                return None
        return None

    async def _cosine_match(
        self,
        question: Question,
        threshold: float | None = None,
        reuse: dict[str, Any] | None = None,
    ) -> tuple[Question, float] | None:
        if threshold is None:
            threshold = self._cosine_threshold
        try:
            duplicates = await self._store.find_duplicates(
                question.question, threshold=threshold, **(reuse or {})
            )
        except Exception:
            # A failing store must not silently approve dups; surface via
            # info but do not drop the question on a store outage.
            return None
        # `find_duplicates` returns same-or-higher similarity matches, but
        # may include the question itself if it was already persisted. Skip
        # self-matches by id so a re-run is idempotent.
        for match, score in duplicates:
            if match.id != question.id:
                return match, score
        return None

    async def _qa_match(self, question: Question) -> tuple[Question, float] | None:
        """#170 D2 — same fact, disjoint wording: the nearest non-self QA match
        at or above the QA threshold, or ``None``. Unlike the question-only
        branch this does NOT swallow store errors: the flag is only ever on in
        corpus CLI runs, where a failing query must stop the run rather than
        quietly pass every candidate."""
        duplicates = await self._store.find_duplicates_qa(  # type: ignore[attr-defined]
            question.question,
            question.correct_answer,
            question.possible_answers,
            threshold=self._qa_cosine_threshold,
            **(
                {"language": question.language or "en"} if self._corpus_scope else {}
            ),
        )
        for match, score in duplicates:
            if match.id != question.id:
                logger.info(
                    "DedupStage cosine-qa dropped id=%s (%.3f vs corpus id=%s)",
                    question.id,
                    score,
                    match.id,
                )
                return match, score
        return None

    async def _assert_qa_corpus_ready(self) -> None:
        """Fail loud on an incomplete QA backfill; warn on NULL languages."""
        gap = await self._store.count_qa_backfill_gap()  # type: ignore[attr-defined]
        if gap:
            raise RuntimeError(
                f"DedupStage: qa_embedding is ON but {gap} live corpus row(s) "
                f"have an embedding and no embedding_qa — {QA_BACKFILL_INSTRUCTION}"
            )
        missing_language = await self._store.count_missing_language()  # type: ignore[attr-defined]
        if missing_language:
            logger.warning(
                "DedupStage: %d live corpus row(s) have language IS NULL — "
                "the free `backfill_embedding_qa.py --answer-key-only` pass sets them to 'en'",
                missing_language,
            )

    def _is_jaccard_duplicate(
        self, question: Question, gold_tokens: list[frozenset[str]]
    ) -> bool:
        if not gold_tokens:
            return False
        q_tokens = _tokenize(question.question)
        if not q_tokens:
            return False
        for gold in gold_tokens:
            if _jaccard(q_tokens, gold) >= self._jaccard_threshold:
                return True
        return False

    def _load_gold_tokens(self) -> list[frozenset[str]]:
        if self._gold_tokens is not None:
            return self._gold_tokens
        if self._gold_standard_path is None or not self._gold_standard_path.exists():
            self._gold_tokens = []
            return self._gold_tokens
        with self._gold_standard_path.open("r", encoding="utf-8") as fh:
            data: Any = json.load(fh)
        self._gold_tokens = [
            _tokenize(entry["question"])
            for entry in _gold_entries(data)
            if isinstance(entry, dict) and entry.get("question")
        ]
        return self._gold_tokens


def _decision(
    question: Question, reason: str | None, pair: tuple[Question, float] | None
) -> dict[str, Any]:
    """One row of ``DedupStage.last_decisions`` — JSON-serialisable."""
    return {
        "id": question.id,
        "question": question.question,
        "kept": reason is None,
        "reason": reason,
        "match_id": pair[0].id if pair else None,
        "match_question": pair[0].question if pair else None,
        "score": round(pair[1], 4) if pair else None,
    }


def _gold_entries(data: Any) -> Iterable[dict[str, Any]]:
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("questions"), list):
        return data["questions"]
    return []


def _tokenize(text: str) -> frozenset[str]:
    return frozenset(_TOKEN_RE.findall(text.lower()))


def _normalize_answer(answer: Any) -> str:
    return " ".join(_TOKEN_RE.findall(str(answer or "").lower()))


def _normalize_url(url: str) -> str:
    url = url.strip().lower()
    url = re.sub(r"^https?://", "", url)
    url = re.sub(r"^www\.", "", url)
    return url.rstrip("/")


def _fact_key(question: Question) -> tuple[str, str] | None:
    """Identity of the backing fact: normalized source URL + answer.

    ``None`` when either half is missing — a partial key would collapse
    distinct facts (e.g. every question lacking a URL would share a key).
    Different facts from the same listicle URL keep distinct answers, so the
    pair stays discriminating.
    """
    url = getattr(question, "source_url", None)
    answer = _normalize_answer(question.correct_answer)
    if not url or not answer:
        return None
    return (_normalize_url(url), answer)


def _fact_tokens(question: Question) -> frozenset[str]:
    """Content tokens of question + answer, stopwords removed."""
    tokens = _TOKEN_RE.findall(
        f"{question.question} {question.correct_answer or ''}".lower()
    )
    return frozenset(t for t in tokens if t not in _STOPWORDS)


def _with_norm(embedding: list[float] | None) -> tuple[list[float], float] | None:
    if not embedding:
        return None
    norm = math.sqrt(sum(x * x for x in embedding))
    return (embedding, norm) if norm > 0 else None


def _cosine(a: tuple[list[float], float], b: tuple[list[float], float]) -> float:
    if len(a[0]) != len(b[0]):
        return 0.0
    return sum(x * y for x, y in zip(a[0], b[0])) / (a[1] * b[1])


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    intersection = len(a & b)
    union = len(a | b)
    if union == 0:
        return 0.0
    return intersection / union
