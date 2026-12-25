"""Monthly spend counter for the whole-question fact-check (#238 — question QA gates, F6).

Founder 2026-12-04: the new gates run on new questions only with a monthly
cap (default 10 USD). `qa_factcheck_spend` holds one row per paid fact-check
call: reserved with an estimate before the call, settled to the measured cost
after it. The sum per `month` is the spend so far, durable across restarts
and shared by the server and the generation machine.

Expand only: one new table, nothing existing changes, so the running build is
unaffected. Re-runnable: `IF NOT EXISTS` on the table and the index, so an
upgrade that stopped half way can simply run again.

Revision ID: a238f6c1d2e3
Revises: f238a5b1c2d3
Create Date: 2026-12-04
"""

from alembic import op

revision = "a238f6c1d2e3"
down_revision = "f238a5b1c2d3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS qa_factcheck_spend (
            id BIGSERIAL PRIMARY KEY,
            month VARCHAR(7) NOT NULL,
            question_id VARCHAR(64),
            model VARCHAR(64) NOT NULL,
            cost_cents DOUBLE PRECISION NOT NULL,
            settled BOOLEAN NOT NULL DEFAULT false,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_qa_factcheck_spend_month "
        "ON qa_factcheck_spend (month)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS qa_factcheck_spend")
