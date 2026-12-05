"""Purchase-order receipts, for lead-time estimation.

Revision ID: 0008_receipts
Revises: 0007_forecast_accuracy
"""

import sqlalchemy as sa
from alembic import op

revision = "0008_receipts"
down_revision = "0007_forecast_accuracy"
branch_labels = None
depends_on = None

SESSION_TENANT = "coalesce(nullif(current_setting('kairos.tenant_id', true), ''), 'default')"


def upgrade() -> None:
    op.create_table(
        "fact_receipts",
        sa.Column("tenant_id", sa.Text, nullable=False, server_default=sa.text(SESSION_TENANT)),
        sa.Column("po_id", sa.Text, nullable=False),
        sa.Column("supplier_id", sa.Text, nullable=False),
        sa.Column("po_date", sa.Date, nullable=False),
        sa.Column("receipt_date", sa.Date, nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "po_id"),
    )
    op.execute("ALTER TABLE fact_receipts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE fact_receipts FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON fact_receipts "
        "USING (tenant_id = current_setting('kairos.tenant_id', true)) "
        "WITH CHECK (tenant_id = current_setting('kairos.tenant_id', true))"
    )


def downgrade() -> None:
    op.drop_table("fact_receipts")
