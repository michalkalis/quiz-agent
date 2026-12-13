"""Write verified shortenings back through the #238 checks (#261 — plain, direct questions).

Question rows (en and native sk/cs/uk): gates-v2 runs on the NEW text in memory,
exactly as the importer and `regate_language` run it (source quality, sk/cs
language gate, whole-question fact-check against the source; `--factcheck
subscription` = Opus on the subscription decides, gpt-5-mini checks a paid
sample inside the 10 USD monthly cap). Only a pass is written, in one
transaction: the new text through `text_edit.write_question_text` (the trigger
stales the row's approved translations), then `approved` with the gate's
stamps, so the approval binds to exactly the text the gates read. A held row
(`overlong_hold`) gets its hold record cleared (back to the record before the
hold); a live row gets back the `approval_revoked` it had.

A text that fails a gate is NOT written: a held row stays held with its old
text (so `hold_overlong_questions --release` still works for it), a live row
keeps playing unchanged; the gate's reasons go to the work list for a person.
Every write is guarded: the row must still carry the text the plan read.

Stored sk/cs translations: the new text is written as `pending` (hold key
removed), then the #168 translation gate (`translation_runner.verify_rows`)
decides on exactly those rows; a held translation that does not come back
`approved` gets its hold record again.

Search vectors: the row carries two embeddings of its text, `embedding` (question
text: semantic retrieval and the "not too similar to the last questions" pick at
serve time) and `embedding_qa` (question + answer: duplicate detection at import,
`dedup_live_corpus`). Neither is touched by the text-edit trigger, so after a
rewrite both would still describe the OLD long text. A passing text is therefore
embedded again (text-embedding-3-small, the importer's own function, one batch
call per gate chunk) and the vectors are written in the same transaction as the
text. If that call fails the row is not written (`embed_failed`, retried on
resume), so a row never plays with a vector of text it no longer has.

Audit: `provenance.extra.shorten_261` / `verification.shorten_261` (old and new
text, who, when, model, verification verdict).
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from quiz_shared.utils.qa_text import qa_text
from sqlalchemy import null, select, text, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.corpus import shorten as sh
from app.corpus.factcheck_budget import FactCheckBudget
from app.corpus.importer import GATES_NOT_RUN, ImportResult, _run_gates
from app.corpus.overlong_hold import HOLD_KEY, HOLD_KIND
from app.corpus.qa_gates import GATES_KEY, LANGUAGE_BATCH, QaGates
from app.corpus.text_edit import VISIBLE_FIELDS, write_question_text
from app.db import QuestionRow, question_to_row, row_to_question

logger = logging.getLogger(__name__)

PENDING = "pending_review"
AUDIT_KEY = "shorten_261"
EDIT_REASON = "shortened under the plain-stem rule (#261)"
# Apply outcomes (item["apply"]).
APPLIED = "approved"
GATE_HOLD = "gate_hold"
CHANGED = "changed_since_read"
WOULD_GATE = "would_gate"  # dry run
EMBED_FAILED = "embed_failed"  # new vectors could not be computed; nothing written
EMBEDDING_MODEL = "text-embedding-3-small"
Embedder = Callable[[list[str]], list[list[float]]]


def needs_apply(item: dict[str, Any]) -> bool:
    """Not applied yet, a dry run only, or held because a check could not run
    (budget, error): a real gate verdict is never re-run by a resume."""
    state = item.get("apply")
    return state in (None, WOULD_GATE, EMBED_FAILED) or (
        state == GATE_HOLD and "unchecked" in str(item.get("gate_reason"))
    )


def select_for_apply(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Only verified rewrites; `cannot_shorten` and failed ones stay for a person."""
    return [i for i in items if i["state"] == sh.VERIFIED and needs_apply(i)]


def openai_embedder() -> Embedder:
    """The importer's own embedding call (paid key; ~$0.00000x per text)."""
    from openai import OpenAI

    from app.corpus.importer import _embed_batch

    client = OpenAI()
    return lambda texts: _embed_batch(client, texts)


def _embedding_fields(row: QuestionRow) -> dict[str, Any]:
    cols = ("embedding", "embedding_model", "embedding_dim",
            "embedding_qa", "embedding_qa_model")
    return {c: getattr(row, c) for c in cols} if row.embedding is not None else {}


def audit_record(item: dict[str, Any], actor: str) -> dict[str, Any]:
    return {
        "old_question": item["question"],
        "old_explanation": item.get("explanation"),
        "new_question": item["rewrite"]["question"],
        "new_explanation": item["rewrite"]["explanation"],
        "form": item["rewrite"].get("form"),
        "actor": actor,
        "at": datetime.now(UTC).isoformat(),
        "prompt_version": sh.PROMPT_VERSION,
        "model": (item.get("rewrite_meta") or {}).get("model"),
        "verify": item.get("verify"),
    }


def _text_fields(item: dict[str, Any]) -> dict[str, Any]:
    fields = {"question": item["rewrite"]["question"]}
    if item["rewrite"]["explanation"] != (item.get("explanation") or "").strip():
        fields["explanation"] = item["rewrite"]["explanation"]
    return fields


def _is_held(row: Any) -> bool:
    return row.review_status == PENDING and (row.approval_revoked or {}).get("kind") == HOLD_KIND


async def _load_question_rows(engine: AsyncEngine, ids: list[str]) -> dict[str, QuestionRow]:
    stmt = select(QuestionRow).where(QuestionRow.id.in_([uuid.UUID(i) for i in ids]))
    async with AsyncSession(engine) as session:
        return {str(r.id): r for r in (await session.execute(stmt)).scalars().all()}


async def _write_approved(
    engine: AsyncEngine, item: dict[str, Any], q: Any, actor: str
) -> bool:
    """New text + approval in one transaction, only over the text the plan read."""
    columns = [getattr(QuestionRow, n) for n in VISIBLE_FIELDS]
    async with engine.begin() as conn:
        now = (await conn.execute(
            select(QuestionRow.review_status, QuestionRow.approval_revoked, *columns)
            .where(QuestionRow.id == uuid.UUID(item["id"])).with_for_update()
        )).one_or_none()
        if now is None or sh.read_fingerprint(now._mapping) != item["read_fingerprint"]:
            return False
        held = _is_held(now)
        if now.review_status != "approved" and not held:
            return False
        await write_question_text(conn, item["id"], reason=EDIT_REASON, actor=actor,
                                  text_fields=_text_fields(item))
        restore = (now.approval_revoked or {}).get("previous_approval_revoked") if held \
            else now.approval_revoked
        row = question_to_row(q)
        if (fresh := _embedding_fields(row)):
            await conn.execute(update(QuestionRow).where(QuestionRow.id == row.id).values(**fresh))
        result = await conn.execute(
            update(QuestionRow)
            .where(QuestionRow.id == row.id, QuestionRow.review_status == PENDING)
            .values(review_status="approved", reviewed_by=row.reviewed_by,
                    reviewed_at=row.reviewed_at, provenance=row.provenance,
                    approval_revoked=null() if restore is None else restore))
        return bool(result.rowcount)


async def apply_questions(
    engine: AsyncEngine,
    items: list[dict[str, Any]],
    *,
    actor: str,
    execute: bool,
    gates: QaGates | None = None,
    gate_options: dict | None = None,
    embed: Embedder | None = None,
    on_chunk: Callable[[], None] = lambda: None,
) -> dict[str, Any]:
    """Gate and write `items` (kind question, state verified); sets item["apply"]."""
    rows = await _load_question_rows(engine, [it["id"] for it in items]) if items else {}
    picked = []
    for it in items:
        row = rows.get(it["id"])
        if row is None or sh.read_fingerprint(
            {n: getattr(row, n) for n in VISIBLE_FIELDS}
        ) != it["read_fingerprint"]:
            it["apply"] = CHANGED
            continue
        if row.review_status != "approved" and not _is_held(row):
            it["apply"] = f"status_changed:{row.review_status}"
            continue
        q = row_to_question(row)
        q.question = it["rewrite"]["question"]
        q.explanation = it["rewrite"]["explanation"]
        q.review_status = PENDING
        picked.append((it, q))
    if not execute:
        for it, _ in picked:
            it["apply"] = WOULD_GATE
        return {"checked": 0, "cost_cents": 0.0, "spot_checks": {}}

    gates = gates or QaGates(FactCheckBudget(engine), **(gate_options or {}))
    checked = 0
    for start in range(0, len(picked), LANGUAGE_BATCH):
        chunk = picked[start : start + LANGUAGE_BATCH]
        questions = [q for _, q in chunk]
        run = ImportResult(pending_reasons={q.id: GATES_NOT_RUN for q in questions},
                           block_reasons={GATES_NOT_RUN: len(questions)})
        await _run_gates(questions, run, gates, engine)
        checked += run.gates_checked
        vectors = await _fresh_vectors(chunk, embed)
        for it, q in chunk:
            it["gate_record"] = q.generation_metadata.extra.get(GATES_KEY)
            if q.review_status != "approved":
                it.update(apply=GATE_HOLD, gate_reason=run.pending_reasons.get(q.id))
                continue
            if embed is not None:
                if vectors is None:
                    it["apply"] = EMBED_FAILED
                    continue
                _set_vectors(q, *vectors[q.id])
            else:
                q.embedding = q.embedding_qa = None  # nothing fresh: leave the old ones
            extra = dict(q.generation_metadata.extra)
            extra[AUDIT_KEY] = audit_record(it, actor)
            q.generation_metadata = q.generation_metadata.model_copy(update={"extra": extra})
            it["apply"] = APPLIED if await _write_approved(engine, it, q, actor) else CHANGED
        on_chunk()
    return {"checked": checked, "cost_cents": gates.cost_cents,
            "spot_checks": dict(gates.spot_checks), "budget_reached": gates.budget_reached}


async def _fresh_vectors(chunk: list, embed: Embedder | None):
    """{question id: (question vector, question+answer vector)} for the rows that
    passed their gates; None when the embedding call failed."""
    passed = [q for _, q in chunk if q.review_status == "approved"]
    if embed is None or not passed:
        return {}
    texts = [q.question for q in passed] + [
        qa_text(q.question, q.correct_answer, q.possible_answers) for q in passed]
    try:
        out = await asyncio.to_thread(embed, texts)
        if len(out) != len(texts):
            raise ValueError(f"{len(out)} vectors for {len(texts)} texts")
    except Exception:
        logger.exception("shorten apply: embedding call failed; chunk not written")
        return None
    n = len(passed)
    return {q.id: (out[i], out[n + i]) for i, q in enumerate(passed)}


def _set_vectors(q: Any, vec: list[float], qa_vec: list[float]) -> None:
    q.embedding, q.embedding_model, q.embedding_dim = list(vec), EMBEDDING_MODEL, len(vec)
    q.embedding_qa, q.embedding_qa_model = list(qa_vec), EMBEDDING_MODEL


_T_READ = text(
    "SELECT id, question_id, language, status, question, possible_answers, correct_answer, "
    f"headline_answer, explanation, verification->'{HOLD_KEY}' AS hold "
    "FROM question_translations WHERE id = :id FOR UPDATE"
)


async def apply_translations(
    engine: AsyncEngine,
    items: list[dict[str, Any]],
    *,
    actor: str,
    execute: bool,
    verify: Callable[..., Any] | None = None,
) -> None:
    """Write `items` (kind translation, state verified) as pending and gate them."""
    if not execute:
        for it in items:
            it["apply"] = WOULD_GATE
        return
    if verify is None:
        from scripts.translation_runner.verify import verify_rows as verify
    written: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for it in items:
        async with engine.begin() as conn:
            row = (await conn.execute(_T_READ, {"id": it["id"]})).mappings().one_or_none()
            ok = row is not None and sh.read_fingerprint(row) == it["read_fingerprint"] and (
                row["status"] == "approved" or (row["status"] == "pending" and row["hold"]))
            if not ok:
                it["apply"] = CHANGED
                continue
            it["hold_record"] = row["hold"]
            fields = _text_fields(it)
            sets = ", ".join(f"{k} = :{k}" for k in fields)
            await conn.execute(text(
                f"UPDATE question_translations SET {sets}, status = 'pending', "
                f"verification = verification - '{HOLD_KEY}', updated_at = now() WHERE id = :id"),
                {**fields, "id": it["id"]})
            await conn.execute(text(
                "UPDATE questions SET approved_languages = "
                "array_remove(approved_languages, :lang) WHERE id = :qid"),
                {"lang": it["lang"], "qid": it["question_id"]})
        written[it["lang"]].append(it)
    for lang, group in written.items():
        await verify(engine, lang, limit=len(group),
                     question_ids=[it["question_id"] for it in group])
        for it in group:
            await _finish_translation(engine, it, actor)


async def _finish_translation(engine: AsyncEngine, it: dict[str, Any], actor: str) -> None:
    """The gate rewrites `verification` wholesale: put the audit (and, when the
    text did not come back approved, the hold) back."""
    async with engine.begin() as conn:
        status = (await conn.execute(text(
            "SELECT status FROM question_translations WHERE id = :id"), {"id": it["id"]})
        ).scalar_one()
        add = {AUDIT_KEY: audit_record(it, actor)}
        if status != "approved" and it.get("hold_record"):
            add[HOLD_KEY] = it["hold_record"]
        await conn.execute(text(
            "UPDATE question_translations SET verification = "
            "coalesce(verification, '{}'::jsonb) || CAST(:add AS jsonb) WHERE id = :id"),
            {"add": json.dumps(add, ensure_ascii=False), "id": it["id"]})
    it["apply"] = APPLIED if status == "approved" else f"{GATE_HOLD}:{status}"
