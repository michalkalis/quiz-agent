"""Pgvector-backed `QuestionStore` (issue #36 task 2.19).

Async client over the ``questions`` table that quiz-pack-api manages via
alembic. The voice-quiz read path (task 2.20) is the primary consumer:
``apps/quiz-agent/app/retrieval/question_retriever.py`` swaps its
``ChromaDBClient`` default for this store.

Design notes
------------
- **Async-only.** Pgvector queries go through SQLAlchemy + asyncpg. Since
  #151 the serve path awaits this store directly (``QuestionRetriever`` is
  async, embeddings are awaited), so concurrent retrievals overlap. The
  synchronous ``SyncPgvectorStore`` facade remains only for the genuinely
  sync callers (pack worker dedup, admin/CLI).
- **Schema duplication is deliberate.** The ORM model lives in
  ``apps/quiz-pack-api/app/db/models/question.py``. Re-importing it here
  would invert the dependency direction (shared → app). Instead this file
  declares a *minimal* SQLAlchemy Core ``Table`` that mirrors only the
  columns the read path touches. The authoritative schema is alembic's.
- Cosine similarity uses pgvector's ``<=>`` operator (``cosine_distance``).
  Lower distance = more similar; results are returned ordered ascending.
"""

from __future__ import annotations

import inspect
import logging
import random
import uuid
from datetime import datetime, timezone
from typing import (
    Any,
    Awaitable,
    Callable,
    Dict,
    List,
    Optional,
    Sequence,
    Tuple,
    Union,
)

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Integer,
    String,
    Table,
    Text,
    and_,
    cast,
    column,
    delete,
    exists,
    func,
    or_,
    select,
    table,
    text,
)
from sqlalchemy import text as sa_text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..models.question import GenerationProvenance, Question
from ..utils.embeddings import generate_embedding_async
from ..utils.qa_text import qa_text
from ..utils.source_hash import source_hash_for
from ._schema import metadata as _metadata
from .engine import build_engine
from .translation_queries import (
    demote_stale_translations,
    fetch_servable_translations,
    fetch_structure_fix_pending_ids,
)

logger = logging.getLogger(__name__)

EMBEDDING_DIM = 1536

# #170 D2 — the question+answer branch of dedup has its OWN threshold: the QA
# text carries the answer, so same-fact pairs sit higher than on question-only
# vectors and a shared 0.85 would over-drop. Calibration is Session J/K's job.
DEFAULT_QA_COSINE_THRESHOLD = 0.90
# Upper bound on rows the QA query returns ABOVE the threshold filter — every
# returned row is a real match; the bound only keeps a pathological corpus
# (dozens of near-identical rows) from flooding the caller.
QA_DUPLICATES_LIMIT = 50

# #170 gate F1 R2 — "live corpus" for every #170 query: customer packs never
# count (locked 3) and archived rows (the 07-26 cull) are not part of the
# playable corpus. The legacy question-only `find_duplicates` predates this
# and is deliberately left untouched (hot path, locked 4).
_LIVE_CORPUS_SQL = "pack_id IS NULL AND review_status IN ('approved', 'pending_review')"


# #229 fix 2 — what the retriever serves from the English corpus to a sk/cs
# session: `_build_metadata_filters` keeps English/NULL-language rows minus
# `language_dependent` ones (translated at serve time, a stored translation is
# not required). Pack, archived and rejected rows are excluded by
# `_LIVE_CORPUS_SQL`, which callers combine with this.
_SERVABLE_TO_NON_ENGLISH_SQL = "language_dependent = false"


# Every embedder use in this class happens inside an ``async def``, so an
# embedder may be a coroutine function (the default since #151) or a plain
# callable (test stubs, callers that already hold a sync embedder). ``_embed``
# awaits whichever it gets.
Embedder = Callable[[str], Union[List[float], Awaitable[List[float]]]]

# Bounds the pgvector leg of a retrieval. The serve path runs inside the voice
# loop's latency budget, so a query that cannot finish in this window must fail
# loudly rather than hang the request (#151). Applies per connection, so it also
# covers the admin/write callers sharing this engine.
DEFAULT_STATEMENT_TIMEOUT_MS = 5_000

# Minimal mirror of the `questions` table managed by quiz-pack-api alembic.
# Only the columns the voice-quiz read path needs are declared; INSERTs
# rely on Postgres defaults / nullable columns for everything else.
questions_table = Table(
    "questions",
    _metadata,
    Column("id", PGUUID(as_uuid=True), primary_key=True),
    Column("question", Text, nullable=False),
    Column("type", String(32), nullable=False),
    Column("possible_answers", JSONB, nullable=True),
    Column("correct_answer", JSONB, nullable=False),
    Column("headline_answer", Text, nullable=True),
    Column("alternative_answers", JSONB, nullable=False),
    Column("topic", String(128), nullable=False),
    Column("category", String(64), nullable=False),
    Column("difficulty", String(16), nullable=False),
    Column("tags", JSONB, nullable=False),
    Column("language_dependent", Boolean, nullable=False),
    Column("age_appropriate", String(8), nullable=True),
    Column("language", String(16), nullable=True),
    Column("pack_id", PGUUID(as_uuid=True), nullable=True),
    Column("source", String(32), nullable=False),
    Column("source_url", Text, nullable=True),
    Column("source_excerpt", Text, nullable=True),
    Column("review_status", String(32), nullable=False),
    Column("embedding", Vector(EMBEDDING_DIM), nullable=True),
    Column("embedding_model", String(64), nullable=True),
    Column("embedding_dim", Integer, nullable=True),
    Column("usage_count", Integer, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=True),
    Column("freshness_tag", String(64), nullable=True),
    # #195 — fresh-question selection boost window (NULL = never boosted).
    Column("boost_until", DateTime(timezone=True), nullable=True),
    # #206 — country a local question is tied to (NULL = universal).
    Column("local_scope", String(8), nullable=True),
    # #236 — child band the question is written for (NULL = ordinary). The
    # retriever keeps NULL-band rows only, unless a session asks for a band.
    Column("age_band", String(16), nullable=True),
    Column("explanation", Text, nullable=True),
    Column("media_url", Text, nullable=True),
    Column("image_subtype", String(32), nullable=True),
    Column("provenance", JSONB, nullable=True),
    # #168 DD1: derived retrieval index over `question_translations` — the
    # languages this question may be served in. Written ONLY by the translation
    # pipeline (`PIPELINE_OWNED_COLUMNS`) and by the DD3 demotion below; ordinary
    # question writers never send it, so it keeps its `'{}'` server default.
    # `server_default` mirrors the migration, not decoration: ordinary writers
    # omit the column entirely, so without it every INSERT would violate NOT NULL.
    Column(
        "approved_languages",
        ARRAY(Text),
        nullable=False,
        server_default=sa_text("'{}'::text[]"),
    ),
)


# #255 255.4 — questions pulled from new draws after player reports. The table
# belongs to quiz-agent's alembic (same database); this lightweight handle is
# deliberately NOT on `_metadata`, so no other app's create_all makes it.
NOT_PULLED_KEY = "$not_pulled"
PULL_EXCLUDING_STATUSES = ("pulled", "retired")
_question_pulls = table("question_pulls", column("question_id"), column("status"))


# Filter operators allowed via the QuestionStore.search filters dict.
# ChromaDB-style ``{"$in": [...]}`` keeps `QuestionRetriever` filter
# construction working unchanged at the seam.
def _build_where(filters: Dict[str, Any]) -> List[Any]:
    """Translate ChromaDB-style filter dict to SQLAlchemy WHERE clauses."""
    clauses: List[Any] = []
    for key, value in filters.items():
        if key == "$or":
            # Native sk/cs corpus (founder 2026-10-08): the language gate is a
            # disjunction of two column groups (EN rows vs. native rows), which
            # the flat per-column dict cannot express. Each branch is a
            # filter dict of its own, ANDed internally.
            clauses.append(or_(*(and_(*_build_where(branch)) for branch in value)))
            continue
        if key == NOT_PULLED_KEY:
            # #255 255.4: leave out questions pulled after player reports. Only
            # the retriever's drawing paths send this key; fixed sets (daily
            # challenge, shared quiz) never do, so they keep their questions.
            if value:
                clauses.append(
                    ~exists().where(
                        _question_pulls.c.question_id
                        == cast(questions_table.c.id, Text),
                        _question_pulls.c.status.in_(PULL_EXCLUDING_STATUSES),
                    )
                )
            continue
        col = questions_table.c.get(key)
        if col is None:
            # Fail loud (#168 DD2). This used to skip silently as a
            # "best-effort constraint", but the filter dict now carries the
            # serving *gate* (`approved_languages`), and a silently dropped
            # gate key means serving every untranslated question — exactly the
            # failure the gate exists to prevent. Verified there is no live
            # caller relying on the old contract: every key the retriever emits
            # is a real column, and quiz-pack-api's `filters` dicts are applied
            # in Python (`generation/storage.py`) and never reach this store.
            raise ValueError(
                f"Unknown filter key {key!r} — not a column of `questions`. "
                f"Known columns: {sorted(questions_table.c.keys())}"
            )
        if isinstance(value, dict) and "$contains" in value:
            # Postgres array containment (`@>`) — the DD1 serving gate.
            wanted = value["$contains"]
            clauses.append(
                col.contains(wanted if isinstance(wanted, list) else [wanted])
            )
        elif isinstance(value, dict) and "$in" in value:
            clauses.append(col.in_(value["$in"]))
        elif isinstance(value, dict) and "$in_or_null" in value:
            # Native sk/cs corpus (founder 2026-10-08): legacy rows have
            # language NULL and are English, so a plain IN would drop them
            # (SQL: NULL IN (...) is never true).
            clauses.append(or_(col.in_(value["$in_or_null"]), col.is_(None)))
        elif isinstance(value, dict) and "$not_prefix_or_null" in value:
            # #242: "does not start with <prefix>, or is NULL". A plain `$ne`
            # (or NOT LIKE) would drop NULL categories (NULL <> x is never
            # true), hiding every unlabelled question from the mixed quiz.
            clauses.append(
                or_(
                    col.is_(None),
                    ~col.startswith(value["$not_prefix_or_null"], autoescape=True),
                )
            )
        elif isinstance(value, dict) and "$ne" in value:
            clauses.append(col != value["$ne"])
        elif isinstance(value, dict) and ("$gt" in value or "$lt" in value):
            # Open range on one column (#199 — "boosted past a horizon but not
            # forever"): both bounds may sit in the same dict. Anything else
            # beside them is a typo; fail loud like an unknown filter key,
            # since a dropped bound silently widens the count.
            extra = set(value) - {"$gt", "$lt"}
            if extra:
                raise ValueError(
                    f"Unsupported operators {sorted(extra)} beside $gt/$lt on "
                    f"{key!r} — a range dict takes only $gt and $lt."
                )
            if "$gt" in value:
                clauses.append(col > value["$gt"])
            if "$lt" in value:
                clauses.append(col < value["$lt"])
        elif value is not None and isinstance(col.type, PGUUID):
            # UUID columns (pack_id, #95): asyncpg binds a uuid.UUID, not a raw
            # str — coerce like every other UUID-column touch point (delete/
            # excluded_ids). A None value falls through to the IS NULL branch.
            clauses.append(col == _coerce_uuid(value))
        else:
            clauses.append(col == value)
    return clauses


def _even_share_draw(by_category: Dict[Any, List[Any]], n: int, rng: Any) -> List[Any]:
    """Pick up to ``n`` items, the same count per category (water-filling:
    a small category gives everything, the rest is shared by the others)."""
    pools = {c: list(ids) for c, ids in by_category.items() if ids}
    for ids in pools.values():
        rng.shuffle(ids)
    chosen: List[Any] = []
    open_cats = sorted(pools, key=str)
    while open_cats and len(chosen) < n:
        share, extra = divmod(n - len(chosen), len(open_cats))
        order = list(open_cats)
        rng.shuffle(order)  # who gets the leftover seats is random too
        for i, cat in enumerate(order):
            take = share + (1 if i < extra else 0)
            chosen.extend(pools[cat][:take])
            pools[cat] = pools[cat][take:]
        open_cats = [c for c in open_cats if pools[c]]
    return chosen


class PgvectorQuestionStore:
    """Async pgvector-backed implementation of the `QuestionStore` shape."""

    def __init__(
        self,
        session_factory: Optional[async_sessionmaker[AsyncSession]] = None,
        database_url: Optional[str] = None,
        embedder: Embedder = generate_embedding_async,
        statement_timeout_ms: int = DEFAULT_STATEMENT_TIMEOUT_MS,
    ) -> None:
        if session_factory is None:
            if not database_url:
                raise ValueError(
                    "PgvectorQuestionStore requires session_factory or database_url"
                )
            # The shared builder, not a bare create_async_engine: it pre-pings
            # pooled connections, so one the server dropped while idle is
            # replaced instead of failing the next quiz start (#200).
            engine = build_engine(
                database_url,
                # asyncpg passes these straight to the server on connect.
                connect_args={
                    "server_settings": {"statement_timeout": str(statement_timeout_ms)}
                },
            )
            session_factory = async_sessionmaker(
                engine, class_=AsyncSession, expire_on_commit=False
            )
        self._session_factory = session_factory
        self._embedder = embedder

    def with_embedder(self, embedder: Embedder) -> PgvectorQuestionStore:
        """The same database (one engine, one pool) with another embedder.

        #235: the voice-quiz lookup bounds its query embedding tightly, while
        the admin writes sharing this store keep the long default."""
        return PgvectorQuestionStore(
            session_factory=self._session_factory, embedder=embedder
        )

    # ── Writes ─────────────────────────────────────────────────────────

    async def add(self, question: Question) -> bool:
        """Insert a question. Idempotent on id via `ON CONFLICT DO NOTHING`."""
        embedding = await self._embedding_for(question)
        row = _question_to_row_dict(question, embedding)
        try:
            async with self._session_factory() as session:
                stmt = (
                    pg_insert(questions_table)
                    .values(row)
                    .on_conflict_do_nothing(index_elements=["id"])
                )
                await session.execute(stmt)
                await session.commit()
            return True
        except Exception as e:  # pragma: no cover - surface only on DB outage
            logger.error("PgvectorQuestionStore.add failed: %s", e, exc_info=True)
            return False

    async def upsert(self, question: Question) -> bool:
        """Insert or replace by id (`ON CONFLICT DO UPDATE`).

        Canonical write for the admin/feedback surface (#41 D3) — matches
        `ChromaDBQuestionStore.upsert`: never silently no-ops on an existing
        id, every field is overwritten from the given `Question`.

        Also the place an English edit is *noticed* (#168 DD3). This is the
        shared write path behind `POST /questions/backfill-sources`,
        `/questions/review-status`, `/questions/set-category` and quiz-pack-api's
        persist stage; if the new text hashes differently from what an approved
        translation was approved against, that translation is demoted to `stale`
        and loses its language in the SAME transaction. Doing it here instead of
        in a scheduled job means it cannot be forgotten and adds no founder
        process. (`add()` needs no such leg: `ON CONFLICT DO NOTHING` can never
        edit an existing row.)
        """
        embedding = await self._embedding_for(question)
        row = _question_to_row_dict(question, embedding)
        try:
            async with self._session_factory() as session:
                stmt = pg_insert(questions_table).values(row)
                stmt = stmt.on_conflict_do_update(
                    index_elements=["id"],
                    # `approved_languages` is absent from `row` and therefore
                    # from `set_`: it is pipeline-owned, so an ordinary question
                    # write must never clobber it (`PIPELINE_OWNED_COLUMNS`).
                    set_={k: stmt.excluded[k] for k in row if k != "id"},
                )
                await session.execute(stmt)
                demoted = await demote_stale_translations(
                    session, questions_table, row["id"], source_hash_for(question)
                )
                await session.commit()
            if demoted:
                logger.warning(
                    "Question %s edited — demoted approved translations to stale: %s",
                    row["id"],
                    ",".join(sorted(demoted)),
                )
            return True
        except Exception as e:  # pragma: no cover - surface only on DB outage
            logger.error("PgvectorQuestionStore.upsert failed: %s", e, exc_info=True)
            return False

    async def delete(self, question_id: str) -> bool:
        """Delete by id. Idempotent like the Chroma store: deleting an absent
        (or non-UUID, hence absent) id is a successful no-op."""
        qid = _coerce_uuid(question_id)
        if qid is None:
            return True
        try:
            async with self._session_factory() as session:
                await session.execute(
                    delete(questions_table).where(questions_table.c.id == qid)
                )
                await session.commit()
            return True
        except Exception as e:  # pragma: no cover - surface only on DB outage
            logger.error("PgvectorQuestionStore.delete failed: %s", e, exc_info=True)
            return False

    # ── Reads ──────────────────────────────────────────────────────────

    async def get(self, question_id: str) -> Optional[Question]:
        qid = _coerce_uuid(question_id)
        if qid is None:
            return None
        async with self._session_factory() as session:
            result = await session.execute(
                select(questions_table).where(questions_table.c.id == qid)
            )
            row = result.mappings().first()
            return _row_to_question(row) if row else None

    async def get_translations(
        self,
        question_ids: List[str],
        language: str,
        statuses: Sequence[str] = ("approved",),
    ) -> Dict[str, Dict[str, Any]]:
        """Servable translations for `question_ids` into `language`, keyed by
        question id (#168 DD5) — one indexed lookup, batched over the ids.

        The single source for both display and grading in a non-EN session, so
        an id missing from the result is a *drop*, never an English fallback
        (locked decision 2). `language="en"` is a caller bug, not a query: the
        English text lives on the question row itself.

        Each record carries its `status` and the gate's `verification` evidence:
        a TestFlight caller also asks for `rejected` rows (#176) and must be able
        to tell them apart, and the review badge is derived from that evidence.
        """
        qids = [q for q in (_coerce_uuid(x) for x in question_ids) if q is not None]
        if not qids:
            return {}
        async with self._session_factory() as session:
            return await fetch_servable_translations(session, qids, language, statuses)

    async def structure_fix_pending_ids(self, language: str) -> List[str]:
        """Ids of questions whose `language` translation awaits its
        question-structure rewrite — kept out of sessions in that language."""
        async with self._session_factory() as session:
            return await fetch_structure_fix_pending_ids(session, language)

    async def count(
        self,
        filters: Optional[Dict[str, Any]] = None,
        excluded_ids: Optional[List[str]] = None,
        servable_only: bool = False,
    ) -> int:
        """Count questions matching ``filters``.

        ``excluded_ids`` mirrors ``search``'s parameter of the same name, so a
        caller can ask "how many rows would a search with this history still
        return" in one COUNT instead of paging rows out.

        ``servable_only`` adds the two constraints ``search`` and its callers
        impose but that no filter key can express: a non-NULL ``embedding`` (a
        semantic search orders by cosine distance and skips embedding-less
        rows) and an unexpired ``expires_at`` (``QuestionRetriever`` drops
        ``is_expired()`` candidates in Python). Without them an availability
        count over-reports what can actually be served (#174 finding 1).
        """
        stmt = select(func.count()).select_from(questions_table)
        for clause in _build_where(filters or {}):
            stmt = stmt.where(clause)

        if excluded_ids:
            excluded_uuids = [_coerce_uuid(x) for x in excluded_ids]
            excluded_uuids = [u for u in excluded_uuids if u is not None]
            if excluded_uuids:
                stmt = stmt.where(~questions_table.c.id.in_(excluded_uuids))

        if servable_only:
            stmt = stmt.where(questions_table.c.embedding.is_not(None)).where(
                or_(
                    questions_table.c.expires_at.is_(None),
                    questions_table.c.expires_at > func.now(),
                )
            )

        async with self._session_factory() as session:
            result = await session.execute(stmt)
            return int(result.scalar_one())

    async def grouped_counts(
        self, columns: Sequence[str], filters: Optional[Dict[str, Any]] = None
    ) -> Dict[tuple, int]:
        """Unexpired rows matching ``filters``, counted per value of
        ``columns`` in one GROUP BY (#236 family topics: per band + topic)."""
        cols = [questions_table.c[name] for name in columns]
        stmt = select(*cols, func.count()).group_by(*cols)
        for clause in _build_where(filters or {}):
            stmt = stmt.where(clause)
        stmt = stmt.where(
            or_(
                questions_table.c.expires_at.is_(None),
                questions_table.c.expires_at > func.now(),
            )
        )
        async with self._session_factory() as session:
            rows = (await session.execute(stmt)).all()
        return {tuple(row[:-1]): int(row[-1]) for row in rows}

    async def fresh_public_entertainment(
        self, language: str, limit: int
    ) -> List[Dict[str, Any]]:
        """#223 — this week's fresh entertainment questions for the public site.

        Read-only. The row set is what the App Store app may serve (approved,
        no custom pack, unexpired, embedded, text) narrowed to the #195 fresh
        boost window, plus what a public page needs on top: an https source and
        a non-empty explanation. sk/cs show only native rows of that language;
        en also takes legacy NULL-language rows. Newest first.
        """
        t = questions_table
        if language == "en":
            lang_clause = or_(t.c.language == "en", t.c.language.is_(None))
        else:
            lang_clause = t.c.language == language
        stmt = (
            select(
                t.c.id,
                t.c.question,
                t.c.correct_answer,
                t.c.headline_answer,
                t.c.explanation,
                t.c.source_url,
                t.c.created_at,
            )
            .where(
                t.c.review_status == "approved",
                t.c.pack_id.is_(None),
                # #236: a question written for a child band is not an
                # ordinary public question.
                t.c.age_band.is_(None),
                or_(t.c.expires_at.is_(None), t.c.expires_at > func.now()),
                t.c.embedding.is_not(None),
                t.c.type == "text",
                t.c.category == "entertainment",
                t.c.boost_until > func.now(),
                lang_clause,
                t.c.source_url.like("https://%"),
                func.length(func.trim(func.coalesce(t.c.explanation, ""))) > 0,
            )
            .order_by(t.c.created_at.desc(), t.c.id)
            .limit(limit)
        )
        async with self._session_factory() as session:
            rows = (await session.execute(stmt)).all()
        return [
            {
                "id": str(r.id),
                "question": r.question,
                "correct_answer": r.correct_answer,
                "headline_answer": r.headline_answer,
                "explanation": r.explanation,
                "source_url": r.source_url,
                "created_at": r.created_at,
            }
            for r in rows
        ]

    async def pack_generation_status(self, pack_id: str) -> Optional[str]:
        """`question_packs.generation_status` for a custom pack, or None when
        the pack does not exist (#182). `generating` means the worker is still
        adding questions, so an empty pack retrieval is "wait", not "done"."""
        pid = _coerce_uuid(pack_id)
        if pid is None:
            return None
        stmt = text("SELECT generation_status FROM question_packs WHERE id = :pid")
        async with self._session_factory() as session:
            result = await session.execute(stmt, {"pid": pid})
            row = result.first()
        return None if row is None else str(row[0])

    async def get_all(self, limit: int = 1000) -> List[Question]:
        async with self._session_factory() as session:
            result = await session.execute(select(questions_table).limit(limit))
            return [_row_to_question(row) for row in result.mappings().all()]

    async def search(
        self,
        query_text: Optional[str] = None,
        filters: Optional[Dict[str, Any]] = None,
        n_results: int = 10,
        excluded_ids: Optional[List[str]] = None,
        category_balanced: bool = False,
        rng: Optional[random.Random] = None,
    ) -> List[Question]:
        """Semantic search via pgvector cosine distance (`<=>`).

        Falls back to a plain SELECT (no ordering) when ``query_text`` is
        None, mirroring the ChromaDB store's behaviour.

        ``category_balanced`` (#229 fix 3): ignore similarity and draw random
        rows with an equal share per category instead (``rng`` makes the draw
        reproducible). Rows still need a stored embedding and must be unexpired,
        so the diversity pick that follows never embeds on the spot.
        """
        if category_balanced:
            return await self._category_balanced(
                filters or {}, n_results, excluded_ids or [], rng or random
            )
        fetch_count = n_results + (len(excluded_ids) if excluded_ids else 0)
        # Embed before opening the session so the (possibly remote) embedding
        # call never holds a pooled connection — and await it (#151) so
        # concurrent retrievals overlap instead of queueing behind each other's
        # round trip.
        query_embedding = await self._embed(query_text) if query_text else None

        async with self._session_factory() as session:
            stmt = select(questions_table)
            for clause in _build_where(filters or {}):
                stmt = stmt.where(clause)

            if excluded_ids:
                excluded_uuids = [_coerce_uuid(x) for x in excluded_ids]
                excluded_uuids = [u for u in excluded_uuids if u is not None]
                if excluded_uuids:
                    stmt = stmt.where(~questions_table.c.id.in_(excluded_uuids))

            if query_embedding is not None:
                stmt = stmt.where(questions_table.c.embedding.is_not(None)).order_by(
                    questions_table.c.embedding.cosine_distance(query_embedding)
                )

            stmt = stmt.limit(fetch_count)
            result = await session.execute(stmt)
            return [_row_to_question(row) for row in result.mappings().all()][
                :n_results
            ]

    async def _category_balanced(
        self,
        filters: Dict[str, Any],
        n_results: int,
        excluded_ids: List[str],
        rng: Any,
    ) -> List[Question]:
        """Random rows, the same number per category (#229 fix 3).

        Query 1 reads only (id, category) of the eligible rows, so the draw is
        made in Python with the injectable ``rng``; query 2 loads the chosen
        rows in full. A category with fewer rows than its share gives all it
        has and the remainder is spread over the others.
        """
        t = questions_table
        eligible = [
            t.c.embedding.is_not(None),
            or_(t.c.expires_at.is_(None), t.c.expires_at > func.now()),
            *_build_where(filters),
        ]
        excluded_uuids = [u for u in (_coerce_uuid(x) for x in excluded_ids) if u]
        if excluded_uuids:
            eligible.append(~t.c.id.in_(excluded_uuids))
        stmt = select(t.c.id, t.c.category).where(*eligible)
        async with self._session_factory() as session:
            rows = (await session.execute(stmt)).all()
            by_category: Dict[Any, List[Any]] = {}
            for qid, category in rows:
                by_category.setdefault(category, []).append(qid)
            chosen = _even_share_draw(by_category, n_results, rng)
            if not chosen:
                return []
            # Eligibility is applied again: a row rejected or expired between the
            # two queries must not be served.
            result = await session.execute(
                select(t).where(t.c.id.in_(chosen), *eligible)
            )
            found = [_row_to_question(row) for row in result.mappings().all()]
        rng.shuffle(found)
        return found

    async def sample(
        self,
        filters: Optional[Dict[str, Any]] = None,
        n_results: int = 100,
        excluded_ids: Optional[List[str]] = None,
    ) -> List[Question]:
        """A uniformly random sample of rows matching ``filters`` (#205 daily
        challenge set). ``search`` without a query has no order, so it would
        always return the same first rows of the table."""
        async with self._session_factory() as session:
            stmt = select(questions_table)
            for clause in _build_where(filters or {}):
                stmt = stmt.where(clause)
            excluded_uuids = [
                u for u in (_coerce_uuid(x) for x in excluded_ids or []) if u
            ]
            if excluded_uuids:
                stmt = stmt.where(~questions_table.c.id.in_(excluded_uuids))
            stmt = stmt.order_by(func.random()).limit(n_results)
            result = await session.execute(stmt)
            return [_row_to_question(row) for row in result.mappings().all()]

    async def embed(self, text: str) -> List[float]:
        """The embedding ``find_duplicates`` compares with (#203 203.9: the
        pack-api keeps it in memory for its in-pack cosine check)."""
        return await self._embed(text)

    async def find_duplicates(
        self,
        question_text: str,
        threshold: float = 0.85,
        query_embedding: Optional[List[float]] = None,
        language: Optional[str] = None,
        live_only: bool = False,
        servable_to_non_english: bool = False,
    ) -> List[Tuple[Question, float]]:
        """Return stored questions whose cosine similarity to ``question_text``
        is ``>= threshold`` (a port of ``ChromaDBQuestionStore.find_duplicates``).

        ``language`` / ``live_only`` (#229 — vector search and duplicate check
        audit, fix 4) narrow the comparison *in SQL*, before the 10-nearest
        limit, so near rows of another language cannot crowd out the real
        same-language match: ``language`` keeps rows of that language only
        (NULL counts as ``en``, like ``count_answer_key``); ``live_only`` keeps
        the live corpus (``_LIVE_CORPUS_SQL``: no customer-pack rows, no
        archived/rejected). Both default off — the hot path and customer
        orders are byte-identical to before. ``servable_to_non_english`` (#229,
        fix 2) keeps only rows that are not language-dependent: the English
        questions the game can serve to a sk/cs player (the retriever
        machine-translates them at serve time).

        Mirrors ``search``'s ``cosine_distance`` ordering but also selects the
        distance so the similarity (``1 - distance``) can be recovered for the
        ``(Question, score)`` tuples ``DedupStage`` expects. Self-matches are
        **not** filtered here — the text-only signature carries no id — so a
        question already in the store is returned; ``DedupStage`` excludes the
        self-match by id, keeping a re-run idempotent. A caller that already
        holds ``embed(question_text)`` passes it as ``query_embedding`` so the
        text is not embedded twice.
        """
        if query_embedding is None:
            query_embedding = await self._embed(question_text)
        distance = questions_table.c.embedding.cosine_distance(query_embedding)
        async with self._session_factory() as session:
            stmt = select(questions_table, distance.label("distance")).where(
                questions_table.c.embedding.is_not(None)
            )
            if live_only:
                stmt = stmt.where(text(_LIVE_CORPUS_SQL))
            if language is not None:
                stmt = stmt.where(
                    text("COALESCE(language, 'en') = :dedup_language").bindparams(
                        dedup_language=language
                    )
                )
            if servable_to_non_english:
                stmt = stmt.where(text(_SERVABLE_TO_NON_ENGLISH_SQL))
            stmt = stmt.order_by(distance).limit(10)
            result = await session.execute(stmt)
            rows = result.mappings().all()

        duplicates: List[Tuple[Question, float]] = []
        for row in rows:
            similarity = 1.0 - float(row["distance"])
            if similarity >= threshold:
                duplicates.append((_row_to_question(row), similarity))
        return duplicates

    async def count_answer_key(
        self, language: str, category: str, answer_key: str
    ) -> int:
        """#170 D6 — live corpus rows sharing one normalized answer in a category.

        Scope: ``pack_id IS NULL`` (customer packs never count, locked 3),
        live review states only (gate F1 R2: approved + pending_review), and
        ``COALESCE(language, 'en')`` so legacy NULL-language rows are not lost
        (D2). Raw SQL on purpose: ``answer_key`` comes from migration
        a170c0e5d1b2 and is deliberately NOT part of ``questions_table`` —
        the hot-path ``search()`` selects that table wholesale and must keep
        working on a database that has not run the #170 migration. This
        method is only ever called with ANSWER_CAP on (corpus CLI runs).
        """
        stmt = text(
            "SELECT count(*) FROM questions "
            "WHERE pack_id IS NULL "
            "AND review_status IN ('approved', 'pending_review') "
            "AND COALESCE(language, 'en') = :language "
            "AND category = :category "
            "AND answer_key = :answer_key"
        )
        async with self._session_factory() as session:
            result = await session.execute(
                stmt,
                {"language": language, "category": category, "answer_key": answer_key},
            )
            return int(result.scalar_one())

    async def find_by_answer_key(
        self,
        language: str,
        answer_key: str,
        limit: int = 5,
        servable_to_non_english: bool = False,
    ) -> List[Question]:
        """#229 fix 2 — live corpus rows of one language whose normalized answer
        equals ``answer_key`` (the cross-language twin candidates of a native
        sk/cs question). Same scope and raw-SQL reasoning as
        ``count_answer_key``; corpus CLI runs only."""
        stmt = (
            select(questions_table)
            .where(text(_LIVE_CORPUS_SQL))
            .where(
                text(
                    "COALESCE(language, 'en') = :language AND answer_key = :answer_key"
                ).bindparams(language=language, answer_key=answer_key)
            )
            .limit(limit)
        )
        if servable_to_non_english:
            stmt = stmt.where(text(_SERVABLE_TO_NON_ENGLISH_SQL))
        async with self._session_factory() as session:
            result = await session.execute(stmt)
            return [_row_to_question(row) for row in result.mappings().all()]

    async def find_duplicates_qa(
        self,
        question_text: str,
        correct_answer: Any,
        possible_answers: Optional[Dict[str, str]] = None,
        threshold: float = DEFAULT_QA_COSINE_THRESHOLD,
        language: Optional[str] = None,
    ) -> List[Tuple[Question, float]]:
        """#170 D2 — live corpus rows whose question+answer embedding is ``>=
        threshold`` cosine-similar to this candidate's ``qa_text``.

        Differs from ``find_duplicates`` on purpose: the threshold is applied
        **in SQL** and ``LIMIT`` sits above that filter, so the result is the
        complete set of matches (bounded by ``QA_DUPLICATES_LIMIT``), not "the
        10 nearest, then filtered". The replay harness and Session K's diff
        need every pair, not just a yes/no. ``embedding_qa`` is deliberately
        not part of ``questions_table`` (see ``count_answer_key``), hence the
        free-standing typed column. Self-matches are not filtered here — the
        stage excludes them by id, like the question-only branch. ``language``
        (#229 — vector search and duplicate check audit, fix 4) keeps rows of
        that language only (NULL counts as ``en``).
        """
        query_embedding = await self._embed(
            qa_text(question_text, correct_answer, possible_answers)
        )
        qa_column = column("embedding_qa", Vector(EMBEDDING_DIM))
        distance = qa_column.cosine_distance(query_embedding)
        async with self._session_factory() as session:
            stmt = (
                select(questions_table, distance.label("distance"))
                .where(qa_column.is_not(None))
                .where(text(_LIVE_CORPUS_SQL))
                .where(distance <= 1.0 - threshold)
            )
            if language is not None:
                stmt = stmt.where(
                    text("COALESCE(language, 'en') = :dedup_language").bindparams(
                        dedup_language=language
                    )
                )
            stmt = stmt.order_by(distance).limit(QA_DUPLICATES_LIMIT)
            result = await session.execute(stmt)
            rows = result.mappings().all()
        return [(_row_to_question(row), 1.0 - float(row["distance"])) for row in rows]

    async def count_qa_backfill_gap(self) -> int:
        """#170 D2 — live corpus rows that have a question embedding but no
        ``embedding_qa`` yet. Non-zero means the QA branch would silently skip
        part of the corpus; ``DedupStage`` refuses to run in that state."""
        return await self._count_live_where(
            "embedding IS NOT NULL AND embedding_qa IS NULL"
        )

    async def count_missing_language(self) -> int:
        """#170 D2 — live corpus rows with ``language IS NULL`` (legacy rows
        the free ``--answer-key-only`` backfill pass sets to ``'en'``)."""
        return await self._count_live_where("language IS NULL")

    async def _count_live_where(self, predicate: str) -> int:
        stmt = text(
            f"SELECT count(*) FROM questions WHERE {_LIVE_CORPUS_SQL} AND {predicate}"
        )
        async with self._session_factory() as session:
            result = await session.execute(stmt)
            return int(result.scalar_one())

    # ── Internal helpers ───────────────────────────────────────────────

    async def _embed(self, text: str) -> List[float]:
        """Run the configured embedder, awaiting it when it is asynchronous."""
        result = self._embedder(text)
        if inspect.isawaitable(result):
            return await result
        return result

    async def _embedding_for(self, question: Question) -> Optional[List[float]]:
        if question.embedding is not None:
            return list(question.embedding)
        if not question.question:
            return None
        return await self._embed(question.question)


# ── Row ↔ Question seam ────────────────────────────────────────────────


def _coerce_uuid(value: Optional[str]) -> Optional[uuid.UUID]:
    if value is None:
        return None
    try:
        return uuid.UUID(value)
    except (ValueError, AttributeError, TypeError):
        return None


def _question_to_row_dict(
    q: Question, embedding: Optional[List[float]]
) -> Dict[str, Any]:
    qid = _coerce_uuid(q.id) or uuid.uuid4()
    return {
        "id": qid,
        "question": q.question,
        "type": q.type,
        "possible_answers": q.possible_answers,
        "correct_answer": q.correct_answer,
        "headline_answer": q.headline_answer,
        "alternative_answers": list(q.alternative_answers),
        "topic": q.topic,
        "category": q.category,
        "difficulty": q.difficulty,
        "tags": list(q.tags),
        "language_dependent": q.language_dependent,
        "age_appropriate": q.age_appropriate,
        "language": q.language,
        "pack_id": _coerce_uuid(q.pack_id),
        "source": q.source,
        "source_url": q.source_url,
        "source_excerpt": q.source_excerpt,
        "review_status": q.review_status,
        "embedding": embedding,
        "embedding_model": q.embedding_model
        or ("text-embedding-3-small" if embedding else None),
        "embedding_dim": q.embedding_dim or (len(embedding) if embedding else None),
        "usage_count": q.usage_count,
        "created_at": _ensure_utc(q.created_at) or datetime.now(timezone.utc),
        "expires_at": _ensure_utc(q.expires_at),
        "freshness_tag": q.freshness_tag,
        "boost_until": _ensure_utc(q.boost_until),
        "local_scope": q.local_scope,
        "age_band": q.age_band,
        "explanation": q.explanation,
        "media_url": q.media_url,
        "image_subtype": q.image_subtype,
        "provenance": (
            q.generation_metadata.model_dump(mode="json")
            if q.generation_metadata is not None
            else None
        ),
    }


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _row_to_question(row: Any) -> Question:
    embedding = row["embedding"]
    if embedding is not None:
        embedding = [float(x) for x in embedding]

    provenance = row.get("provenance") if hasattr(row, "get") else row["provenance"]
    generation_metadata = (
        GenerationProvenance.model_validate(provenance) if provenance else None
    )

    # `.get`, not `[...]`: legacy dict rows never carried the column.
    headline_answer = row.get("headline_answer") if hasattr(row, "get") else None

    return Question(
        id=str(row["id"]),
        question=row["question"],
        type=row["type"],
        possible_answers=row["possible_answers"],
        correct_answer=row["correct_answer"],
        headline_answer=headline_answer,
        alternative_answers=list(row["alternative_answers"] or []),
        topic=row["topic"],
        category=row["category"],
        difficulty=row["difficulty"],
        tags=list(row["tags"] or []),
        language_dependent=row["language_dependent"],
        age_appropriate=row["age_appropriate"],
        language=row["language"],
        pack_id=str(row["pack_id"]) if row["pack_id"] is not None else None,
        source=row["source"],
        source_url=row["source_url"],
        source_excerpt=row["source_excerpt"],
        review_status=row["review_status"],
        embedding=embedding,
        embedding_model=row["embedding_model"],
        embedding_dim=row["embedding_dim"],
        usage_count=row["usage_count"],
        created_at=row["created_at"],
        expires_at=row["expires_at"],
        freshness_tag=row["freshness_tag"],
        # `.get`, not `[...]`: legacy dict rows never carried the column (#195).
        boost_until=row.get("boost_until") if hasattr(row, "get") else None,
        local_scope=row.get("local_scope") if hasattr(row, "get") else None,
        age_band=row.get("age_band") if hasattr(row, "get") else None,
        explanation=row["explanation"],
        media_url=row["media_url"],
        image_subtype=row["image_subtype"],
        generation_metadata=generation_metadata,
    )
