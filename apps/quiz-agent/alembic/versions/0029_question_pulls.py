"""question pulls (#255 — question report, step 255.4: pull after 3 reporters)

Revision ID: 0029_question_pulls
Revises: 0028_credit_voice_answer_key
Create Date: 2026-12-08

Expand only: one new table, nothing existing changes.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0029_question_pulls"
down_revision: str | Sequence[str] | None = "0028_credit_voice_answer_key"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "question_pulls",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("question_id", sa.Text(), nullable=False),
        sa.Column("pulled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason_counts", postgresql.JSONB(), nullable=False),
        sa.Column("reporter_count", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "uq_question_pulls_active",
        "question_pulls",
        ["question_id"],
        unique=True,
        postgresql_where=sa.text("status <> 'returned'"),
    )


def downgrade() -> None:
    op.drop_index("uq_question_pulls_active", table_name="question_pulls")
    op.drop_table("question_pulls")
