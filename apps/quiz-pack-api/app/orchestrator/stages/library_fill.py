"""LibraryFill: the last seats of a custom pack from approved questions (#228 228.4).

Founder 2026-11-05: ideally a pack is never filled from the library, only when
the topics match really closely, and the player is not told. So this runs only
for a pack that would otherwise be delivered short (TopUpStage calls it after
its floor check), and a question must pass every step below. Steps 1-3 and
their numbers come from the measurement in
``docs/research/vector-search-dedup-audit-2026-12-02.md`` section 4: no
similarity between a request and a question is proof on its own.

1. Approved, unexpired corpus questions of the pack's language, audience and
   difficulty that this player has neither been asked nor been given in an
   earlier pack, similar enough to the request.
2. Close to a question already in the pack (same topic), below the duplicate
   threshold (not the same fact).
3. The scope check confirms the question is exactly what was asked for.

TopUpStage then runs the survivors through the pack's own duplicate checks and
saves copies (``pack_copy``); the corpus rows are never touched. Every failed
step means fewer questions, never weaker ones: when the player's history cannot
be read, ``find`` raises and the pack stays as it is.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any, Protocol

from quiz_shared.models.question import (
    EXTRA_CATEGORY_PREFIX,
    GenerationProvenance,
    Question,
)
from sqlalchemy import or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.audience import is_child
from app.db.models import GenerationOrder, QuestionRow, row_to_question
from app.orchestrator.context import OrderContext
from app.orchestrator.stages.dedup import (
    DEFAULT_COSINE_THRESHOLD,
    _cosine,
    _with_norm,
)
from app.orchestrator.stages.generation import _player_request
from app.orchestrator.stages.grayzone_judge import _answer_text
from app.pack_reuse import identity_ids
from app.sourcing.scope_check import ScopeChecker

logger = logging.getLogger(__name__)

# Request-to-question similarity; Slovak and Czech run higher overall.
MIN_REQUEST_SIMILARITY_EN = 0.50
MIN_REQUEST_SIMILARITY = 0.55
# Similarity to at least one question already in the pack.
MIN_PACK_SIMILARITY = 0.65
MAX_CANDIDATES = 20

# Key in `GenerationProvenance.extra`: the corpus question a pack row copies.
LIBRARY_KEY = "library_question_id"

# `asked_questions` and `question_pulls` belong to quiz-agent (same database).
_NOT_PULLED = text(
    "NOT EXISTS (SELECT 1 FROM question_pulls p"
    " WHERE p.question_id = questions.id::text AND p.status IN ('pulled', 'retired'))"
)
_NEW_TO_PLAYER = text(
    "NOT EXISTS (SELECT 1 FROM asked_questions a"
    " WHERE a.question_id = questions.id::text AND a.subject_id = ANY(:ids))"
    " AND NOT EXISTS (SELECT 1 FROM questions own"
    " JOIN question_packs op ON op.id = own.pack_id"
    " WHERE op.user_id = ANY(:ids)"
    f" AND own.provenance->'extra'->>'{LIBRARY_KEY}' = questions.id::text)"
)


class Embedder(Protocol):
    async def embed(self, text: str) -> list[float]: ...


class LibraryFill:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        embedder: Embedder,
        scope: ScopeChecker | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._embedder = embedder
        self._scope = scope or ScopeChecker()

    async def find(self, ctx: OrderContext) -> list[Question]:
        """Corpus questions (original ids) that fit, best match first."""
        request = _player_request(ctx) or ctx.theme or ctx.category or ""
        if not request or not ctx.questions:
            return []
        near = await self._near_request(ctx, await self._embedder.embed(request))
        near = await self._near_pack(ctx, near)
        inside = await self._scope.inside(
            request,
            [f"{q.question} (answer: {_answer_text(q)})" for q in near],
            ctx.audience,
        )
        found = [q for i, q in enumerate(near) if i in inside]
        logger.info(
            "LibraryFill order_id=%s: %d close to the pack, %d confirmed",
            ctx.order_id, len(near), len(found),
        )
        return found

    async def _near_request(
        self, ctx: OrderContext, request_embedding: list[float]
    ) -> list[Question]:
        t = QuestionRow
        minimum = (
            MIN_REQUEST_SIMILARITY_EN if ctx.language == "en" else MIN_REQUEST_SIMILARITY
        )
        distance = t.embedding.cosine_distance(request_embedding)
        stmt = select(t).where(
            t.pack_id.is_(None),
            t.review_status == "approved",
            t.embedding.is_not(None),
            t.type.in_(("text", "text_multichoice")),
            t.media_url.is_(None),
            # The rotating extra categories play only when picked by name.
            ~t.category.startswith(EXTRA_CATEGORY_PREFIX, autoescape=True),
            t.age_band == ctx.audience
            if is_child(ctx.audience)
            else t.age_band.is_(None),
            t.language == ctx.language
            if ctx.language != "en"
            else or_(t.language == "en", t.language.is_(None)),
            _NOT_PULLED,
            distance <= 1 - minimum,
        )
        # Like the pack copy (#225): an expired question is not sold as playable.
        stmt = stmt.where(or_(t.expires_at.is_(None), t.expires_at > datetime.now(UTC)))
        if ctx.difficulty:
            stmt = stmt.where(t.difficulty == ctx.difficulty)
        async with self._session_factory() as session:
            order = await session.get(GenerationOrder, ctx.order_id)
            # No owner (an admin order, a CLI trial) means no history to respect.
            if order is not None and order.user_id:
                ids = sorted(await identity_ids(session, order.user_id, strict=True))
                stmt = stmt.where(_NEW_TO_PLAYER.bindparams(ids=ids))
            rows = await session.scalars(stmt.order_by(distance).limit(MAX_CANDIDATES))
            return [row_to_question(r) for r in rows]

    async def _near_pack(
        self, ctx: OrderContext, candidates: list[Question]
    ) -> list[Question]:
        if not candidates:
            return []
        pack = []
        for q in ctx.questions:
            vector = ctx.pack_embeddings.get(q.id)
            if vector is None:
                vector = list(await self._embedder.embed(q.question))
                ctx.pack_embeddings[q.id] = vector
            pack.append(_with_norm(vector))
        kept = []
        for q in candidates:
            own = _with_norm(q.embedding)
            nearest = max(_cosine(own, v) for v in pack)
            if MIN_PACK_SIMILARITY <= nearest < DEFAULT_COSINE_THRESHOLD:
                kept.append(q)
        return kept


def pack_copy(question: Question) -> Question:
    """The question as a new row of the pack, in the shape every pack row has:
    own id, not part of the approved corpus, no stored embedding."""
    meta = question.generation_metadata or GenerationProvenance()
    fresh: dict[str, Any] = {
        "id": str(uuid.uuid4()),
        "generation_metadata": meta.model_copy(
            update={"extra": {**meta.extra, LIBRARY_KEY: question.id}}
        ),
        "created_at": datetime.now(UTC),
        "review_status": "pending_review",
        "reviewed_by": None,
        "reviewed_at": None,
        "embedding": None,
        "embedding_model": None,
        "embedding_dim": None,
        "embedding_qa": None,
        "embedding_qa_model": None,
        "usage_count": 0,
        "user_ratings": {},
        "boost_until": None,
    }
    return question.model_copy(update=fresh)
