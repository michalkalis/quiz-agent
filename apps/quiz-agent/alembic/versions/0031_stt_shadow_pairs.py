"""stt shadow pairs (beta shadow comparison of OpenAI and ElevenLabs answer recognition)

Revision ID: 0031_stt_shadow_pairs
Revises: 0030_answer_acceptances
Create Date: 2026-12-10

Expand only: one new table, nothing existing changes.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0031_stt_shadow_pairs"
down_revision: str | Sequence[str] | None = "0030_answer_acceptances"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "stt_shadow_pairs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("session_id", sa.Text(), nullable=False),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("question_id", sa.Text(), nullable=True),
        sa.Column("language", sa.Text(), nullable=True),
        sa.Column("app_version", sa.Text(), nullable=True),
        sa.Column("build_channel", sa.Text(), nullable=False),
        sa.Column("audio_ms", sa.Integer(), nullable=True),
        sa.Column("voice_sample_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("openai_text", sa.Text(), nullable=True),
        sa.Column("openai_ms", sa.Integer(), nullable=True),
        sa.Column("openai_empty", sa.Boolean(), nullable=False),
        sa.Column("openai_correct", sa.Boolean(), nullable=True),
        sa.Column("scribe_model", sa.Text(), nullable=False),
        sa.Column("scribe_source", sa.Text(), nullable=False),
        sa.Column("scribe_status", sa.Text(), nullable=False),
        sa.Column("scribe_text", sa.Text(), nullable=True),
        sa.Column("scribe_ms", sa.Integer(), nullable=True),
        sa.Column("scribe_language", sa.Text(), nullable=True),
        sa.Column("scribe_empty", sa.Boolean(), nullable=True),
        sa.Column("scribe_correct", sa.Boolean(), nullable=True),
        sa.Column("scribe_judge", sa.Text(), nullable=True),
    )
    op.create_index(
        "ix_stt_shadow_pairs_created_at", "stt_shadow_pairs", ["created_at"]
    )
    op.create_index("ix_stt_shadow_pairs_user_id", "stt_shadow_pairs", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_stt_shadow_pairs_user_id", table_name="stt_shadow_pairs")
    op.drop_index("ix_stt_shadow_pairs_created_at", table_name="stt_shadow_pairs")
    op.drop_table("stt_shadow_pairs")
