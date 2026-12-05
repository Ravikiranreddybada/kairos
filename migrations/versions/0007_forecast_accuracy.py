"""Served forecast history and realised accuracy.

Revision ID: 0007_forecast_accuracy
Revises: 0006_rag_pgvector
"""
import sqlalchemy as sa
from alembic import op

revision = "0007_forecast_accuracy"
down_revision = "0006_rag_pgvector"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table("fact_forecast_history", sa.Column("tenant_id", sa.Text, nullable=False), sa.Column("date", sa.Date, nullable=False), sa.Column("store_id", sa.Text, nullable=False), sa.Column("sku_id", sa.Text, nullable=False), sa.Column("yhat", sa.Float, nullable=False), sa.Column("lo", sa.Float, nullable=False), sa.Column("hi", sa.Float, nullable=False), sa.Column("model", sa.Text, nullable=False), sa.Column("run_id", sa.Text, nullable=False), sa.Column("made_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")))
    op.create_table("forecast_accuracy", sa.Column("tenant_id", sa.Text, nullable=False), sa.Column("run_id", sa.Text, nullable=False), sa.Column("store_id", sa.Text, nullable=False), sa.Column("sku_id", sa.Text, nullable=False), sa.Column("actual", sa.Float), sa.Column("abs_error", sa.Float), sa.Column("bias", sa.Float), sa.Column("coverage", sa.Float), sa.Column("observations", sa.Integer), sa.Column("wape", sa.Float))
    for table in ("fact_forecast_history", "forecast_accuracy"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_isolation ON {table} USING (tenant_id = current_setting('kairos.tenant_id', true)) WITH CHECK (tenant_id = current_setting('kairos.tenant_id', true))")

def downgrade() -> None:
    op.drop_table("forecast_accuracy")
    op.drop_table("fact_forecast_history")
