"""Rating batches get a secret link, an expiry and a closed state (#266).

Until now the batch id was also the URL secret of the rating page, and it never
stopped working. The id is an analysis key that belongs in exports and docs, so
the link now carries its own secret (only its hash is stored here).

Additive and nullable on purpose: batches that already exist keep NULL in
`link_token_hash`, which no link can match, so every previously shared link
stops working without touching a single row. The previous build ignores the new
columns, so the migration can run before the swap.

Revision ID: e266c1a7d4b9
Revises: a238f6c1d2e3
Create Date: 2026-12-25
"""

from alembic import op

revision = "e266c1a7d4b9"
down_revision = "a238f6c1d2e3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # IF NOT EXISTS: re-runnable when the schema is ahead of the stamped revision.
    op.execute(
        """
        ALTER TABLE rating_batches
            ADD COLUMN IF NOT EXISTS link_token_hash VARCHAR(64),
            ADD COLUMN IF NOT EXISTS link_expires_at TIMESTAMP WITH TIME ZONE,
            ADD COLUMN IF NOT EXISTS closed_at TIMESTAMP WITH TIME ZONE
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_rating_batches_link_token_hash "
        "ON rating_batches (link_token_hash)"
    )


def downgrade() -> None:
    op.drop_index("ix_rating_batches_link_token_hash", table_name="rating_batches")
    op.drop_column("rating_batches", "closed_at")
    op.drop_column("rating_batches", "link_expires_at")
    op.drop_column("rating_batches", "link_token_hash")
