"""Approval bound to the exact text (#238 — question QA gates, F5).

An approval is a verdict on one exact text. `write_question_text` is the one
function a script uses to change a stored question's visible text: it names the
reason, and the database trigger (migration f238a5b1c2d3) does the rest in the
same statement:

- an `approved` row whose visible text changes drops to `pending_review` and
  records why in `approval_revoked` (nothing is deleted, so it can go back);
- the approved sk/cs translations of a changed English row turn `stale` and
  leave `approved_languages`;
- `approval_fingerprint` is recomputed from the row's own text, so it can never
  describe text the row no longer carries.

The trigger, not this function, is the guarantee: a raw SQL edit gets the same
treatment, only with a generic reason. Gameplay is untouched: it already serves
`approved` rows only.

`approval_fingerprint` below is the Python twin of the SQL function
`question_approval_fingerprint` (offline checks, the regression set); a
Postgres test pins that both give the same hash.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select, text, update

from app.db.models.question import QuestionRow

# What the player sees: the question, its options, the answer and the
# explanation (`headline_answer` is the answer shown for an open question).
VISIBLE_FIELDS = (
    "question",
    "possible_answers",
    "correct_answer",
    "headline_answer",
    "explanation",
)
# Text a writer may change through this function. `alternative_answers` is not
# shown, but it is translated, so editing it stales the translations.
EDITABLE_TEXT = frozenset(VISIBLE_FIELDS) | {"alternative_answers"}
# The trigger owns these; letting a caller set them would defeat the binding.
TRIGGER_OWNED = frozenset(
    {"review_status", "approval_fingerprint", "approval_revoked", "approved_languages"}
)
# The gate label a translation's fingerprint carries (a question's is its
# `reviewed_by`, i.e. the machine gate version or the human reviewer).
TRANSLATION_GATE = "translation-gate"


def _jsonb_text(value: Any) -> str:
    """`value` as Postgres prints it from a `jsonb` (`jsonb::text`)."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return json.dumps(value)
    if isinstance(value, str):
        out = []
        for ch in value:
            if ch in '"\\':
                out.append("\\" + ch)
            elif ch in "\b\f\n\r\t":
                out.append(json.dumps(ch)[1:-1])
            elif ord(ch) < 0x20:
                out.append(f"\\u{ord(ch):04x}")
            else:
                out.append(ch)
        return '"' + "".join(out) + '"'
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_jsonb_text(v) for v in value) + "]"
    if isinstance(value, Mapping):
        # jsonb orders object keys by byte length, then bytewise.
        keys = sorted(value, key=lambda k: (len(k.encode()), k.encode()))
        return "{" + ", ".join(f"{_jsonb_text(k)}: {_jsonb_text(value[k])}" for k in keys) + "}"
    raise TypeError(f"not a JSON value: {type(value).__name__}")


def approval_fingerprint(gate: str | None, row: Mapping[str, Any]) -> str:
    """sha256 over the exact visible text plus the gate that approved it."""
    payload = [gate or ""] + [row.get(name) for name in VISIBLE_FIELDS]
    return hashlib.sha256(_jsonb_text(payload).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class TextEditResult:
    question_id: uuid.UUID
    status_before: str
    status_after: str
    revoked: dict | None

    @property
    def demoted(self) -> bool:
        """The edit took the approval away: the row stops playing until re-checked."""
        return self.status_before == "approved" and self.status_after != "approved"


async def write_question_text(
    conn: Any,
    question_id: uuid.UUID | str,
    *,
    reason: str,
    actor: str,
    text_fields: Mapping[str, Any],
    other_fields: Mapping[str, Any] | None = None,
) -> TextEditResult:
    """Change a question's text in the caller's transaction (`AsyncConnection`
    or `AsyncSession`); `other_fields` (embeddings, provenance) ride along.

    Raises on an unknown id, an empty reason, or a trigger-owned column.
    """
    if not reason.strip() or not actor.strip():
        raise ValueError("a text edit needs a reason and an actor")
    unknown = set(text_fields) - EDITABLE_TEXT
    if unknown:
        raise ValueError(f"not editable text: {sorted(unknown)}")
    owned = set(other_fields or {}) & (TRIGGER_OWNED | EDITABLE_TEXT)
    if owned:
        raise ValueError(f"not writable here: {sorted(owned)}")
    qid = uuid.UUID(str(question_id))
    before = (
        await conn.execute(
            select(QuestionRow.review_status)
            .where(QuestionRow.id == qid)
            .with_for_update()
        )
    ).scalar_one()
    # Transaction-local, read by the trigger; cleared after the statement so a
    # later write in the same transaction cannot borrow this reason.
    set_ctx = text(
        "SELECT set_config('quiz.text_edit_reason', :r, true), "
        "set_config('quiz.text_edit_actor', :a, true)"
    )
    await conn.execute(set_ctx, {"r": reason, "a": actor})
    after = (
        await conn.execute(
            update(QuestionRow)
            .where(QuestionRow.id == qid)
            .values(**text_fields, **(other_fields or {}))
            .returning(QuestionRow.review_status, QuestionRow.approval_revoked)
        )
    ).one()
    await conn.execute(set_ctx, {"r": "", "a": ""})
    revoked = after.approval_revoked if after.review_status != before else None
    return TextEditResult(qid, before, after.review_status, revoked)
