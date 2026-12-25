"""voice-answer key on credit_ledger (#256 — differentiation from AI assistants, task 256.5b)

Revision ID: 0028_credit_voice_answer_key
Revises: 0027_asked_questions
Create Date: 2026-12-03

On the voice-only model a voice answer past the monthly allowance spends one
pack credit. The debit row carries the answer's key (``voice_answer:<session>:
<question>``) under a partial unique index, so one answer can never be debited
twice, even after the daily purge of the ``usage_counters`` markers.

Expand only: one nullable column (no backfill, old rows stay NULL) and one
partial unique index over the non-NULL values.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028_credit_voice_answer_key"
down_revision: str | Sequence[str] | None = "0027_asked_questions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "credit_ledger", sa.Column("voice_answer_key", sa.Text(), nullable=True)
    )
    op.create_index(
        "ix_credit_ledger_voice_answer_key",
        "credit_ledger",
        ["voice_answer_key"],
        unique=True,
        postgresql_where=sa.text("voice_answer_key IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_credit_ledger_voice_answer_key", table_name="credit_ledger")
    op.drop_column("credit_ledger", "voice_answer_key")
