"""Fix the wording of language-held questions and gate them again (#238 — question QA gates).

Gates-v2 holds a row whose language gate failed (`language_fail*` and nothing
else) as `pending_review`, and the importer never looks at it again. This gives
such rows a path: a reviewed wording fix is written to the stored text (through
`text_edit.write_question_text`, the one allowed way), then gates-v2 runs on the
corrected text exactly as `regate` runs it (language gate, then fact-check) and
a pass is approved the way the importer approves.

Safety: only rows that are language-held are touched; only `EDITABLE_TEXT`
fields may be fixed; a row is written only while it is still `pending_review`
and its text still hashes to what was read (else `changed_since_read`). A row
whose corrected text still fails keeps the corrected text and the new record
and stays pending. A rejected fix is reported, never applied.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from quiz_shared.models.question import Question
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.corpus.factcheck_budget import FactCheckBudget
from app.corpus.importer import GATES_NOT_RUN, ImportResult, _run_gates
from app.corpus.qa_gates import GATES_KEY, LANGUAGE_BATCH, QaGates
from app.corpus.regate import (
    _READ_GATE,
    CHANGED_SINCE_READ,
    PENDING,
    RegateResult,
    _update_stmt,
)
from app.corpus.text_edit import (
    EDITABLE_TEXT,
    VISIBLE_FIELDS,
    approval_fingerprint,
    write_question_text,
)
from app.db import QuestionRow, question_to_row, row_to_question

LANGUAGE_REASON = "language_fail"
FIX_REASON = "language_fix"
FIX_ACTOR = "regate_language_held"


@dataclass
class LanguageRegateResult(RegateResult):
    # (question id, why) for every fix that was not applied.
    rejected: list[tuple[str, str]] = field(default_factory=list)
    # question id -> fields the fixes change (what a dry run reports).
    changes: dict[str, list[str]] = field(default_factory=dict)
    # Rows re-gated with their text unchanged (false alarms): checked / approved.
    unchanged_checked: int = 0
    unchanged_approved: int = 0


def is_language_held(q: Question) -> bool:
    """Pending only because the language gate failed (no other hold reason)."""
    if q.review_status != PENDING or q.generation_metadata is None:
        return False
    record = q.generation_metadata.extra.get(GATES_KEY)
    if not isinstance(record, dict) or record.get("verdict") != "hold":
        return False
    reasons = record.get("reasons") or []
    return bool(reasons) and all(str(r).startswith(LANGUAGE_REASON) for r in reasons)


async def _load_rows(engine: AsyncEngine, ids: Sequence[str]) -> list[QuestionRow]:
    """SQL prefilter by id; `is_language_held` makes the final decision."""
    stmt = select(QuestionRow).where(
        QuestionRow.review_status == PENDING,
        QuestionRow.id.in_([uuid.UUID(i) for i in ids]),
    )
    async with AsyncSession(engine) as session:
        return list((await session.execute(stmt)).scalars().all())


async def _write_fixed(
    engine: AsyncEngine, q: Question, fields: Sequence[str], read_fingerprint: str
) -> bool:
    """One row, one transaction: guard, new text, then record (and approval)."""
    new = question_to_row(q)
    columns = [getattr(QuestionRow, n) for n in VISIBLE_FIELDS]
    async with engine.begin() as conn:
        now = (
            await conn.execute(
                select(QuestionRow.review_status, *columns)
                .where(QuestionRow.id == new.id)
                .with_for_update()
            )
        ).one_or_none()
        if (
            now is None
            or now.review_status != PENDING
            or approval_fingerprint(_READ_GATE, now._mapping) != read_fingerprint
        ):
            return False
        if fields:  # an unchanged row only gets its record (and approval)
            await write_question_text(
                conn,
                new.id,
                reason=FIX_REASON,
                actor=FIX_ACTOR,
                text_fields={name: getattr(new, name) for name in fields},
            )
        fingerprint = approval_fingerprint(
            _READ_GATE, {n: getattr(new, n) for n in VISIBLE_FIELDS}
        )
        result = await conn.execute(_update_stmt(q, fingerprint))
        return bool(result.rowcount)


async def regate_language_held(
    engine: AsyncEngine,
    fixes: Sequence[Mapping],
    *,
    execute: bool,
    no_change: Sequence[Mapping] = (),
    limit: int | None = None,
    gates: QaGates | None = None,
    gate_options: dict | None = None,
) -> LanguageRegateResult:
    """Apply `fixes` (`{"id", "field", "new"}`) to language-held rows and gate them again.

    `no_change` (`{"id", "reason"}`): language-held rows judged false alarms; they
    are gated again with their text untouched.
    """
    result = LanguageRegateResult()
    by_id: dict[str, list[Mapping]] = {}
    for fix in fixes:
        by_id.setdefault(str(fix["id"]), []).append(fix)
    unchanged_ids: set[str] = set()
    for item in no_change:
        qid = str(item["id"])
        if qid in by_id:  # a fix and "no change" for one row contradict: apply neither
            result.rejected.append((qid, "fix_and_no_change"))
            by_id.pop(qid)
        else:
            unchanged_ids.add(qid)
            by_id[qid] = []
    rows = {str(r.id): r for r in await _load_rows(engine, list(by_id))} if by_id else {}

    picked: list[tuple[Question, list[str], str]] = []
    for qid, row_fixes in by_id.items():
        row = rows.get(qid)
        q = row_to_question(row) if row is not None else None
        if q is None:
            result.rejected.extend((qid, "unknown_or_not_pending") for _ in row_fixes or [0])
            continue
        if not is_language_held(q):
            result.rejected.extend((qid, "not_language_held") for _ in row_fixes or [0])
            continue
        read = approval_fingerprint(_READ_GATE, {n: getattr(row, n) for n in VISIBLE_FIELDS})
        fields: list[str] = []
        for fix in row_fixes:
            if fix["field"] not in EDITABLE_TEXT:
                result.rejected.append((qid, f"field_not_editable:{fix['field']}"))
                continue
            setattr(q, fix["field"], fix["new"])
            fields.append(fix["field"])
        if fields or qid in unchanged_ids:
            picked.append((q, fields, read))
    picked = picked[:limit] if limit is not None else picked
    result.selected = [q for q, _, _ in picked]
    result.changes = {q.id: fields for q, fields, _ in picked}
    if not execute or not picked:
        return result

    gates = gates or QaGates(FactCheckBudget(engine), **(gate_options or {}))
    for start in range(0, len(picked), LANGUAGE_BATCH):
        chunk = picked[start : start + LANGUAGE_BATCH]
        questions = [q for q, _, _ in chunk]
        run = ImportResult(
            pending_reasons={q.id: GATES_NOT_RUN for q in questions},
            block_reasons={GATES_NOT_RUN: len(questions)},
        )
        await _run_gates(questions, run, gates, engine)
        result.checked += run.gates_checked
        for q, fields, read_fingerprint in chunk:
            unchanged = q.id in unchanged_ids
            result.unchanged_checked += unchanged
            if not await _write_fixed(engine, q, fields, read_fingerprint):
                reason = CHANGED_SINCE_READ
            elif q.review_status == "approved":
                result.approved += 1
                result.unchanged_approved += unchanged
                continue
            else:
                reason = run.pending_reasons[q.id]
            result.pending_reasons[reason] = result.pending_reasons.get(reason, 0) + 1
    result.factcheck_cost_cents = gates.cost_cents
    result.budget_reached = gates.budget_reached
    result.spot_checks = dict(gates.spot_checks)
    return result
