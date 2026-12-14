"""Tenant-scoped planner settings per inventory series."""

import sqlalchemy as sa
from alembic import op

revision = "0010_policy_overrides"
down_revision = "0009_order_tracking"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "policy_overrides",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("store_id", sa.Text(), nullable=False),
        sa.Column("sku_id", sa.Text(), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "store_id", "sku_id"),
    )
    op.execute("ALTER TABLE policy_overrides ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE policy_overrides FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON policy_overrides "
        "USING (tenant_id = current_setting('kairos.tenant_id', true)) "
        "WITH CHECK (tenant_id = current_setting('kairos.tenant_id', true))"
    )


def downgrade() -> None:
    op.drop_table("policy_overrides")
