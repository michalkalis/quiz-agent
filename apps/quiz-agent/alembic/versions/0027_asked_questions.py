"""asked questions (#256 — differentiation from AI assistants: server remembers asked questions)

Revision ID: 0027_asked_questions
Revises: 0026_question_reports
Create Date: 2026-12-03

Expand only: one new table, nothing existing changes.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0027_asked_questions"
down_revision: Union[str, Sequence[str], None] = "0026_question_reports"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "asked_questions",
        sa.Column("subject_id", sa.Text(), nullable=False),
        sa.Column("question_id", sa.Text(), nullable=False),
        sa.Column("asked_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("subject_id", "question_id"),
    )
    op.create_index(
        "ix_asked_questions_subject_asked",
        "asked_questions",
        ["subject_id", "asked_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_asked_questions_subject_asked", table_name="asked_questions")
    op.drop_table("asked_questions")
