"""Write reviewed text fixes to stored questions through the #238 gates.

For fixes no other tool can write: a question pulled by the fact-check whose
wording also needs a repair, and a live question whose options are too long
(#259 — short options). A fix is `{"id", "field", "old", "new"}`; `old` is the
stored value the reviewer saw.

Gates-v2 reads the NEW text; only a pass is written, text and approval in one
transaction, with fresh search vectors. A row that fails keeps its old text and
status: a live question keeps playing, a pulled one stays pulled. A row edited
since the review, or pending on a named hold (`approval_revoked`), is skipped.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import null, select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from app.corpus.factcheck_budget import FactCheckBudget
from app.corpus.importer import GATES_NOT_RUN, ImportResult, _run_gates
from app.corpus.qa_gates import LANGUAGE_BATCH, QaGates
from app.corpus.shorten_apply import (
    Embedder,
    _embedding_fields,
    _fresh_vectors,
    _load_question_rows,
    _set_vectors,
)
from app.corpus.text_edit import EDITABLE_TEXT, write_question_text
from app.db import QuestionRow, question_to_row, row_to_question
from app.scoring.machine_approval import machine_approval_block_reason

logger = logging.getLogger(__name__)

PENDING = "pending_review"
AUDIT_KEY = "reviewed_fix"
# Outcomes (item["state"]).
READY = "ready"  # dry run: would go to the gates
APPLIED = "approved"
MISSING = "missing"
CHANGED = "changed_since_read"
NOT_ELIGIBLE = "not_eligible"
GUARD_HOLD = "guard_hold"
GATE_HOLD = "gate_hold"
EMBED_FAILED = "embed_failed"


def _eligible(row: Any) -> bool:
    """Live, or pending without a named hold that another tool owns."""
    return row.review_status == "approved" or (
        row.review_status == PENDING and row.approval_revoked is None
    )


def group_fixes(fixes: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """One item per question: `{"id", "old": {field: v}, "new": {field: v}}`."""
    items: dict[str, dict[str, Any]] = {}
    for fix in fixes:
        if fix["field"] not in EDITABLE_TEXT:
            raise ValueError(f"field not editable: {fix['field']}")
        item = items.setdefault(str(fix["id"]), {"id": str(fix["id"]), "old": {}, "new": {}})
        if fix["field"] in item["new"]:
            raise ValueError(f"two fixes for one field: {fix['id']} {fix['field']}")
        item["old"][fix["field"]] = fix["old"]
        item["new"][fix["field"]] = fix["new"]
    return list(items.values())


def _unchanged(row: Any, item: Mapping[str, Any]) -> bool:
    return all(getattr(row, name) == old for name, old in item["old"].items())


async def _write(engine: AsyncEngine, item: dict[str, Any], q: Any, actor: str) -> bool:
    qid = uuid.UUID(item["id"])
    columns = [getattr(QuestionRow, n) for n in sorted(EDITABLE_TEXT)]
    async with engine.begin() as conn:
        now = (await conn.execute(
            select(QuestionRow.review_status, QuestionRow.approval_revoked, *columns)
            .where(QuestionRow.id == qid).with_for_update()
        )).one_or_none()
        if now is None or not _eligible(now) or any(
            getattr(now, n) != item["read"][n] for n in EDITABLE_TEXT
        ):
            return False
        await write_question_text(
            conn, qid, reason=item["reason"], actor=actor, text_fields=item["new"])
        row = question_to_row(q)
        result = await conn.execute(
            update(QuestionRow)
            # Still approved when only `alternative_answers` changed: the trigger watches visible text.
            .where(QuestionRow.id == qid, QuestionRow.review_status.in_((PENDING, "approved")))
            .values(review_status="approved", reviewed_by=row.reviewed_by,
                    reviewed_at=row.reviewed_at, provenance=row.provenance,
                    approval_revoked=null() if now.approval_revoked is None
                    else now.approval_revoked, **_embedding_fields(row)))
        if not result.rowcount:
            raise RuntimeError(f"{qid}: text written but not approved")  # rolls back
        return True


async def apply_reviewed_fixes(
    engine: AsyncEngine,
    fixes: Sequence[Mapping[str, Any]],
    *,
    actor: str,
    reason: str,
    execute: bool,
    gates: QaGates | None = None,
    gate_options: dict | None = None,
    embed: Embedder | None = None,
    on_chunk: Callable[[list[dict[str, Any]]], None] = lambda items: None,
) -> list[dict[str, Any]]:
    """Gate and write `fixes`; returns one item per question with its `state`."""
    items = group_fixes(fixes)
    rows = await _load_question_rows(engine, [i["id"] for i in items]) if items else {}
    picked = []
    for item in items:
        row = rows.get(item["id"])
        if row is None:
            item["state"] = MISSING
        elif not _eligible(row):
            item["state"] = NOT_ELIGIBLE
        elif not _unchanged(row, item):
            item["state"] = CHANGED
        else:
            item["reason"] = reason
            item["read"] = {n: getattr(row, n) for n in EDITABLE_TEXT}
            q = row_to_question(row)
            for name, value in item["new"].items():
                setattr(q, name, value)
            q.review_status = PENDING
            guard = machine_approval_block_reason(q, require_pipeline_evidence=False)
            if guard is not None:
                item.update(state=GUARD_HOLD, why=guard)
                continue
            item["state"] = READY
            picked.append((item, q))
    if not execute:
        return items

    gates = gates or QaGates(FactCheckBudget(engine), **(gate_options or {}))
    for start in range(0, len(picked), LANGUAGE_BATCH):
        chunk = picked[start : start + LANGUAGE_BATCH]
        questions = [q for _, q in chunk]
        run = ImportResult(pending_reasons={q.id: GATES_NOT_RUN for q in questions},
                           block_reasons={GATES_NOT_RUN: len(questions)})
        await _run_gates(questions, run, gates, engine)
        vectors = await _fresh_vectors(chunk, embed)
        for item, q in chunk:
            if q.review_status != "approved":
                item.update(state=GATE_HOLD, why=run.pending_reasons.get(q.id))
                continue
            if vectors is None:
                item["state"] = EMBED_FAILED
                continue
            if embed is None:
                q.embedding = q.embedding_qa = None  # nothing fresh: leave the old ones
            else:
                _set_vectors(q, *vectors[q.id])
            extra = dict(q.generation_metadata.extra)
            extra[AUDIT_KEY] = {"old": item["old"], "new": item["new"], "reason": reason,
                                "actor": actor, "at": datetime.now(UTC).isoformat()}
            q.generation_metadata = q.generation_metadata.model_copy(update={"extra": extra})
            item["state"] = APPLIED if await _write(engine, item, q, actor) else CHANGED
        on_chunk([i for i, _ in chunk])
    return items
