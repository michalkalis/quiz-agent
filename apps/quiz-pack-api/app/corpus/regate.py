"""Re-gate pending questions whose fact-check never ran (#238 — question QA gates).

The importer runs gates-v2 only on rows it inserts and skips ids already in
the database. A row that went in while the fact-check could not run (2026-12-09:
the OpenAI account out of credit, 47 rows `factcheck_unchecked`) would
otherwise wait for a human forever. This module gives exactly those rows their
check, through the importer's own `_run_gates` (same approval, same stamps), and
writes each finished row on its own.

Selected (`is_unchecked_pending`): `pending_review`, a gates-v2 record whose
fact-check verdict is `unchecked`, every hold reason `factcheck_unchecked*` and
the language gate (when it ran) `pass`. A real fail/hold verdict, a language
hold, a banned source or a row without a record is never touched.

An approval is a verdict on one exact text (#238 F5, `text_edit`): a row is
written only while it is still `pending_review` and its visible text still
hashes to what the gates read; the database trigger then stamps the approval
fingerprint as for any approved row.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field

from quiz_shared.models.question import Question
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.corpus.factcheck_budget import FactCheckBudget
from app.corpus.importer import GATES_NOT_RUN, ImportResult, _run_gates
from app.corpus.qa_gates import GATES_KEY, LANGUAGE_BATCH, QaGates
from app.corpus.text_edit import VISIBLE_FIELDS, approval_fingerprint
from app.db import QuestionRow, question_to_row, row_to_question
from app.verification import whole_question_check as wq

PENDING = "pending_review"
UNCHECKED_REASON = "factcheck_unchecked"
# Block reason of a row that changed between the read and its write.
CHANGED_SINCE_READ = "changed_since_read"
# Hash of the visible text alone (no gate): what the gates read is what is approved.
_READ_GATE = ""


@dataclass
class RegateResult:
    selected: list[Question] = field(default_factory=list)
    checked: int = 0
    approved: int = 0
    # reason -> rows still pending after this run (incl. CHANGED_SINCE_READ).
    pending_reasons: dict[str, int] = field(default_factory=dict)
    spot_checks: dict[str, int] = field(default_factory=dict)
    factcheck_cost_cents: float = 0.0
    budget_reached: int = 0
    # Rows in `selected` taken only because of `include_ungated`.
    ungated_selected: int = 0


def is_unchecked_pending(q: Question) -> bool:
    """Pending only because the fact-check never gave a verdict."""
    if q.review_status != PENDING or q.generation_metadata is None:
        return False
    record = q.generation_metadata.extra.get(GATES_KEY)
    if not isinstance(record, dict) or record.get("verdict") != "hold":
        return False
    reasons = record.get("reasons") or []
    language = record.get("language")
    return (
        bool(reasons)
        and all(str(r).startswith(UNCHECKED_REASON) for r in reasons)
        and (record.get("fact_check") or {}).get("verdict") == wq.UNCHECKED
        and (language is None or language.get("status") == wq.PASS)
    )


def is_ungated_pending(q: Question) -> bool:
    """Pending with no gates record at all (early pilots' forced `pending_review`),
    not handled by a person: `reviewed_by` empty or `machine:*`."""
    if q.review_status != PENDING:
        return False
    if q.generation_metadata is not None and GATES_KEY in q.generation_metadata.extra:
        return False
    return not q.reviewed_by or q.reviewed_by.startswith("machine:")


async def _load_rows(
    engine: AsyncEngine,
    ids: Sequence[str] | None,
    tag: str | None,
    language: str | None,
    include_ungated: bool = False,
) -> list[QuestionRow]:
    """SQL prefilter; the `is_*_pending` checks make the final decision."""
    verdict = QuestionRow.provenance[("extra", GATES_KEY, "fact_check", "verdict")]
    wanted = verdict.astext == wq.UNCHECKED
    if include_ungated:
        wanted = or_(wanted, verdict.astext.is_(None))
    stmt = select(QuestionRow).where(QuestionRow.review_status == PENDING, wanted)
    if ids is not None:
        stmt = stmt.where(QuestionRow.id.in_([uuid.UUID(i) for i in ids]))
    if tag:
        stmt = stmt.where(QuestionRow.tags.contains([tag]))
    if language:
        stmt = stmt.where(QuestionRow.language == language)
    async with AsyncSession(engine) as session:
        result = await session.execute(stmt.order_by(QuestionRow.created_at, QuestionRow.id))
        return list(result.scalars().all())


def _update_stmt(q: Question, read_fingerprint: str):
    row = question_to_row(q)
    values = {"provenance": row.provenance}
    if q.review_status == "approved":
        values.update(
            review_status=row.review_status,
            reviewed_by=row.reviewed_by,
            reviewed_at=row.reviewed_at,
        )
    text_now = func.question_approval_fingerprint(
        _READ_GATE, *(getattr(QuestionRow, name) for name in VISIBLE_FIELDS)
    )
    return (
        update(QuestionRow)
        .where(
            QuestionRow.id == row.id,
            QuestionRow.review_status == PENDING,
            text_now == read_fingerprint,
        )
        .values(**values)
    )


async def _write_row(engine: AsyncEngine, q: Question, read_fingerprint: str) -> bool:
    """One row, one transaction: a crash never loses rows already written."""
    async with engine.begin() as conn:
        result = await conn.execute(_update_stmt(q, read_fingerprint))
        return bool(result.rowcount)


async def regate_unchecked_pending(
    engine: AsyncEngine,
    *,
    execute: bool,
    ids: Sequence[str] | None = None,
    tag: str | None = None,
    language: str | None = None,
    limit: int | None = None,
    gates: QaGates | None = None,
    gate_options: dict | None = None,
    include_ungated: bool = False,
) -> RegateResult:
    """Select, and with `execute` gate and write, the unchecked pending rows."""
    result = RegateResult()
    picked: list[tuple[Question, str]] = []
    ungated: set[str] = set()
    for row in await _load_rows(engine, ids, tag, language, include_ungated):
        q = row_to_question(row)
        is_ungated = include_ungated and is_ungated_pending(q)
        if is_unchecked_pending(q) or is_ungated:
            if is_ungated:
                ungated.add(q.id)
            read = {name: getattr(row, name) for name in VISIBLE_FIELDS}
            picked.append((q, approval_fingerprint(_READ_GATE, read)))
    picked = picked[:limit] if limit is not None else picked
    result.selected = [q for q, _ in picked]
    result.ungated_selected = sum(q.id in ungated for q in result.selected)
    if not execute or not picked:
        return result

    gates = gates or QaGates(FactCheckBudget(engine), **(gate_options or {}))
    # Chunks of the language gate's evaluated batch size: each chunk's rows are
    # written before the next chunk spends any gate call.
    for start in range(0, len(picked), LANGUAGE_BATCH):
        chunk = picked[start : start + LANGUAGE_BATCH]
        questions = [q for q, _ in chunk]
        run = ImportResult(
            pending_reasons={q.id: GATES_NOT_RUN for q in questions},
            block_reasons={GATES_NOT_RUN: len(questions)},
        )
        await _run_gates(questions, run, gates, engine)
        result.checked += run.gates_checked
        for q, read_fingerprint in chunk:
            if not await _write_row(engine, q, read_fingerprint):
                reason = CHANGED_SINCE_READ
            elif q.review_status == "approved":
                result.approved += 1
                continue
            else:
                reason = run.pending_reasons[q.id]
            result.pending_reasons[reason] = result.pending_reasons.get(reason, 0) + 1
    result.factcheck_cost_cents = gates.cost_cents
    result.budget_reached = gates.budget_reached
    result.spot_checks = dict(gates.spot_checks)
    return result
