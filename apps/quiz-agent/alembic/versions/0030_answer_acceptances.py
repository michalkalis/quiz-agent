"""answer acceptances (#255 — question report, step 255.5: a point for an answer that was not accepted)

Revision ID: 0030_answer_acceptances
Revises: 0029_question_pulls
Create Date: 2026-12-09

Expand only: one new table, nothing existing changes.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0030_answer_acceptances"
down_revision: str | Sequence[str] | None = "0029_question_pulls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "answer_acceptances",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("account_id", sa.Text(), nullable=False),
        sa.Column("question_id", sa.Text(), nullable=False),
        sa.Column("session_id", sa.Text(), nullable=False),
        sa.Column("submitted_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "session_id",
            "question_id",
            name="uq_answer_acceptances_session_question",
        ),
    )


def downgrade() -> None:
    op.drop_table("answer_acceptances")
