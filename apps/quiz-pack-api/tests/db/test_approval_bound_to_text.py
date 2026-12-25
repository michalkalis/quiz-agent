"""Approval bound to the exact text (#238 — question QA gates, F5) — live DB.

WHY: an approval is a verdict on one exact text. Prod d4d813af was approved,
then its stem was rewritten (10-23) so the answer no longer fit, and it kept
playing: nothing tied the verdict to the words. These tests pin that an edited
approved question cannot keep playing unchecked, whatever writes the edit (the
one Python write function or raw SQL), that its translations stop serving too,
that unrelated writes do not demote anything, and that the migration's backfill
demotes nothing on the live corpus.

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
from app.corpus.text_edit import (
    TRANSLATION_GATE,
    approval_fingerprint,
    write_question_text,
)
from app.db.engine import build_engine, normalize_async_url
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

APP_ROOT = Path(__file__).resolve().parents[2]
REVISION = "f238a5b1c2d3"
GATE = "machine:gates-v1"
# d4d813af as approved on 10-14 (stem from the 10-23 naturalness check, before
# the founder-pairs rewrite) and the stem it carries since.
D4_APPROVED_STEM = (
    "Keď zemiaky v pivnici alebo v chladničke dlhšie trpia chladom, zmení sa im "
    "chuť. Akými sa stanú?"
)
D4_REWRITTEN_STEM = (
    "Keď zemiaky v pivnici alebo v chladničke dlhšie trpia chladom, zmení sa im "
    "chuť. Aké budú?"
)


def _raw_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL / DATABASE_URL not set")
    return url


def _alembic(*args: str) -> None:
    env = {**os.environ, "DATABASE_URL": _raw_url()}
    subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=APP_ROOT, env=env, check=True, capture_output=True, text=True,
    )


@pytest.fixture(scope="module", autouse=True)
def _alembic_head() -> None:
    _alembic("upgrade", "head")


@pytest_asyncio.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    eng = build_engine(normalize_async_url(_raw_url()))
    try:
        yield eng
    finally:
        await eng.dispose()


async def _insert(conn: AsyncConnection, *, status: str = "approved", stem: str = "Q?",
                  options: dict | None = None, answer: str = "\"A\"",
                  langs: tuple[str, ...] = ()) -> uuid.UUID:
    qid = uuid.uuid4()
    await conn.execute(
        text(
            "INSERT INTO questions (id, question, type, possible_answers, correct_answer, "
            "explanation, topic, category, difficulty, source, review_status, reviewed_by, "
            "approved_languages) VALUES (:id, :q, 'text', CAST(:o AS jsonb), CAST(:a AS jsonb), "
            "'Because.', 't', 'general', 'medium', 'generated', :s, :g, :langs)"
        ),
        {"id": qid, "q": stem, "o": json.dumps(options) if options else None, "a": answer,
         "s": status, "g": GATE, "langs": list(langs)},
    )
    for lang in langs:
        await conn.execute(
            text(
                "INSERT INTO question_translations (id, question_id, language, status, question, "
                "correct_answer, model, prompt_version, source_hash) VALUES "
                "(:id, :qid, :l, 'approved', :q, 'A', 'm', 'v1', 'h')"
            ),
            {"id": uuid.uuid4(), "qid": qid, "l": lang, "q": f"[{lang}] Q?"},
        )
    return qid


async def _row(conn: AsyncConnection, qid: uuid.UUID) -> dict:
    return dict((await conn.execute(text(
        "SELECT review_status, approval_fingerprint, approval_revoked, approved_languages, "
        "question, possible_answers, correct_answer, headline_answer, explanation "
        "FROM questions WHERE id = :id"), {"id": qid})).mappings().one())


async def _translations(conn: AsyncConnection, qid: uuid.UUID) -> dict:
    rows = await conn.execute(text(
        "SELECT language, status FROM question_translations WHERE question_id = :id"),
        {"id": qid})
    return dict(rows.all())


async def test_sql_and_python_fingerprints_agree(engine) -> None:
    """Offline checks hash with Python, the trigger with SQL: one drift and every
    offline comparison would call good rows edited (or edited rows good)."""
    async with engine.connect() as conn:
        qid = await _insert(
            conn, stem='Čo je "x"?\nNový\triadok \\ ü',
            options={"b": "Ďalší", "a": "Á", "aa": "dlhší kľúč"},
            answer=json.dumps(["Á", "B"]),
        )
        row = await _row(conn, qid)
        assert row["approval_fingerprint"] == approval_fingerprint(GATE, row)
        translated = await conn.scalar(text(
            "SELECT question_approval_fingerprint(:g, 'Otázka?', NULL, to_jsonb('Ano'::text), "
            "NULL, 'Lebo.')"), {"g": TRANSLATION_GATE})
        assert translated == approval_fingerprint(TRANSLATION_GATE, {
            "question": "Otázka?", "correct_answer": "Ano", "explanation": "Lebo."})
        await conn.rollback()


async def test_edit_of_approved_question_goes_to_pending_review(engine) -> None:
    """d4d813af replayed: the rewrite must stop the row playing and say why,
    and its translations of the old English must stop serving with it."""
    async with engine.connect() as conn:
        qid = await _insert(conn, stem=D4_APPROVED_STEM, answer=json.dumps("sladkými"),
                            langs=("sk", "cs"))
        before = await _row(conn, qid)
        result = await write_question_text(
            conn, qid, reason="naturalness rewrite applied after approval",
            actor="test", text_fields={"question": D4_REWRITTEN_STEM})
        after = await _row(conn, qid)
        assert result.demoted and after["review_status"] == "pending_review"
        assert after["approval_fingerprint"] is None
        revoked = after["approval_revoked"]
        assert revoked["reason"] == "naturalness rewrite applied after approval"
        assert revoked["fields"] == ["question"]
        assert revoked["approval_fingerprint"] == before["approval_fingerprint"]
        assert sorted(revoked["stale_translations"]) == ["cs", "sk"]
        assert after["approved_languages"] == []
        assert await _translations(conn, qid) == {"sk": "stale", "cs": "stale"}
        await conn.rollback()


async def test_direct_sql_edit_cannot_keep_approval(engine) -> None:
    """The trigger is the guarantee: a raw UPDATE that skips the write function,
    even one that also forges a fingerprint, still loses the approval."""
    async with engine.connect() as conn:
        qid = await _insert(conn, options={"a": "Red", "b": "Blue"})
        await conn.execute(text(
            "UPDATE questions SET possible_answers = '{\"a\": \"Red\", \"b\": \"Green\"}', "
            "approval_fingerprint = 'forged' WHERE id = :id"), {"id": qid})
        row = await _row(conn, qid)
        assert row["review_status"] == "pending_review"
        assert row["approval_fingerprint"] is None
        assert row["approval_revoked"]["reason"] == "text changed after approval by a direct write"
        await conn.rollback()


async def test_forged_fingerprint_without_edit_is_recomputed(engine) -> None:
    async with engine.connect() as conn:
        qid = await _insert(conn)
        stamped = (await _row(conn, qid))["approval_fingerprint"]
        await conn.execute(text(
            "UPDATE questions SET approval_fingerprint = 'forged' WHERE id = :id"), {"id": qid})
        assert (await _row(conn, qid))["approval_fingerprint"] == stamped
        await conn.rollback()


async def test_unrelated_write_keeps_approval(engine) -> None:
    """Category sweeps and usage counters touch every row: if they demoted,
    one maintenance pass would empty the game."""
    async with engine.connect() as conn:
        qid = await _insert(conn, langs=("sk",))
        before = await _row(conn, qid)
        await conn.execute(text(
            "UPDATE questions SET category = 'science', usage_count = usage_count + 1, "
            "question = question WHERE id = :id"), {"id": qid})
        after = await _row(conn, qid)
        assert after["review_status"] == "approved"
        assert after["approval_fingerprint"] == before["approval_fingerprint"]
        assert await _translations(conn, qid) == {"sk": "approved"}
        await conn.rollback()


async def test_approving_edited_text_stamps_the_new_text(engine) -> None:
    """The way back: edit while pending, approve, and the fingerprint is of the
    text that was actually re-checked."""
    async with engine.connect() as conn:
        qid = await _insert(conn, status="pending_review")
        assert (await _row(conn, qid))["approval_fingerprint"] is None
        await write_question_text(conn, qid, reason="fix", actor="test",
                                  text_fields={"explanation": "Better."})
        await conn.execute(text(
            "UPDATE questions SET review_status = 'approved' WHERE id = :id"), {"id": qid})
        row = await _row(conn, qid)
        assert row["approval_fingerprint"] == approval_fingerprint(GATE, row)
        await conn.rollback()


async def test_edit_of_approved_translation_goes_to_pending(engine) -> None:
    """A sk/cs translation is bound to its own text: editing it in place must
    take it off the serving index until re-gated."""
    async with engine.connect() as conn:
        qid = await _insert(conn, langs=("sk",))
        await conn.execute(text(
            "UPDATE question_translations SET explanation = 'Upravené.' "
            "WHERE question_id = :id"), {"id": qid})
        assert await _translations(conn, qid) == {"sk": "pending"}
        row = await _row(conn, qid)
        assert row["approved_languages"] == [] and row["review_status"] == "approved"
        await conn.rollback()


async def test_write_function_refuses_trigger_owned_columns(engine) -> None:
    async with engine.connect() as conn:
        qid = await _insert(conn)
        with pytest.raises(ValueError):
            await write_question_text(conn, qid, reason="r", actor="a",
                                      text_fields={"question": "X?"},
                                      other_fields={"review_status": "approved"})
        with pytest.raises(ValueError):
            await write_question_text(conn, qid, reason=" ", actor="a",
                                      text_fields={"question": "X?"})
        await conn.rollback()


async def test_backfill_demotes_nothing(engine) -> None:
    """The migration runs on the live corpus: it must stamp every approved row
    and translation and change no status, no serving language."""
    _alembic("downgrade", "d256a3c4e5f6")
    try:
        async with engine.begin() as conn:
            approved = await _insert(conn, langs=("sk", "cs"))
            pending = await _insert(conn, status="pending_review")
        _alembic("upgrade", REVISION)
        async with engine.connect() as conn:
            a, p = await _row(conn, approved), await _row(conn, pending)
            assert a["review_status"] == "approved" and a["approval_revoked"] is None
            assert a["approval_fingerprint"] == approval_fingerprint(GATE, a)
            assert sorted(a["approved_languages"]) == ["cs", "sk"]
            assert await _translations(conn, approved) == {"sk": "approved", "cs": "approved"}
            assert await conn.scalar(text(
                "SELECT count(*) FROM question_translations WHERE question_id = :id "
                "AND approval_fingerprint IS NULL"), {"id": approved}) == 0
            assert p["review_status"] == "pending_review" and p["approval_fingerprint"] is None
    finally:
        _alembic("upgrade", "head")
        async with engine.begin() as conn:
            await conn.execute(text("DELETE FROM questions WHERE id IN (:a, :p)"),
                               {"a": approved, "p": pending})


async def test_upgrade_is_rerunnable_from_half_applied_state(engine) -> None:
    """WHY: the DDL commits before the backfill. If the backfill fails, the
    schema is there but the revision is not stamped, and without re-runnable DDL
    every later deploy dies on "column already exists". Simulate it: schema
    present, revision unstamped, one approved row with its fingerprint lost."""
    async with engine.begin() as conn:
        qid = await _insert(conn, langs=("sk",))
    try:
        _alembic("stamp", "d256a3c4e5f6")  # schema stays, stamp goes back
        _alembic("upgrade", REVISION)  # first re-run must not raise
        _alembic("upgrade", REVISION)  # and a no-op rerun stays fine
        async with engine.connect() as conn:
            row = await _row(conn, qid)
            assert row["review_status"] == "approved"
            assert row["approval_fingerprint"] == approval_fingerprint(GATE, row)
            assert await _translations(conn, qid) == {"sk": "approved"}
    finally:
        _alembic("upgrade", "head")
        async with engine.begin() as conn:
            await conn.execute(text("DELETE FROM questions WHERE id = :a"), {"a": qid})
