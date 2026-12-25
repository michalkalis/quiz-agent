"""`generation_orders.factcheck_passed_count` / `factcheck_dropped_count` (#256.3).

How many questions the web fact-check let through and how many it dropped,
summed over the whole order (batches, top-up rounds, retries). The finished
pack screen in the app says "we checked N questions, dropped M" from them.

Nullable, no default: NULL = an order from before the counts, which shows
nothing in the app.

Revision ID: d256a3c4e5f6
Revises: c236a0b1d2e3
Create Date: 2026-12-03
"""

import sqlalchemy as sa
from alembic import op

revision = "d256a3c4e5f6"
down_revision = "c236a0b1d2e3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "generation_orders",
        sa.Column("factcheck_passed_count", sa.Integer(), nullable=True),
    )
    op.add_column(
        "generation_orders",
        sa.Column("factcheck_dropped_count", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("generation_orders", "factcheck_dropped_count")
    op.drop_column("generation_orders", "factcheck_passed_count")
