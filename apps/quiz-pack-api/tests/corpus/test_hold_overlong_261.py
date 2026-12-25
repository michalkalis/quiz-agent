"""Hold overlong questions out of the App Store version (#261) — live DB.

WHY: founder 2026-12-13: an approved adult text over 30 words leaves the App
Store version until shortened and re-checked, and comes back only through the
checks. These tests pin that the hold takes out exactly the long texts (per
text, not per question), that the App Store read path then cannot reach them
while TestFlight keeps the held question rows, that kids content is never
touched, that a re-run changes nothing, that the undo is exact, and that the
undo never brings back a text that was edited after the hold (that one must go
through gates-v2).

Needs TEST_DATABASE_URL (CI has Postgres); skipped otherwise.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from app.corpus import overlong_hold as oh
from app.db.engine import build_engine, normalize_async_url
from quiz_shared.database.translation_queries import fetch_servable_translations
from quiz_shared.utils.source_hash import compute_source_hash
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession

APP_ROOT = Path(__file__).resolve().parents[2]
GATE = "machine:gates-v2"
LONG = " ".join(["word"] * 30) + " what?"  # 31 tokens: over the limit
AT_LIMIT = " ".join(["word"] * 29) + " what?"  # 30 tokens: stays
SHORT = "Who sang Running Up That Hill?"
APP_STORE, TESTFLIGHT = ("approved",), ("approved", "pending_review")


def _raw_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL / DATABASE_URL not set")
    return url


@pytest.fixture(scope="module", autouse=True)
def _alembic_head() -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=APP_ROOT, env={**os.environ, "DATABASE_URL": _raw_url()},
        check=True, capture_output=True, text=True,
    )


@pytest_asyncio.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    eng = build_engine(normalize_async_url(_raw_url()))
    try:
        yield eng
    finally:
        await eng.dispose()


@pytest_asyncio.fixture
async def conn(engine) -> AsyncIterator[AsyncConnection]:
    async with engine.connect() as c:
        yield c
        await c.rollback()


async def _question(conn, stem: str, *, language: str | None = "en", category: str = "music",
                    age_band: str | None = None, status: str = "approved",
                    langs: tuple[str, ...] = (), revoked: dict | None = None) -> uuid.UUID:
    qid = uuid.uuid4()
    await conn.execute(text(
        "INSERT INTO questions (id, question, type, correct_answer, alternative_answers, "
        "explanation, topic, category, difficulty, source, review_status, reviewed_by, "
        "language, age_band, approved_languages, approval_revoked) VALUES (:id, :q, 'text', "
        "CAST('\"Kate Bush\"' AS jsonb), CAST('[]' AS jsonb), 'Because.', 't', :c, 'medium', "
        "'generated', :s, :g, :l, :b, :langs, CAST(:rev AS jsonb))"),
        {"id": qid, "q": stem, "c": category, "s": status, "g": GATE, "l": language,
         "b": age_band, "langs": list(langs), "rev": json.dumps(revoked) if revoked else None})
    return qid


async def _translation(conn, qid: uuid.UUID, lang: str, stem: str) -> uuid.UUID:
    src = dict((await conn.execute(text(
        "SELECT question, possible_answers, correct_answer, alternative_answers, explanation, "
        "headline_answer FROM questions WHERE id = :id"), {"id": qid})).mappings().one())
    tid = uuid.uuid4()
    await conn.execute(text(
        "INSERT INTO question_translations (id, question_id, language, status, question, "
        "correct_answer, model, prompt_version, source_hash) VALUES "
        "(:id, :qid, :l, 'approved', :q, 'Kate Bush', 'm', 'v1', :h)"),
        {"id": tid, "qid": qid, "l": lang, "q": stem, "h": compute_source_hash(**src)})
    return tid


async def _hold(conn, ours: set[uuid.UUID], max_words: int = 30) -> dict:
    """Plan + hold restricted to this test's rows (the test DB may hold others)."""
    plan = await oh.plan_hold(conn, max_words)
    plan.texts = [t for t in plan.texts if uuid.UUID(t.question_id) in ours]
    return await oh.apply_hold(conn, plan, "test")


async def _status(conn, qid) -> str:
    return await conn.scalar(text("SELECT review_status FROM questions WHERE id = :id"), {"id": qid})


async def _servable(conn, qid, statuses) -> bool:
    """The serve path's question predicate: the session's review statuses."""
    return bool(await conn.scalar(text(
        "SELECT count(*) FROM questions WHERE id = :id AND review_status = ANY(:s)"),
        {"id": qid, "s": list(statuses)}))


async def _tr_servable(conn, qid, lang, statuses=("approved",)) -> bool:
    session = AsyncSession(bind=conn)
    return str(qid) in await fetch_servable_translations(session, [qid], lang, statuses)


async def _snapshot(conn, ids) -> list:
    q = (await conn.execute(text(
        "SELECT id, review_status, reviewed_by, reviewed_at, approval_fingerprint, "
        "approval_revoked, approved_languages FROM questions WHERE id = ANY(:ids) ORDER BY id"),
        {"ids": list(ids)})).all()
    t = (await conn.execute(text(
        "SELECT id, status, verification, approval_fingerprint, updated_at "
        "FROM question_translations WHERE question_id = ANY(:ids) ORDER BY id"),
        {"ids": list(ids)})).all()
    return [tuple(r) for r in q] + [tuple(r) for r in t]


def test_word_count_is_whitespace_tokens_of_the_stem() -> None:
    # The founder's measurement: tokens split on any whitespace, nothing else.
    assert oh.word_count("  Ktorá  speváčka\nnaspievala pieseň? ") == 4
    assert oh.word_count(None) == 0


async def test_only_texts_over_the_limit_are_held(conn) -> None:
    """Exactly the long texts leave the App Store; a text at the limit stays,
    whatever its language (native rows are held like English ones)."""
    long_en = await _question(conn, LONG)
    at_limit = await _question(conn, AT_LIMIT)
    long_sk = await _question(conn, LONG, language="sk")
    short_uk = await _question(conn, SHORT, language="uk")
    done = await _hold(conn, {long_en, at_limit, long_sk, short_uk})
    assert set(done["question"]) == {str(long_en), str(long_sk)}
    assert await _status(conn, at_limit) == "approved"
    assert await _status(conn, short_uk) == "approved"
    rec = await conn.scalar(text("SELECT approval_revoked FROM questions WHERE id = :id"),
                            {"id": long_en})
    # Attributable: why, who, when, and the approval it took away.
    assert rec["kind"] == oh.HOLD_KIND and rec["reason"] == oh.REASON
    assert rec["actor"] == "test" and rec["at"] and rec["words"] == 31
    assert rec["approval_fingerprint"]


async def test_held_text_leaves_app_store_but_stays_in_testflight(conn) -> None:
    """The point of the hold: App Store players never get the long text; beta
    testers keep held question rows, as for any pending_review row."""
    qid = await _question(conn, LONG)
    await _hold(conn, {qid})
    assert not await _servable(conn, qid, APP_STORE)
    assert await _servable(conn, qid, TESTFLIGHT)


async def test_translations_are_held_per_text(conn) -> None:
    """A long sk translation of a short parent goes alone (the parent keeps
    playing); a short cs translation of a long parent keeps its own approval,
    but cannot reach App Store players while its parent is held (the serve
    path reads the parent's status). Neither channel serves a held translation."""
    short_parent = await _question(conn, SHORT, langs=("sk", "cs"))
    await _translation(conn, short_parent, "sk", LONG)
    await _translation(conn, short_parent, "cs", SHORT)
    long_parent = await _question(conn, LONG, langs=("cs",))
    await _translation(conn, long_parent, "cs", SHORT)
    plan = await oh.plan_hold(conn, 30)
    plan.texts = [t for t in plan.texts if uuid.UUID(t.question_id) in {short_parent, long_parent}]
    effects = plan.interplay()
    assert effects["pulled_with_parent"] == {"cs": 1}
    assert effects["live_translation_fallback"] == {"sk": 1}
    await oh.apply_hold(conn, plan, "test")

    assert await _status(conn, short_parent) == "approved"
    assert not await _tr_servable(conn, short_parent, "sk", ("approved", "rejected"))
    assert await _tr_servable(conn, short_parent, "cs")
    langs = await conn.scalar(text("SELECT approved_languages FROM questions WHERE id = :id"),
                              {"id": short_parent})
    assert langs == ["cs"]

    assert await _status(conn, long_parent) == "pending_review"
    assert await _tr_servable(conn, long_parent, "cs")  # own approval kept
    assert not await _servable(conn, long_parent, APP_STORE)  # ...but unreachable


async def test_kids_and_family_rows_are_never_touched(conn) -> None:
    """Child questions have their own limits and checks (#236); this hold is
    for adult texts only."""
    band = await _question(conn, LONG, age_band="kids_7_9")
    family = await _question(conn, LONG, category="family-animals")
    done = await _hold(conn, {band, family})
    assert done == {"question": [], "translation": [], oh.CHANGED_SINCE_READ: []}
    assert await _status(conn, band) == "approved"
    assert await _status(conn, family) == "approved"


async def test_rerun_is_idempotent(conn) -> None:
    """The limit will be tightened step by step: re-running must never re-hold
    (and overwrite the record of) a text already held."""
    qid = await _question(conn, LONG, langs=("sk",))
    await _translation(conn, qid, "sk", LONG)
    first = await _hold(conn, {qid})
    assert len(first["question"]) == 1 and len(first["translation"]) == 1
    before = await _snapshot(conn, [qid])
    again = await _hold(conn, {qid})
    assert again == {"question": [], "translation": [], oh.CHANGED_SINCE_READ: []}
    assert await _snapshot(conn, [qid]) == before


async def test_release_restores_the_previous_state_exactly(conn) -> None:
    """The undo must leave no trace in what plays: status, approval fingerprint,
    an earlier revocation record, translation evidence, the derived language
    index and its order."""
    earlier = {"reason": "fact-check finding, founder-approved fix 2026-12-05"}
    long_en = await _question(conn, LONG, langs=("sk", "cs"), revoked=earlier)
    await _translation(conn, long_en, "sk", LONG)
    await _translation(conn, long_en, "cs", SHORT)
    native = await _question(conn, LONG, language="cs")
    ids = [long_en, native]
    before = await _snapshot(conn, ids)
    await _hold(conn, set(ids))
    assert await _snapshot(conn, ids) != before
    result = await oh.release(conn, execute=True)
    assert not result.kept
    assert await _snapshot(conn, ids) == before


async def test_release_keeps_a_text_edited_after_the_hold(conn) -> None:
    """A shortened text is a new text: it comes back only through gates-v2,
    never by undoing the hold. Same for a translation of English that changed."""
    qid = await _question(conn, LONG, langs=("sk",))
    await _translation(conn, qid, "sk", LONG)
    await _hold(conn, {qid})
    await conn.execute(text("UPDATE questions SET question = :q WHERE id = :id"),
                       {"q": SHORT, "id": qid})
    result = await oh.release(conn, execute=True)
    kept = {(kind, why) for kind, _id, why in result.kept}
    assert kept == {("question", oh.TEXT_CHANGED), ("translation", oh.SOURCE_CHANGED)}
    assert await _status(conn, qid) == "pending_review"
    assert not await _tr_servable(conn, qid, "sk")


async def test_release_dry_run_writes_nothing(conn) -> None:
    qid = await _question(conn, LONG)
    await _hold(conn, {qid})
    result = await oh.release(conn, execute=False)
    assert result.released["question"] == [str(qid)]
    assert await _status(conn, qid) == "pending_review"


async def test_translation_gate_skips_a_held_translation(engine) -> None:
    """`translate_corpus verify` approves pending rows and does not judge
    length: without the skip it would put a held long text back in the App
    Store. Committed rows, because the verifier reads on its own connection."""
    from scripts.translation_runner.verify import _pending_rows

    async with engine.begin() as c:
        qid = await _question(c, SHORT, langs=("sk",))
        await _translation(c, qid, "sk", LONG)
        await _hold(c, {qid})
    try:
        rows = await _pending_rows(engine, "sk", limit=10_000)
        assert str(qid) not in {str(r["question_id"]) for r in rows}
    finally:
        async with engine.begin() as c:
            await c.execute(text("DELETE FROM question_translations WHERE question_id = :id"),
                            {"id": qid})
            await c.execute(text("DELETE FROM questions WHERE id = :id"), {"id": qid})
