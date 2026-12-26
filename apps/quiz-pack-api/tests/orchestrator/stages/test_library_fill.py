"""#228 228.4 — which approved questions may complete a paid pack (real Postgres).

Each rejected row below is one founder rule or safety rule: a player pays for
own questions on their topic, so a wrong filler is worse than a missing one.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from app.db.models import GenerationOrder, QuestionPack, QuestionRow, row_to_question
from app.orchestrator.context import OrderContext
from app.orchestrator.stages import library_fill
from app.orchestrator.stages.library_fill import LIBRARY_KEY, LibraryFill, pack_copy
from app.orchestrator.stages.persist import PersistStage
from quiz_shared.models.question import Question
from sqlalchemy import select, text

from tests._isolation import truncate_order_graph
from tests.orchestrator.stages.test_persist import (  # noqa: F401 — fixtures
    _alembic_head,
    engine,
    session,
    session_factory,
)

PLAYER = "library-player"


def _vec(x: float, y: float) -> list[float]:
    """Unit vector whose cosine to the request is x and to the pack
    question (0.6, 0.8) is 0.6x + 0.8y; the rest sits on a third axis."""
    z = max(0.0, 1 - x * x - y * y) ** 0.5
    return [x, y, z] + [0.0] * 1533


REQUEST, IN_PACK = _vec(1, 0), _vec(0.6, 0.8)
FITS = _vec(0.7, 0.4)  # 0.70 to the request, 0.74 to the pack


class _Embedder:
    async def embed(self, text: str) -> list[float]:
        return REQUEST if text == "Slovenské hrady" else IN_PACK


class _Scope:
    def __init__(self, reject: str = "") -> None:
        self.reject = reject
        self.items: list[str] = []

    async def inside(self, request, items, audience=None) -> set[int]:
        self.items = list(items)
        return {i for i, t in enumerate(items) if not self.reject or self.reject not in t}


@pytest_asyncio.fixture(autouse=True)
async def _tables(session) -> AsyncIterator[None]:  # noqa: F811
    """quiz-agent owns these tables; the pack-api test DB may lack them."""
    for ddl in (
        """asked_questions (subject_id text, question_id text,
        asked_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (subject_id, question_id))""",
        """question_pulls (id uuid PRIMARY KEY, question_id text NOT NULL,
        pulled_at timestamptz NOT NULL, reason_counts jsonb NOT NULL,
        reporter_count integer NOT NULL, status text NOT NULL,
        decided_at timestamptz)""",
        """anonymous_identities (anon_id text PRIMARY KEY, upgraded_to_user_id text,
        created_at timestamptz NOT NULL DEFAULT now(),
        last_seen_at timestamptz NOT NULL DEFAULT now())""",
    ):
        await session.execute(text(f"CREATE TABLE IF NOT EXISTS {ddl}"))
    await session.execute(text("DELETE FROM asked_questions"))
    await session.execute(text("DELETE FROM question_pulls"))
    await session.execute(
        text("DELETE FROM anonymous_identities WHERE anon_id LIKE 'library-%'")
    )
    await session.execute(text("DELETE FROM questions WHERE topic = 'library-test'"))
    await session.commit()
    await truncate_order_graph(session)
    yield
    await session.execute(text("DELETE FROM questions WHERE topic = 'library-test'"))
    await session.commit()


def _row(question: str, **over) -> QuestionRow:
    values = {
        "id": uuid.uuid4(),
        "question": question,
        "type": "text",
        "correct_answer": "Bojnice",
        "topic": "library-test",
        "category": "history",
        "difficulty": "medium",
        "language": "sk",
        "review_status": "approved",
        "embedding": FITS,
        **over,
    }
    return QuestionRow(**values)


async def _order(session, user: str | None = PLAYER) -> GenerationOrder:  # noqa: F811
    order = GenerationOrder(
        user_id=user,
        transaction_id=uuid.uuid4().hex,
        product_id="pack_10",
        prompt="Slovenské hrady",
        target_count=10,
        language="sk",
        status="in_progress",
    )
    session.add(order)
    await session.commit()
    return order


def _ctx(order: GenerationOrder, **over) -> OrderContext:
    ctx = OrderContext(
        order_id=order.id, prompt=order.prompt, language="sk", target_count=10, **over
    )
    ctx.questions = [
        Question(
            id=str(uuid.uuid4()), question="own", correct_answer="a", topic="t",
            category="history", difficulty="medium",
        )
    ]
    return ctx


async def _found(factory, ctx, scope=None) -> set[str]:
    fill = LibraryFill(factory, _Embedder(), scope or _Scope())
    return {q.question for q in await fill.find(ctx)}


@pytest.mark.asyncio
async def test_only_safe_and_close_questions_are_offered(session, session_factory) -> None:  # noqa: F811
    order = await _order(session)
    past = datetime.now(UTC) - timedelta(days=1)
    session.add_all(
        [
            _row("fits"),
            _row("not approved", review_status="pending_review"),
            _row("other language", language="cs"),
            _row("expired", expires_at=past),
            _row("for children", age_band="kids_7_9"),
            _row("extra category", category="extra-christmas"),
            _row("picture", type="image", media_url="https://x.test/a.png"),
            _row("too far from the request", embedding=_vec(0.5, 0.75)),
            _row("too far from the pack", embedding=_vec(0.7, 0.0)),
            _row("same fact as the pack", embedding=IN_PACK),
        ]
    )
    await session.commit()

    assert await _found(session_factory, _ctx(order)) == {"fits"}


@pytest.mark.asyncio
async def test_order_difficulty_and_child_band_are_respected(session, session_factory) -> None:  # noqa: F811
    order = await _order(session)
    session.add_all(
        [_row("medium"), _row("hard", difficulty="hard"), _row("kids", age_band="kids_7_9")]
    )
    await session.commit()

    assert await _found(session_factory, _ctx(order, difficulty="hard")) == {"hard"}
    assert await _found(session_factory, _ctx(order, audience="kids_7_9")) == {"kids"}


@pytest.mark.asyncio
async def test_the_model_has_the_last_word(session, session_factory) -> None:  # noqa: F811
    """Similarity alone let an Easter custom into a Christmas topic (audit
    2026-12-02), so an unconfirmed question must not pass."""
    order = await _order(session)
    session.add_all([_row("fits"), _row("Easter")])
    await session.commit()
    scope = _Scope(reject="Easter")
    assert await _found(session_factory, _ctx(order), scope) == {"fits"}
    assert len(scope.items) == 2
    assert all("Bojnice" in item for item in scope.items)  # judged with the answer


@pytest.mark.asyncio
async def test_pulled_played_and_already_given_questions_stay_out(session, session_factory) -> None:  # noqa: F811
    order = await _order(session)
    _, pulled, played, linked, given = rows = [
        _row(t) for t in ("fits", "pulled", "played", "played signed out", "given")
    ]
    session.add_all(rows)
    earlier = QuestionPack(
        order_id=order.id, user_id=PLAYER, prompt="p", language="sk", target_count=10
    )
    session.add(earlier)
    await session.flush()
    session.add(
        _row(
            "earlier copy", pack_id=earlier.id,
            provenance={"extra": {LIBRARY_KEY: str(given.id)}},
        )
    )
    await session.execute(
        text(
            "INSERT INTO question_pulls (id, question_id, pulled_at, reason_counts,"
            " reporter_count, status)"
            " VALUES (gen_random_uuid(), :q, now(), '{}'::jsonb, 3, 'pulled')"
        ),
        {"q": str(pulled.id)},
    )
    await session.execute(
        text(
            "INSERT INTO anonymous_identities (anon_id, upgraded_to_user_id)"
            " VALUES ('library-anon', :u)"
        ),
        {"u": PLAYER},
    )
    await session.execute(
        text("INSERT INTO asked_questions (subject_id, question_id) VALUES (:u, :a), ('library-anon', :b)"),
        {"u": PLAYER, "a": str(played.id), "b": str(linked.id)},
    )
    await session.commit()

    assert await _found(session_factory, _ctx(order)) == {"fits"}
    # Another player has met none of them: only the pulled one stays out.
    other = await _order(session, user="library-other")
    assert await _found(session_factory, _ctx(other)) == {
        "fits", "played", "played signed out", "given",
    }


@pytest.mark.asyncio
async def test_unreadable_history_offers_nothing(session, session_factory, monkeypatch) -> None:  # noqa: F811
    order = await _order(session)
    session.add(_row("fits"))
    await session.commit()
    monkeypatch.setattr(
        library_fill,
        "_NEW_TO_PLAYER",
        text("NOT EXISTS (SELECT 1 FROM no_history WHERE subject_id = ANY(:ids))"),
    )
    with pytest.raises(Exception, match="no_history"):
        await _found(session_factory, _ctx(order))


@pytest.mark.asyncio
async def test_unreadable_identity_offers_nothing(session, session_factory, monkeypatch) -> None:  # noqa: F811
    """Without the linked ids a question played signed out would look new."""
    order = await _order(session)
    session.add(_row("fits"))
    await session.commit()
    monkeypatch.setattr(
        "app.pack_reuse._IDENTITY_QUERY", text("SELECT :uid FROM no_identities")
    )
    with pytest.raises(Exception, match="no_identities"):
        await _found(session_factory, _ctx(order))


@pytest.mark.asyncio
async def test_a_copy_is_an_ordinary_pack_row_and_the_original_stays(session, session_factory) -> None:  # noqa: F811
    order = await _order(session)
    original = _row("fits", usage_count=7, reviewed_by="founder", explanation="why")
    session.add(original)
    await session.commit()
    ctx = _ctx(order)
    ctx.questions = []

    copy = pack_copy(row_to_question(original))
    await PersistStage(session_factory).persist_batch(ctx, [copy])

    session.expire_all()
    rows = (
        await session.scalars(select(QuestionRow).where(QuestionRow.question == "fits"))
    ).all()
    assert len(rows) == 2
    kept = next(r for r in rows if r.pack_id is None)
    given = next(r for r in rows if r.pack_id == ctx.pack_id)
    assert (kept.id, kept.review_status, kept.usage_count) == (original.id, "approved", 7)
    # Not counted as approved corpus, not found by similarity, traceable.
    assert (given.review_status, given.embedding, given.usage_count) == ("pending_review", None, 0)
    assert given.explanation == "why"
    assert given.provenance["extra"][LIBRARY_KEY] == str(original.id)
