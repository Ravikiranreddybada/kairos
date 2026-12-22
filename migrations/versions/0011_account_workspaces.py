"""Durable workspace names and forecast registry objects."""

import sqlalchemy as sa
from alembic import op

revision = "0011_account_workspaces"
down_revision = "0010_policy_overrides"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "account_workspaces",
        sa.Column("tenant_id", sa.Text(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
    )
    op.create_table(
        "forecast_artifacts",
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("object_key", sa.Text(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.PrimaryKeyConstraint("tenant_id", "object_key"),
    )
    for table in ("account_workspaces", "forecast_artifacts"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (tenant_id = current_setting('kairos.tenant_id', true)) "
            "WITH CHECK (tenant_id = current_setting('kairos.tenant_id', true))"
        )


def downgrade() -> None:
    op.drop_table("forecast_artifacts")
    op.drop_table("account_workspaces")
