"""Server-side memory of the questions each player was served (#256 — server
remembers asked questions).

"Never repeats" used to rest on the phone alone (``excluded_question_ids`` sent
at start). After a reinstall or on a new phone it was gone, and in a game
together the guests' phones were never asked. The server now records every
question it serves to a player and folds that history into the exclusion list
when a game starts (one query per start, not per question).

Not recorded: custom packs, shared quizzes and the daily challenge — they are
replayed on purpose or identical for everyone (``QuizSession.is_quota_exempt``).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Iterable, Optional

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from .db.models import AskedQuestion
from .shared_quiz.store import person_ids
from quiz_shared.models.session import QuizSession

logger = logging.getLogger(__name__)

# Same window as the phone's PersistenceStore.
HISTORY_CAP = 5000


def served_subject_ids(session: QuizSession) -> list[str]:
    """Who a question served in this session counts for: the owner and, in a
    game together, every player (host and guests)."""
    ids = {session.user_id} | {p.user_id for p in session.participants}
    return sorted(i for i in ids if i)


class AskedHistory:
    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self._sm = sessionmaker

    async def record(self, session: QuizSession, question_id: str) -> None:
        """Remember that the players of ``session`` were served ``question_id``.

        A re-asked question refreshes ``asked_at``. Never raises: a failed write
        must not break serving the question the player is waiting for. Silence
        is right here because the worst outcome is one question missing from the
        history (it may repeat once); the failure is logged.
        """
        if session.is_quota_exempt:
            return
        subjects = served_subject_ids(session)
        if not subjects:
            return
        now = datetime.now(timezone.utc)
        try:
            async with self._sm() as db:
                stmt = pg_insert(AskedQuestion).values(
                    [
                        {"subject_id": s, "question_id": question_id, "asked_at": now}
                        for s in subjects
                    ]
                )
                await db.execute(
                    stmt.on_conflict_do_update(
                        index_elements=["subject_id", "question_id"],
                        set_={"asked_at": stmt.excluded.asked_at},
                    )
                )
                await db.commit()
        except Exception:
            logger.warning("asked-history write failed", exc_info=True)

    async def excluded_for(self, subject_ids: Iterable[str]) -> list[str]:
        """Question ids to keep out of a new game for these players: each one's
        newest ``HISTORY_CAP`` questions, under every identity of the same person
        (account plus linked anonymous ids, like player stats). One history query.

        A failed read degrades to the phone's list alone (logged): not being
        able to look up history must not stop a game from starting.
        """
        wanted = sorted({s for s in subject_ids if s})
        if not wanted:
            return []
        try:
            async with self._sm() as db:
                identities: set[str] = set()
                for subject in wanted:
                    identities.update(await person_ids(db, subject))
                ranked = (
                    select(
                        AskedQuestion.question_id,
                        AskedQuestion.asked_at,
                        func.row_number()
                        .over(
                            partition_by=AskedQuestion.subject_id,
                            order_by=AskedQuestion.asked_at.desc(),
                        )
                        .label("rank"),
                    )
                    .where(AskedQuestion.subject_id.in_(sorted(identities)))
                    .subquery()
                )
                rows = await db.execute(
                    select(ranked.c.question_id)
                    .where(ranked.c.rank <= HISTORY_CAP)
                    .order_by(ranked.c.asked_at.desc())
                )
                return list(dict.fromkeys(rows.scalars()))
        except Exception:
            logger.warning("asked-history read failed", exc_info=True)
            return []


async def merge_into_client_list(
    history: Optional[AskedHistory],
    session: QuizSession,
    client_ids: list[str],
    *,
    subject_ids: Optional[Iterable[str]] = None,
) -> list[str]:
    """``client_ids`` plus the server history of the session's players (or of
    ``subject_ids``), client order first, no duplicates."""
    if history is None or session.is_quota_exempt:
        return client_ids
    server = await history.excluded_for(subject_ids or served_subject_ids(session))
    return list(dict.fromkeys([*client_ids, *server]))
