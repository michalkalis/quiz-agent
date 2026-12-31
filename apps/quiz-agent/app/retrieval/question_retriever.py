"""RAG-based question retrieval with semantic search as PRIMARY mechanism.

Proper RAG Implementation:
- Builds rich semantic queries from session context
- Uses embeddings to find semantically relevant and diverse questions
- Leverages semantic similarity for topic matching and diversity
- Metadata filters are constraints, not primary selection criteria
"""

import asyncio
import logging
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any, Callable, List, Optional, Sequence, TypeVar
import random

logger = logging.getLogger(__name__)

from quiz_shared.languages import NATIVE_ONLY_LANGUAGES
from quiz_shared.models.question import EXTRA_CATEGORY_PREFIX, Question
from quiz_shared.models.session import QuizSession
from quiz_shared.database.pgvector_client import (
    NOT_PULLED_KEY,
    PgvectorQuestionStore,
)
from quiz_shared.utils.embeddings import generate_embedding_async, calculate_similarity

from ..config import get_settings
from ..emoji.library import SUBTYPE as EMOJI_SUBTYPE, picture_name
from ..sounds.library import clip_name

T = TypeVar("T")

# Founder 2026-12-25: about half of a mixed game is easy, hard stays a small share
# (was 40/45/15 since 2026-12-15): players leave over boring, hard facts.
MIXED_DIFFICULTY_WEIGHTS = {"easy": 0.50, "medium": 0.35, "hard": 0.15}

# #267: at most one sound question in every ten.
SOUND_BLOCK = 10
# #269: and at most one emoji puzzle.
EMOJI_BLOCK = 10

# #268.5: how many easy questions open a player's very first quiz.
FIRST_QUIZ_OPENING = 2


def _record_difficulty_fallback(
    requested: Optional[str],
    served: str,
    step: str,
    language: Optional[str],
    category: Any,
) -> None:
    """One greppable warning when a question is served at a difficulty other
    than the requested one (the player's result is unchanged)."""
    logger.warning(
        "difficulty_fallback requested=%s served=%s step=%s language=%s category=%s",
        requested,
        served,
        step,
        language,
        category,
    )


# #195 — fresh-question boost: a candidate whose `boost_until` is still in the
# future weighs this much in the final random pick (ordinary = 1). Applied ONLY
# at the final pick over the pool that retrieval already produced — boosted
# questions are never injected into the pool, which would push the effective
# boost far above 2×. Reads a column the row already carries: no extra LLM or
# DB round trip on the hot path.
BOOST_WEIGHT = 2.0
# #205: how many timely questions join the daily challenge candidates.
DAILY_TIMELY_SAMPLE = 30

# #232: pack rows never get approved, so these are the statuses that take one
# out of a pack (same rule as quiz-pack-api's pack copy, #225 pack_reuse.py).
PACK_DROPPED_STATUSES = ("rejected", "archived")

# #235: the next-question lookup embeds its query text to rank candidates by
# similarity. With the shared client's 30 s timeout and 2 retries a slow
# embeddings API held the next question for 90 s or more. One attempt, at most
# this long, then the question is picked without ranking. An embedding of a
# short query normally comes back well under a second, so 2 s only trips when
# the API is truly slow, and the whole lookup stays far inside the app's wait.
QUERY_EMBED_TIMEOUT_S = 2.0


class QueryEmbeddingUnavailable(Exception):
    """The query could not be embedded in time (slow or failed API)."""


# Query texts are few and repeat (topic + difficulty + language per lookup), so
# a text embedded once is remembered: the player never waits on the provider
# again for it. Bounded LRU so free-form texts (custom topics) cannot grow
# memory without limit. Only successful vectors are stored, never failures.
QUERY_EMBED_MODEL = "text-embedding-3-small"
QUERY_EMBED_CACHE_MAX = 4096
_query_embed_cache: "OrderedDict[tuple[str, str], List[float]]" = OrderedDict()


def clear_query_embed_cache() -> None:
    _query_embed_cache.clear()


async def embed_query(text: str) -> List[float]:
    """Embedder for the next-question lookup: one bounded attempt, no retries.

    Ranking is a nicety, the question is not: a retry here would only spend
    the time the player is waiting, so any failure goes to the unranked pick.
    A text seen before is answered from memory without calling the provider.
    """
    key = (QUERY_EMBED_MODEL, text)
    cached = _query_embed_cache.get(key)
    if cached is not None:
        _query_embed_cache.move_to_end(key)
        return cached
    try:
        vector = await asyncio.wait_for(
            generate_embedding_async(text, model=QUERY_EMBED_MODEL, max_retries=0),
            QUERY_EMBED_TIMEOUT_S,
        )
    except Exception as e:
        raise QueryEmbeddingUnavailable(
            str(e) or f"no embedding within {QUERY_EMBED_TIMEOUT_S:g} s"
        ) from e
    # Concurrent misses for one text may both call the provider; both store the
    # same complete vector, so the race is harmless.
    _query_embed_cache[key] = vector
    _query_embed_cache.move_to_end(key)
    while len(_query_embed_cache) > QUERY_EMBED_CACHE_MAX:
        _query_embed_cache.popitem(last=False)
    return vector


def pick_weight(q: Question, now: datetime) -> float:
    """`BOOST_WEIGHT` while `q.boost_until` is in the future, else 1."""
    until = q.boost_until
    if until is None:
        return 1.0
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    return BOOST_WEIGHT if until > now else 1.0


def weighted_pick(
    items: Sequence[T],
    key: Callable[[T], Question] = lambda x: x,
    rng: Any = random,
) -> T:
    """`random.choice`, but boosted questions weigh `BOOST_WEIGHT` (#195)."""
    now = datetime.now(timezone.utc)
    weights = [pick_weight(key(item), now) for item in items]
    return rng.choices(items, weights=weights, k=1)[0]


class QuestionRetriever:
    """Retrieves questions using proper RAG with semantic search."""

    def __init__(
        self,
        question_store: Optional[PgvectorQuestionStore] = None,
        rng: Optional[random.Random] = None,
    ):
        """Initialize question retriever.

        Args:
            question_store: **async** question store for read access. If
                omitted, defaults to a `PgvectorQuestionStore` constructed
                from `DATABASE_URL` (the canonical voice-quiz read path since
                #36 task 2.20 — ChromaDB is documented read-only).

        #151: this seam is async end to end. It used to hold a
        `SyncPgvectorStore`, whose single background loop serialized every
        retrieval in the process behind one blocking embedding round trip.
        """
        self._store = question_store or self._build_default_store()
        # #229 fix 3: the candidate draw and the picks are random; tests pass a
        # seeded Random to make them reproducible.
        self._rng = rng or random

    @staticmethod
    def _build_default_store() -> PgvectorQuestionStore:
        settings = get_settings()
        if not settings.database_url:
            raise RuntimeError(
                "QuestionRetriever default requires DATABASE_URL. Pass an "
                "explicit question_store=... or set DATABASE_URL so the "
                "PgvectorQuestionStore can connect."
            )
        return PgvectorQuestionStore(
            database_url=settings.database_url, embedder=embed_query
        )

    async def get(self, question_id: str) -> Optional[Question]:
        """Look up a single question by ID.

        Application-layer callers must go through the retriever rather than
        reaching into the underlying store, so this seam stays the single
        place to add caching, telemetry, or fallbacks later.
        """
        return await self._store.get(question_id)

    async def fresh_public_entertainment(self, language: str, limit: int) -> list[dict]:
        """#223 — fresh entertainment rows for the public website (read-only)."""
        return await self._store.fresh_public_entertainment(language, limit)

    async def count(self, filters: Optional[dict] = None) -> int:
        """Count questions, optionally filtered by metadata."""
        return await self._store.count(filters=filters)

    async def pack_is_generating(self, pack_id: Optional[str]) -> bool:
        """#182: True while the pack worker is still adding questions to
        ``pack_id`` — an empty pack retrieval then means "not yet", not "no
        more". False for no pack, an unknown pack, or a store without pack
        state (test doubles)."""
        if not pack_id:
            return False
        probe = getattr(self._store, "pack_generation_status", None)
        if probe is None:
            return False
        return await probe(pack_id) == "generating"

    async def get_translations(
        self,
        question_ids: List[str],
        language: str,
        statuses: Sequence[str] = ("approved",),
    ) -> dict:
        """Stored translations for these questions, keyed by question id (#176).

        Here rather than on a new DI seam for two reasons: this class is already
        the single application-layer door to the store (see ``get``), and it is
        the only one holding the **async** store — `app.state.question_store` is
        the bridged sync facade, and awaiting one blocking lookup per served
        question on the hot path is exactly the regression #151 removed.
        """
        return await self._store.get_translations(question_ids, language, statuses)

    async def _structure_fix_pending(self, session: QuizSession) -> List[str]:
        """Questions whose translation into the session language still copies
        the English word order (founder 2026-09-25: out of the beta until the
        question sentence is rewritten, see ``question_structure_fix.py``).

        English and custom-pack sessions are untouched: English is the source,
        and a pack is generated in its own language. A failed lookup degrades to
        serving those questions (the pre-fix behaviour), never to an empty quiz.
        """
        if session.pack_id or not session.language or session.language == "en":
            return []
        probe = getattr(self._store, "structure_fix_pending_ids", None)
        if probe is None:
            return []
        try:
            return list(await probe(session.language))
        except Exception as e:
            logger.warning(
                "structure-fix lookup failed for %s: %s", session.language, e
            )
            return []

    async def count_available(
        self,
        session: QuizSession,
        client_excluded_ids: Optional[List[str]] = None,
        extra_filters: Optional[dict] = None,
        requested_count: int = 1,
    ) -> int:
        """Unseen questions left, with the server's memory (#256) as a soft
        preference: when it leaves fewer than ``requested_count``, count again
        by the phone's list alone and report the larger number (one extra
        query, only then)."""
        count = await self._count_available(
            session, client_excluded_ids, extra_filters, True
        )
        if session.server_excluded_ids and count < requested_count:
            count = max(
                count,
                await self._count_available(
                    session, client_excluded_ids, extra_filters, False
                ),
            )
        return count

    async def _count_available(
        self,
        session: QuizSession,
        client_excluded_ids: Optional[List[str]],
        extra_filters: Optional[dict],
        use_server: bool,
    ) -> int:
        """How many unseen questions this session could still be served.

        The number is only useful if it is the number `get_next_question` can
        actually deliver, so it is built from the SAME `_build_metadata_filters`
        the serve path uses — never a hand-rolled copy that can drift from the
        category / language / review-status / pack_id constraints.

        Difficulty is dropped on purpose: `_fallback_retrieval` step 3 relaxes
        exactly that key before giving up, so a question of another difficulty
        IS served rather than ending the quiz. Counting with difficulty pinned
        would under-report and stop a quiz that could have continued.

        ``extra_filters`` narrows the count further (e.g. a ``boost_until``
        window, #199). It may only ADD keys: overriding a serve constraint
        would make the count disagree with what the serve path delivers, so a
        clash raises instead of silently winning.
        """
        filters = self._build_metadata_filters(
            session.current_difficulty, session, exclude_pulled=True
        )
        filters.pop("difficulty", None)
        if extra_filters:
            clash = sorted(set(extra_filters) & set(filters))
            if clash:
                raise ValueError(
                    f"extra_filters would override serve constraints: {clash}"
                )
            filters.update(extra_filters)

        excluded_ids = list(
            set(
                list(client_excluded_ids or [])
                + session.asked_question_ids
                + session.client_excluded_ids
                + (session.server_excluded_ids if use_server else [])
                + await self._structure_fix_pending(session)
            )
        )
        return await self._store.count(
            filters=filters,
            excluded_ids=excluded_ids,
            servable_only=True,
        )

    async def get_next_question(
        self,
        session: QuizSession,
        n_candidates: int = 50,  # Fetch more for better semantic selection
        client_excluded_ids: Optional[List[str]] = None,
    ) -> Optional[Question]:
        """The server's memory of served questions (#256) is a soft
        preference: if it leaves nothing to serve, select again by the phone's
        list alone, exactly as before the server remembered anything."""
        question = await self._next_question(
            session, n_candidates, client_excluded_ids, True
        )
        if question is None and session.server_excluded_ids:
            question = await self._next_question(
                session, n_candidates, client_excluded_ids, False
            )
        return question

    async def _next_question(
        self,
        session: QuizSession,
        n_candidates: int,
        client_excluded_ids: Optional[List[str]],
        use_server: bool,
    ) -> Optional[Question]:
        """Get next question using RAG-first approach.

        Proper RAG: Semantic search is PRIMARY, metadata are constraints.

        Args:
            session: Current quiz session
            n_candidates: Number of candidates to retrieve (higher = better diversity)
            client_excluded_ids: Question IDs excluded by client (cross-session history)

        Returns:
            Selected question or None if no matches

        Example:
            >>> retriever = QuestionRetriever()
            >>> question = retriever.get_next_question(session)
        """
        # #205: a daily-challenge session plays its persisted set, in order and
        # the same for everyone — the player's own history never thins it.
        if session.fixed_question_ids:
            return await self._next_fixed_question(session)

        # Step 1: Build rich semantic query from session context.
        # A custom pack is a closed set with nothing to rank, and its rows are
        # persisted WITHOUT an embedding (quiz-pack-api PersistStage), while a
        # query text makes the store order by cosine distance and skip
        # embedding-less rows — so a pack session queries without one, or it
        # would see none of its own questions (prod incident 2026-10-10).
        semantic_query = (
            None if session.pack_id else self._build_semantic_query(session)
        )
        logger.debug("Semantic query: '%s'", semantic_query)

        # Step 2: Determine difficulty (handle "random")
        question_difficulty = self._determine_difficulty(session)

        # Step 3: Build metadata filters (as CONSTRAINTS, not primary selection)
        # The fallback strategies reuse this dict, so they leave pulled
        # questions out too (#255 255.4).
        filters = self._build_metadata_filters(
            question_difficulty, session, exclude_pulled=True
        )

        # Step 4: Merge session-scoped and client-side exclusions
        session_excluded = session.asked_question_ids
        client_excluded = list(client_excluded_ids or []) + session.client_excluded_ids
        if use_server:
            client_excluded += session.server_excluded_ids
        all_excluded_ids = list(
            set(
                session_excluded
                + client_excluded
                + await self._structure_fix_pending(session)
            )
        )

        if opening := await self._opening_question(session, all_excluded_ids):
            return opening
        if sound := await self._sound_question(session, all_excluded_ids):
            return sound
        if puzzle := await self._emoji_question(session, all_excluded_ids):
            return puzzle

        logger.debug(
            "Excluding %d questions total (session: %d, client: %d)",
            len(all_excluded_ids),
            len(session_excluded),
            len(client_excluded),
        )

        try:
            # Step 5: Retrieve candidates using semantic search (PRIMARY mechanism)
            candidates = await self._retrieve_candidates_semantic(
                semantic_query=semantic_query,
                filters=filters,
                n_candidates=n_candidates,
                excluded_ids=all_excluded_ids,
                category_balanced=not session.pack_id,
            )

            # Filter out expired questions
            candidates = [c for c in candidates if not c.is_expired()]

            if not candidates:
                logger.debug(
                    "No candidates from semantic search, trying fallback strategies"
                )
                candidates = await self._fallback_retrieval(
                    session,
                    question_difficulty,
                    n_candidates,
                    all_excluded_ids,
                    filters,
                    category_balanced=not session.pack_id,
                )
                # Filter out expired questions from fallback results too
                candidates = [c for c in candidates if not c.is_expired()]
        except QueryEmbeddingUnavailable as e:
            # #235: a slow embeddings API costs the ranking, not the question.
            logger.warning(
                "Next question picked without similarity ranking "
                "(query embedding unavailable): %s",
                e,
            )
            candidates = await self._unranked_candidates(
                filters, n_candidates, all_excluded_ids, session.language
            )

        if not candidates:
            return await self._handle_no_candidates(session, question_difficulty)

        # Step 5: Select best question using semantic diversity scoring
        selected = await self._select_with_semantic_diversity(candidates, session)

        return selected

    async def _opening_question(
        self, session: QuizSession, excluded_ids: List[str]
    ) -> Optional[Question]:
        """An easy question of any type for the start of a player's very first
        quiz, or None (#268.5, founder 2026-12-29: not only ones with options).

        New = neither the phone nor the server remembers a question (in a game
        together: for none of the players). A chosen difficulty is respected.
        With nothing fitting, the normal selection takes over.
        """
        if (
            len(session.asked_question_ids) >= FIRST_QUIZ_OPENING
            or session.client_excluded_ids
            or session.server_excluded_ids
            or session.current_difficulty != "random"
            or session.pack_id
            or session.age_band
        ):
            return None
        filters = self._build_metadata_filters("easy", session, exclude_pulled=True)
        rows = await self._retrieve_candidates_semantic(
            None, filters, 50, excluded_ids, category_balanced=True
        )
        return await self._select_with_semantic_diversity(
            [q for q in rows if not q.is_expired()], session
        )

    async def _sound_question(
        self, session: QuizSession, excluded_ids: List[str]
    ) -> Optional[Question]:
        """A sound question for this place in the mixed quiz, or None (#267).

        Drawn on its own, because a few clips among thousands of questions
        would never come up, and every other path keeps its type filter and so
        never serves one. Founder 2026-12-26: only in the mixed quiz and at
        most one in ten. Each block of ten gets one at a random place, never
        its first (no opening with a sound, no two in a row), so a five
        question quiz has one in 4 of 9 games.
        """
        if not session.include_sounds or (
            session.pack_id or session.age_band or session.preferred_categories
        ):
            return None
        place = len(session.asked_question_ids) % SOUND_BLOCK
        if place == 0 or self._rng.random() >= 1 / (SOUND_BLOCK - place):
            return None
        if any(
            q.type == "audio" for q in await self._get_recent_questions(session, place)
        ):
            return None
        filters = self._build_metadata_filters(
            session.current_difficulty, session, exclude_pulled=True
        )
        filters["type"] = "audio"
        if session.current_difficulty == "random":
            del filters["difficulty"]
        rows = await self._store.sample(
            filters=filters, n_results=5, excluded_ids=excluded_ids
        )
        return next(
            (q for q in rows if clip_name(q.media_url) and not q.is_expired()), None
        )

    async def _emoji_question(
        self, session: QuizSession, excluded_ids: List[str]
    ) -> Optional[Question]:
        """An emoji puzzle for this place in the mixed quiz, or None (#269).

        Drawn on its own for the same reasons as a sound: one at a random
        place in each block of ten, never its first. Puzzles are written in
        one language and never translated, so only the session's own language
        fits (the wordplay of "komár, somár" exists in Slovak alone).
        """
        if not session.include_emoji or (
            session.pack_id or session.age_band or session.preferred_categories
        ):
            return None
        place = len(session.asked_question_ids) % EMOJI_BLOCK
        if place == 0 or self._rng.random() >= 1 / (EMOJI_BLOCK - place):
            return None
        if any(
            q.image_subtype == EMOJI_SUBTYPE
            for q in await self._get_recent_questions(session, place)
        ):
            return None
        filters = self._build_metadata_filters(
            session.current_difficulty, session, exclude_pulled=True
        )
        filters.pop("$or", None)
        filters.pop("language_dependent", None)
        filters |= {
            "language": session.language,
            "type": "image",
            "image_subtype": EMOJI_SUBTYPE,
        }
        if session.current_difficulty == "random":
            del filters["difficulty"]
        rows = await self._store.sample(
            filters=filters, n_results=5, excluded_ids=excluded_ids
        )
        return next(
            (q for q in rows if picture_name(q.media_url) and not q.is_expired()), None
        )

    def _build_semantic_query(self, session: QuizSession) -> str:
        """Build rich semantic query from session context.

        This is the key to proper RAG: construct meaningful semantic queries
        that describe what we're looking for, not just keyword matching.

        Args:
            session: Current quiz session

        Returns:
            Rich semantic query string

        Example:
            "interesting science question about physics, avoiding biology and chemistry topics"
        """
        query_parts = []

        # Add difficulty descriptor (semantic, not just filter)
        difficulty_descriptors = {
            "easy": "accessible and straightforward",
            "medium": "moderately challenging",
            "hard": "advanced and complex",
            "random": "engaging",  # Generic for random
        }
        diff_descriptor = difficulty_descriptors.get(
            session.current_difficulty, "interesting"
        )
        query_parts.append(diff_descriptor)

        # Add topic preferences (semantic matching)
        if session.preferred_topics:
            topics_str = ", ".join(session.preferred_topics)
            query_parts.append(f"question about {topics_str}")
        else:
            query_parts.append("question")

        # Add diversity hint based on recent topics
        if session.current_topic:
            query_parts.append(f"different from {session.current_topic}")

        # Add exclusions semantically (find topics distant from these)
        if session.disliked_topics:
            disliked_str = " and ".join(session.disliked_topics)
            query_parts.append(f"avoiding {disliked_str}")

        # Construct final query
        semantic_query = " ".join(query_parts)
        return semantic_query

    def _determine_difficulty(self, session: QuizSession) -> str:
        """Determine difficulty for this question.

        Args:
            session: Current quiz session

        Returns:
            Difficulty level (easy/medium/hard)
        """
        question_difficulty = session.current_difficulty
        if question_difficulty == "random":
            question_difficulty = random.choices(
                list(MIXED_DIFFICULTY_WEIGHTS),
                weights=list(MIXED_DIFFICULTY_WEIGHTS.values()),
            )[0]
            logger.debug("Selected random difficulty: %s", question_difficulty)
        return question_difficulty

    async def _next_fixed_question(self, session: QuizSession) -> Optional[Question]:
        """The first question of ``fixed_question_ids`` not asked yet. A row that
        has since disappeared is skipped rather than ending the round.

        #232: a shared-quiz list was built from someone else's session, so each
        row is re-checked against THIS session's serving filters (its build's
        review statuses, images, language, rows rejected since). Only the daily
        challenge's own set — pre-filtered for every player — reads rows as is.
        """
        recheck = bool(session.shared_quiz_id) and not session.daily_challenge_date
        for question_id in session.fixed_question_ids:
            if question_id in session.asked_question_ids:
                continue
            question = await (
                self.shared_question(session, question_id)
                if recheck
                else self._store.get(question_id)
            )
            if question is not None:
                return question
            logger.warning(
                "Fixed-list question %s is gone or not servable", question_id
            )
        return None

    async def shared_question(
        self, session: QuizSession, question_id: str
    ) -> Optional[Question]:
        """``question_id`` if this session's own serving filters allow it (#232).

        The same filter dict a normal question of this session would pass
        (difficulty aside: a shared list mixes them), narrowed to the one row.
        A pack session additionally drops rows rejected or archived since —
        pack rows carry no approval, so the review gate cannot do it.
        """
        filters = self._build_metadata_filters("random", session)
        filters.pop("difficulty", None)
        filters["id"] = question_id
        rows = await self._store.search(query_text=None, filters=filters, n_results=1)
        question = rows[0] if rows else None
        if question is None or question.is_expired():
            return None
        if session.pack_id and question.review_status in PACK_DROPPED_STATUSES:
            return None
        if question_id in await self._structure_fix_pending(session):
            return None
        return question

    async def pack_question_ids(self, pack_id: str, limit: int = 500) -> List[str]:
        """A pack's playable questions in creation order (#232 share a finished
        pack): the same rule as copying a pack for another owner (#225) —
        neither rejected nor archived, not expired."""
        rows = await self._store.search(
            query_text=None, filters={"pack_id": pack_id}, n_results=limit
        )
        rows = [
            q
            for q in rows
            if q.review_status not in PACK_DROPPED_STATUSES and not q.is_expired()
        ]
        rows.sort(key=lambda q: (q.created_at, q.id))
        return [q.id for q in rows]

    async def pack_status(self, pack_id: Optional[str]) -> Optional[str]:
        """``question_packs.generation_status`` (#232: only a ``complete`` pack
        may be shared or played together). None = no such pack or no state."""
        probe = getattr(self._store, "pack_generation_status", None)
        if not pack_id or probe is None:
            return None
        return await probe(pack_id)

    async def daily_candidates(self, language: str, n: int = 300) -> List[Question]:
        """Random approved questions a daily challenge in ``language`` may use
        (#205), each servable to EVERY player of that language the same way.

        Same language predicate as a normal session, but never pending_review
        (one set for App Store and TestFlight alike), no images, no packs, and
        in sk/cs an English row only with a stored approved translation — a
        serve-time translation would word the question differently per player.
        """
        session = QuizSession(session_id="daily-challenge", language=language)
        filters = self._build_metadata_filters("random", session, exclude_pulled=True)
        filters.pop("difficulty")
        fix_pending = await self._structure_fix_pending(session)
        rows = await self._store.sample(
            filters=filters, n_results=n, excluded_ids=fix_pending
        )
        # Timely questions are a handful among thousands, so a random sample
        # almost never holds one: fetch them on their own for the set's timely
        # place (`pick_daily_set`). A permanent boost (9999-01-01) is not timely.
        timely = await self._store.sample(
            filters={
                **filters,
                "boost_until": {
                    "$gt": datetime.now(timezone.utc),
                    "$lt": datetime(9000, 1, 1, tzinfo=timezone.utc),
                },
            },
            n_results=DAILY_TIMELY_SAMPLE,
            excluded_ids=fix_pending + [q.id for q in rows],
        )
        rows = [q for q in rows + timely if not q.is_expired()]
        if language == "en":
            return rows
        english = [q.id for q in rows if q.language != language]
        translated = await self.get_translations(english, language) if english else {}
        return [q for q in rows if q.language == language or q.id in translated]

    def _band_filters(self, session: QuizSession) -> dict:
        """#236 family round pool: the session's own serving filters (band,
        topic, build channel's review statuses, no packs, no images), any
        difficulty, and the session's language ONLY. Band questions are never
        translated at play time: the child checks (word and number limits,
        the kids judge) ran on the text in the language it was written in."""
        filters = self._build_metadata_filters("random", session, exclude_pulled=True)
        filters.pop("difficulty")
        filters.pop("$or", None)
        filters.pop("language_dependent", None)
        filters["language"] = session.language
        return filters

    async def band_pool_ids(self, session: QuizSession, limit: int = 2000) -> List[str]:
        """Every playable question of a family session's band + topic (#236)."""
        rows = await self._store.search(
            query_text=None, filters=self._band_filters(session), n_results=limit
        )
        return [q.id for q in rows if not q.is_expired()]

    async def band_topic_counts(
        self, language: str, build_channel: Optional[str]
    ) -> dict:
        """Playable band questions per ``(age_band, category)`` in one query,
        under the same filters ``band_pool_ids`` plays from (#236 topics)."""
        template = QuizSession(
            session_id="family-topics",
            language=language,
            build_channel=build_channel,
            age_band="kids_4_6",
        )
        filters = self._band_filters(template)
        filters["age_band"] = {"$ne": None}
        return await self._store.grouped_counts(("age_band", "category"), filters)

    async def extra_category_counts(
        self, language: str, build_channel: Optional[str], keys: Sequence[str]
    ) -> dict:
        """Playable questions per ``(category,)`` for the #242 extra keys, under
        the filters a session asking for them plays from (language only, as
        ``band_topic_counts``)."""
        template = QuizSession(
            session_id="extra-categories",
            language=language,
            build_channel=build_channel,
            preferred_categories=list(keys),
        )
        return await self._store.grouped_counts(
            ("category",), self._band_filters(template)
        )

    @staticmethod
    def _image_types(session: QuizSession) -> list[str]:
        """Image type is served only when the session opted in (#68, default off)."""
        return ["image"] if session.include_images else []

    def _build_metadata_filters(
        self, difficulty: str, session: QuizSession, exclude_pulled: bool = False
    ) -> dict:
        """Build metadata filters as CONSTRAINTS (not primary selection).

        Args:
            difficulty: Difficulty level
            session: Current quiz session
            exclude_pulled: leave out questions pulled after player reports
                (#255 255.4). Only paths that DRAW new questions pass True;
                ``shared_question`` (a shared quiz's fixed list) must not, or
                a friend would lose a question the sender played. A pack
                session ignores it: the pack is the set the player paid for.

        Returns:
            Metadata filters dict
        """
        allowed_types = ["text", "text_multichoice"] + self._image_types(session)

        # #95 custom-pack session: the pack IS the curated set the user ordered
        # and paid for, so pack_id scoping replaces the global constraints. We
        # drop difficulty / review_status / category: a pack is a fixed bundle
        # in its ordered language, and its questions stay `pending_review` (they
        # are never promoted into the shared corpus), so requiring "approved"
        # here would serve zero. The image-safety opt-out (type) is kept — no
        # visual prompts at the wheel unless opted in. #128's language_dependent
        # guard is NOT: a pack session always runs in the pack's own language
        # (#192, set at session creation), so a pack question is never
        # translated and its wordplay is exactly what its language allows.
        if session.pack_id:
            return {
                "pack_id": session.pack_id,
                "type": {"$in": allowed_types},
            }

        # TestFlight/dev installs also see pending_review questions so the
        # founder can field-test fresh corpus before approving it; App Store
        # clients (build_channel None) stay approved-only (founder, 2026-08-28).
        allowed_statuses = (
            {"$in": ["approved", "pending_review"]}
            if session.build_channel == "testflight"
            else "approved"
        )
        filters = {
            "difficulty": difficulty,
            "type": {"$in": allowed_types},
            "review_status": allowed_statuses,
            # A normal quiz never serves custom-pack questions — those are private,
            # user-scoped paid content. pack_id IS NULL keeps the shared free quiz
            # to the curated global corpus (#95).
            "pack_id": None,
            # #236: a question written for a child age band is served ONLY to
            # a session that asks for exactly that band; every other session
            # (None) gets NULL-band rows only. Packs never reach this branch,
            # so a child-band pack still plays in full above.
            "age_band": session.age_band,
        }

        # Native sk/cs corpus (founder 2026-10-08): a native row is written for
        # its own country and has no English original, so it is served ONLY to
        # sessions in its language. English/legacy rows (language 'en' or NULL)
        # still reach every session — minus language-dependent ones (#128) in a
        # non-English session, whose English wordplay breaks in translation. A
        # native row's wordplay is in its own language, so that guard skips it.
        english_rows = {"language": {"$in_or_null": ["en"]}}
        if session.language in NATIVE_ONLY_LANGUAGES:
            # #231: no English row, translated or not. Stored approved
            # translations are not offered here either: the filter dict has no
            # cheap, exact way to say "has one" (the serve path reads the
            # translation table, `approved_languages` is only a derived index),
            # and a mismatch would fall through to a live machine translation.
            filters["language"] = session.language
        elif session.language and session.language != "en":
            english_rows["language_dependent"] = False
            filters["$or"] = [english_rows, {"language": session.language}]
        else:
            filters.update(english_rows)

        # #269: an emoji puzzle is stored as an image, but only its own draw
        # (`_emoji_question`, which overrides this key) may serve it: that is
        # where the switch, the one in ten and the "mixed quiz only" live.
        if session.include_images:
            filters["image_subtype"] = {"$not_prefix_or_null": EMOJI_SUBTYPE}

        # #206: a player who switched local questions off gets only universal
        # rows. Unlabelled rows are NULL too, so a classifier miss never hides
        # a question from anyone.
        if session.skip_local_questions:
            filters["local_scope"] = None

        # Add category filter if specified
        if session.preferred_categories:
            filters["category"] = {"$in": session.preferred_categories}
        else:
            # #242: "all categories" never includes an extra (rotating)
            # category, so old builds, the daily challenge, shared quizzes and
            # the availability count stay on the permanent corpus. NULL
            # categories still pass.
            filters["category"] = {"$not_prefix_or_null": EXTRA_CATEGORY_PREFIX}

        if exclude_pulled:
            filters[NOT_PULLED_KEY] = True

        return filters

    async def _retrieve_candidates_semantic(
        self,
        semantic_query: Optional[str],
        filters: dict,
        n_candidates: int,
        excluded_ids: List[str],
        category_balanced: bool = False,
    ) -> List[Question]:
        """Retrieve candidates using semantic search as PRIMARY mechanism.

        ``category_balanced`` (#229 fix 3, general pool only): no similarity to
        a fixed sentence; a random draw with equal weight per category, so a
        new player does not start from the same ~50 questions and the category
        mix does not depend on the pool's skew.

        Args:
            semantic_query: Rich semantic query
            filters: Metadata constraints
            n_candidates: Number of candidates
            excluded_ids: IDs to exclude

        Returns:
            List of candidate questions
        """
        # ALWAYS use semantic search (RAG-first approach)
        extra = (
            {"category_balanced": True, "rng": self._rng} if category_balanced else {}
        )
        candidates = await self._store.search(
            query_text=None if category_balanced else semantic_query,
            filters=filters,
            n_results=n_candidates,
            excluded_ids=excluded_ids,
            **extra,
        )

        logger.debug("Retrieved %d candidates via semantic search", len(candidates))
        return candidates

    async def _fallback_retrieval(
        self,
        session: QuizSession,
        question_difficulty: str,
        n_candidates: int,
        excluded_ids: List[str],
        filters: dict,
        category_balanced: bool = False,
    ) -> List[Question]:
        """Fallback retrieval strategies when primary semantic search fails.

        Every fallback is the PRIMARY filter dict with only the one key it means
        to relax changed. Rebuilding the constraints from scratch is what silently
        dropped the category selection (a "Kids" session served an adults
        question, so the picker degraded to a no-op) and the ``pack_id IS NULL``
        guard — with a small approved corpus, primary-empty is routine.

        Args:
            session: Current quiz session
            question_difficulty: Difficulty level
            n_candidates: Number of candidates
            excluded_ids: Question IDs to exclude (merged session + client)
            filters: The metadata filters the primary search used

        Returns:
            List of candidate questions
        """

        # #95: a custom-pack session is a closed set — never fall back to the
        # global library (that would leak shared-corpus questions into a pack and
        # bypass quota on them). When the pack's questions are exhausted the
        # primary search returns empty; returning empty here ends the quiz cleanly.
        if session.pack_id:
            return []

        # #229 fix 3: after a balanced primary draw, fallback 1 (same filters)
        # could only return what the draw rejected, and the other steps must not
        # fall back to the fixed-sentence order, so they draw balanced as well.
        simple_query = "quiz question"
        balanced = (
            {"category_balanced": True, "rng": self._rng} if category_balanced else {}
        )

        # Fallback 1: Simpler semantic query, same constraints
        if not category_balanced:
            logger.debug("Fallback 1 - Simpler semantic query")
            candidates = await self._store.search(
                query_text=simple_query,
                filters=dict(filters),
                n_results=n_candidates,
                excluded_ids=excluded_ids,
            )
            if candidates:
                return candidates

        # Fallback 2: Try other difficulty levels with semantic search
        logger.debug("Fallback 2 - Other difficulties with semantic search")
        difficulty_fallback = ["easy", "medium", "hard"]
        if question_difficulty in difficulty_fallback:
            difficulty_fallback.remove(question_difficulty)

        for fallback_difficulty in difficulty_fallback:
            candidates = await self._store.search(
                query_text=None if category_balanced else simple_query,
                filters={**filters, "difficulty": fallback_difficulty},
                n_results=n_candidates,
                excluded_ids=excluded_ids,
                **balanced,
            )
            if candidates:
                logger.debug(
                    "Found %d candidates with difficulty %s",
                    len(candidates),
                    fallback_difficulty,
                )
                _record_difficulty_fallback(
                    question_difficulty,
                    fallback_difficulty,
                    "other_difficulty",
                    session.language,
                    filters.get("category"),
                )
                return candidates

        # Fallback 3: Drop the difficulty constraint, keep everything else
        logger.debug("Fallback 3 - Minimal constraints")
        candidates = await self._store.search(
            query_text=None if category_balanced else "question",
            filters={k: v for k, v in filters.items() if k != "difficulty"},
            n_results=n_candidates,
            excluded_ids=excluded_ids,
            **balanced,
        )
        if candidates:
            _record_difficulty_fallback(
                question_difficulty,
                "any",
                "difficulty_dropped",
                session.language,
                filters.get("category"),
            )

        return candidates

    async def _unranked_candidates(
        self,
        filters: dict,
        n_candidates: int,
        excluded_ids: List[str],
        language: Optional[str] = None,
    ) -> List[Question]:
        """Candidates without a query embedding (#235): the store's random
        sample (the daily challenge's draw) under the SAME filters and
        exclusions, then without difficulty, as ``_fallback_retrieval``'s last
        step does. Rows a ranked search could not return stay out: expired ones
        and ones without a stored embedding (the diversity pick that follows
        would otherwise embed them on the spot)."""
        for constraints in (
            filters,
            {k: v for k, v in filters.items() if k != "difficulty"},
        ):
            rows = await self._store.sample(
                filters=constraints,
                n_results=n_candidates,
                excluded_ids=excluded_ids,
            )
            rows = [q for q in rows if q.embedding is not None and not q.is_expired()]
            if rows:
                if "difficulty" in filters and "difficulty" not in constraints:
                    _record_difficulty_fallback(
                        filters["difficulty"],
                        "any",
                        "unranked_difficulty_dropped",
                        language,
                        filters.get("category"),
                    )
                return rows
        return []

    async def _handle_no_candidates(
        self, session: QuizSession, question_difficulty: str
    ) -> None:
        """Handle case when no candidates found.

        Args:
            session: Current quiz session
            question_difficulty: Difficulty level

        Returns:
            None
        """
        total_count = await self._store.count()
        if total_count == 0:
            logger.error("Database is empty. No questions found.")
        else:
            logger.error(
                "No questions available. Database has %d questions (asked: %d, difficulty: %s)",
                total_count,
                len(session.asked_question_ids),
                question_difficulty,
            )
        return None

    async def _apply_image_cap(
        self,
        candidates: List[Question],
        session: QuizSession,
    ) -> List[Question]:
        """Filter candidates to enforce image question limits.

        Rules:
        - Max image questions per session: min(3, max_questions // 4)
        - Never two image questions in a row
        """
        max_questions = (
            session.max_questions if hasattr(session, "max_questions") else 10
        )
        image_cap = min(3, max_questions // 4)

        # Count image questions already asked
        recent_questions = await self._get_recent_questions(
            session, limit=len(session.asked_question_ids)
        )
        image_count = sum(1 for q in recent_questions if q.type == "image")
        last_was_image = bool(recent_questions and recent_questions[-1].type == "image")

        if image_count >= image_cap or last_was_image:
            # Remove image candidates
            text_only = [c for c in candidates if c.type != "image"]
            return text_only if text_only else candidates

        return candidates

    async def _select_with_semantic_diversity(
        self, candidates: List[Question], session: QuizSession
    ) -> Question:
        """Select question using semantic diversity scoring.

        Proper RAG: Use embeddings to measure semantic distance from recent questions.
        Prefer questions that are semantically diverse from what was recently asked.

        Args:
            candidates: Candidate questions
            session: Current session

        Returns:
            Selected question
        """
        if not candidates:
            return None

        # Apply image question cap
        candidates = await self._apply_image_cap(candidates, session)

        # If no questions asked yet, just pick randomly
        if not session.asked_question_ids:
            return weighted_pick(candidates, rng=self._rng)

        # Pack rows carry no embedding (see get_next_question), and embedding
        # every candidate on the fly would put one OpenAI call per pack
        # question on the hot path — topic diversity is enough for ≤ 50 rows.
        if session.pack_id:
            return self._select_diverse_by_topic(candidates, session)

        # Get recently asked questions for diversity comparison
        recent_questions = await self._get_recent_questions(session, limit=3)

        if not recent_questions:
            # If can't retrieve recent questions, fall back to topic-based diversity
            return self._select_diverse_by_topic(candidates, session)

        # #229 fix 3: not the same category twice in a row, when another is on offer.
        last_category = recent_questions[-1].category
        other = [c for c in candidates if c.category != last_category]
        candidates = other or candidates

        # Score each candidate by semantic diversity
        scored_candidates = []
        for candidate in candidates:
            diversity_score = await self._calculate_semantic_diversity(
                candidate, recent_questions
            )
            scored_candidates.append((candidate, diversity_score))

        # Sort by diversity score (higher = more diverse = better)
        scored_candidates.sort(key=lambda x: x[1], reverse=True)

        # Select from top 5 most diverse to maintain some randomness
        top_diverse = scored_candidates[:5]
        selected, score = weighted_pick(top_diverse, key=lambda c: c[0], rng=self._rng)

        logger.debug("Selected question with diversity score %.3f", score)
        return selected

    async def _get_recent_questions(
        self, session: QuizSession, limit: int = 3
    ) -> List[Question]:
        """Get recently asked questions from session.

        Args:
            session: Current session
            limit: Number of recent questions to retrieve

        Returns:
            List of recent Question objects
        """
        if not session.asked_question_ids:
            return []

        # Get last N question IDs
        recent_ids = session.asked_question_ids[-limit:]

        # Retrieve question objects
        recent_questions = []
        for qid in recent_ids:
            question = await self.get(qid)
            if question:
                recent_questions.append(question)

        return recent_questions

    async def _calculate_semantic_diversity(
        self, candidate: Question, recent_questions: List[Question]
    ) -> float:
        """Calculate semantic diversity score for a candidate.

        Higher score = more diverse = better for variety.

        Args:
            candidate: Candidate question
            recent_questions: Recently asked questions

        Returns:
            Diversity score (0.0 to 1.0, higher is more diverse)
        """
        # Use cached embedding if available, otherwise generate
        if candidate.embedding is not None:
            candidate_embedding = candidate.embedding
        else:
            candidate_embedding = await generate_embedding_async(candidate.question)

        # Calculate average distance from recent questions
        distances = []
        for recent_q in recent_questions:
            # Use cached embedding if available, otherwise generate
            if recent_q.embedding is not None:
                recent_embedding = recent_q.embedding
            else:
                recent_embedding = await generate_embedding_async(recent_q.question)

            similarity = calculate_similarity(candidate_embedding, recent_embedding)
            # Distance = 1 - similarity (higher distance = more diverse)
            distance = 1.0 - similarity
            distances.append(distance)

        # Average distance is the diversity score
        diversity_score = sum(distances) / len(distances) if distances else 0.5

        return diversity_score

    def _select_diverse_by_topic(
        self, candidates: List[Question], session: QuizSession
    ) -> Question:
        """Fallback diversity selection using topic matching.

        Args:
            candidates: Candidate questions
            session: Current session

        Returns:
            Selected question
        """
        # Get recent topics
        recent_topics = []
        if session.current_topic:
            recent_topics.append(session.current_topic)

        # Filter out recent topics if possible
        diverse_candidates = [q for q in candidates if q.topic not in recent_topics]

        # If all candidates are recent topics, use all
        if not diverse_candidates:
            diverse_candidates = candidates

        # Randomly select from diverse candidates
        return weighted_pick(diverse_candidates, rng=self._rng)

    async def search_questions(
        self,
        query: Optional[str] = None,
        difficulty: Optional[str] = None,
        topic: Optional[str] = None,
        category: Optional[str] = None,
        limit: int = 10,
    ) -> List[Question]:
        """Search questions with filters.

        Args:
            query: Semantic search query
            difficulty: Filter by difficulty
            topic: Filter by topic
            category: Filter by category
            limit: Max results

        Returns:
            Matching questions
        """
        filters = {}
        if difficulty:
            filters["difficulty"] = difficulty
        if topic:
            filters["topic"] = topic
        if category:
            filters["category"] = category

        # Always use semantic search if no query provided
        if not query:
            query = "quiz question"

        return await self._store.search(
            query_text=query, filters=filters, n_results=limit
        )
