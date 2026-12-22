"""Repair of questions pulled for a claim in the explanation (#238 — question QA gates).

The 2026-12 subscription fact-check took 746 approved questions out of play
(`pending_review`, verdict in `provenance.extra.factcheck_subscription`). For
most of them the question and the answer held and only the explanation carried
a disputed claim. Founder 2026-12-20: remove or rewrite the disputed sentence
and check again instead of losing the question; 2026-12-22: repair them, on
the subscription.

Selected (`pulled_findings`): `pending_review`, not on any other hold, a
subscription verdict `fail` whose every finding is an explanation claim, in a
language whose checks can all run again here (en, sk, cs). A fault in the
question, the options or the answer is never selected.

Per row: the disputed claims are removed (`explanation_repair`, remove-only),
then the NEW text goes through the approval guards and the whole of gates-v2
in memory, exactly as the importer runs them (source quality, sk/cs language
gate, whole-question fact-check). Only a pass is written, in one transaction:
the explanation through `text_edit.write_question_text` (the trigger stales
the row's approved translations), then `approved` with the gate's stamps, so
the approval binds to exactly the text the gates read. Every write is guarded:
the row must still be pending, unheld and carry the text that was read.

A row whose repair does not pass is NOT written: it stays pulled with its old
text and the reason goes to the work list. Audit of a written repair:
`provenance.extra.explanation_repair_238`.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.corpus import explanation_repair as er
from app.corpus.factcheck_budget import FactCheckBudget
from app.corpus.importer import GATES_NOT_RUN, ImportResult, _run_gates
from app.corpus.qa_gates import GATES_KEY, LANGUAGE_BATCH, QaGates
from app.corpus.text_edit import (
    VISIBLE_FIELDS,
    approval_fingerprint,
    write_question_text,
)
from app.db import QuestionRow, question_to_row, row_to_question
from app.scoring.machine_approval import machine_approval_block_reason

logger = logging.getLogger(__name__)

PENDING = "pending_review"
SUBSCRIPTION_KEY = "factcheck_subscription"
AUDIT_KEY = "explanation_repair_238"
EDIT_REASON = "disputed explanation claim removed (#238)"
REWRITE_CONCURRENCY = 3
# Outcomes (item["state"]).
APPLIED = "approved"
NO_REWRITE = "no_rewrite"  # nothing but the answer would be left, or no usable reply
GUARD_HOLD = "guard_hold"  # a deterministic approval guard refused the new text
GATE_HOLD = "gate_hold"  # gates-v2 did not pass the new text
CHANGED = "changed_since_read"
FINAL_STATES = frozenset({APPLIED, NO_REWRITE, GUARD_HOLD, GATE_HOLD, CHANGED})


def pulled_findings(row: Any) -> list[str] | None:
    """The disputed explanation claims of a repairable pulled row, else `None`."""
    if row.review_status != PENDING or row.approval_revoked is not None:
        return None
    if row.language not in er._RECHECKABLE_LANGUAGES or row.pack_id is not None:
        return None
    record = ((row.provenance or {}).get("extra") or {}).get(SUBSCRIPTION_KEY)
    if not isinstance(record, dict) or record.get("verdict") != "fail":
        return None
    findings = [str(f) for f in record.get("findings") or []]
    if not (row.explanation or "").strip() or not er.explanation_only(findings):
        return None
    return findings


def _read_fingerprint(row: Any) -> str:
    return approval_fingerprint("", {n: getattr(row, n) for n in VISIBLE_FIELDS})


async def load_pulled(
    engine: AsyncEngine,
    *,
    ids: Sequence[str] | None = None,
    language: str | None = None,
) -> list[QuestionRow]:
    """SQL prefilter; `pulled_findings` makes the final decision."""
    verdict = QuestionRow.provenance[("extra", SUBSCRIPTION_KEY, "verdict")]
    stmt = select(QuestionRow).where(
        QuestionRow.review_status == PENDING, verdict.astext == "fail"
    )
    if ids is not None:
        stmt = stmt.where(QuestionRow.id.in_([uuid.UUID(i) for i in ids]))
    if language:
        stmt = stmt.where(QuestionRow.language == language)
    async with AsyncSession(engine) as session:
        rows = (
            await session.execute(stmt.order_by(QuestionRow.created_at, QuestionRow.id))
        ).scalars()
        return [r for r in rows if pulled_findings(r) is not None]


def _item(row: QuestionRow) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "language": row.language,
        "question": row.question,
        "correct_answer": row.correct_answer,
        "findings": pulled_findings(row),
        "before": row.explanation,
        "read_fingerprint": _read_fingerprint(row),
    }


async def _write_approved(
    engine: AsyncEngine, item: dict[str, Any], q: Any, actor: str
) -> bool:
    """Repaired explanation + approval in one transaction, only over the text
    that was read and only while the row is still pulled and unheld."""
    columns = [getattr(QuestionRow, n) for n in VISIBLE_FIELDS]
    qid = uuid.UUID(item["id"])
    async with engine.begin() as conn:
        now = (
            await conn.execute(
                select(
                    QuestionRow.review_status, QuestionRow.approval_revoked, *columns
                )
                .where(QuestionRow.id == qid)
                .with_for_update()
            )
        ).one_or_none()
        if (
            now is None
            or now.review_status != PENDING
            or now.approval_revoked is not None
            or _read_fingerprint(now) != item["read_fingerprint"]
        ):
            return False
        await write_question_text(
            conn,
            qid,
            reason=EDIT_REASON,
            actor=actor,
            text_fields={"explanation": item["after"]},
        )
        row = question_to_row(q)
        result = await conn.execute(
            update(QuestionRow)
            .where(QuestionRow.id == qid, QuestionRow.review_status == PENDING)
            .values(
                review_status="approved",
                reviewed_by=row.reviewed_by,
                reviewed_at=row.reviewed_at,
                provenance=row.provenance,
            )
        )
        return bool(result.rowcount)


async def repair_pulled(
    engine: AsyncEngine,
    *,
    execute: bool,
    actor: str,
    ids: Sequence[str] | None = None,
    language: str | None = None,
    limit: int | None = None,
    skip: frozenset[str] = frozenset(),
    gates: QaGates | None = None,
    gate_options: dict | None = None,
    repairer: er.ExplanationRepairer | None = None,
    on_item: Callable[[dict[str, Any]], None] = lambda item: None,
) -> list[dict[str, Any]]:
    """Select and, with `execute`, repair, gate and write the pulled rows.
    Returns one item per selected row (`state` set when executed); `skip`
    holds ids a previous run already finished (resume)."""
    rows = [
        r
        for r in await load_pulled(engine, ids=ids, language=language)
        if str(r.id) not in skip
    ]
    rows = rows[:limit] if limit is not None else rows
    items = [_item(r) for r in rows]
    if not execute or not rows:
        return items

    repairer = repairer or er.ExplanationRepairer()
    gates = gates or QaGates(FactCheckBudget(engine), **(gate_options or {}))
    slots = asyncio.Semaphore(REWRITE_CONCURRENCY)

    async def rewrite(row: QuestionRow, item: dict[str, Any]) -> None:
        async with slots:
            item["after"] = await repairer.rewrite(
                {
                    n: getattr(row, n)
                    for n in ("question", "correct_answer", "language", "explanation")
                },
                item["findings"],
            )

    for start in range(0, len(rows), LANGUAGE_BATCH):
        chunk = list(
            zip(
                rows[start : start + LANGUAGE_BATCH],
                items[start : start + LANGUAGE_BATCH],
            )
        )
        await asyncio.gather(*(rewrite(row, item) for row, item in chunk))
        picked = []
        for row, item in chunk:
            if not item["after"]:
                item["state"] = NO_REWRITE
                continue
            q = row_to_question(row)
            q.explanation = item["after"]
            q.review_status = PENDING
            # The deterministic approval guards read the explanation too; the
            # pipeline evidence was checked when the row was first approved.
            guard = machine_approval_block_reason(q, require_pipeline_evidence=False)
            if guard is not None:
                item.update(state=GUARD_HOLD, reason=guard)
                continue
            picked.append((item, q))
        if picked:
            questions = [q for _, q in picked]
            run = ImportResult(
                pending_reasons={q.id: GATES_NOT_RUN for q in questions},
                block_reasons={GATES_NOT_RUN: len(questions)},
            )
            await _run_gates(questions, run, gates, engine)
            for item, q in picked:
                record = q.generation_metadata.extra.get(GATES_KEY) or {}
                if q.review_status != "approved":
                    item.update(
                        state=GATE_HOLD,
                        reason=run.pending_reasons.get(q.id),
                        recheck_findings=(record.get("fact_check") or {}).get(
                            "findings", []
                        ),
                        hold_reasons=(record.get("fact_check") or {}).get(
                            "hold_reasons", []
                        ),
                    )
                    continue
                extra = dict(q.generation_metadata.extra)
                extra[AUDIT_KEY] = {
                    "original": item["before"],
                    "findings": item["findings"],
                    "model": repairer.model,
                    "version": er.REPAIR_VERSION,
                    "actor": actor,
                    "at": datetime.now(UTC).isoformat(),
                }
                q.generation_metadata = q.generation_metadata.model_copy(
                    update={"extra": extra}
                )
                item["state"] = (
                    APPLIED
                    if await _write_approved(engine, item, q, actor)
                    else CHANGED
                )
        for _, item in chunk:
            on_item(item)
    return items
