"""Create the baseline schema for optional PostgreSQL storage.

Revision ID: 0001_baseline
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("dim_store", sa.Column("store_id", sa.Text), sa.Column("region", sa.Text),
                    sa.Column("size_factor", sa.Float))
    op.create_table("dim_sku", sa.Column("sku_id", sa.Text), sa.Column("category", sa.Text),
                    sa.Column("supplier_id", sa.Text), sa.Column("base_price", sa.Float),
                    sa.Column("unit_cost", sa.Float), sa.Column("holding_cost_rate_annual", sa.Float),
                    sa.Column("base_demand", sa.Float), sa.Column("is_intermittent", sa.Boolean))
    op.create_table("dim_supplier", sa.Column("supplier_id", sa.Text), sa.Column("name", sa.Text),
                    sa.Column("lead_time_mean_days", sa.Float), sa.Column("lead_time_std_days", sa.Float),
                    sa.Column("moq_units", sa.BigInteger), sa.Column("on_time_rate", sa.Float))
    op.create_table("fact_sales", sa.Column("date", sa.DateTime), sa.Column("store_id", sa.Text),
                    sa.Column("sku_id", sa.Text), sa.Column("units_sold", sa.BigInteger),
                    sa.Column("price", sa.Float), sa.Column("on_promo", sa.Boolean),
                    sa.Column("stockout", sa.Boolean))
    op.create_table("fact_inventory", sa.Column("store_id", sa.Text), sa.Column("sku_id", sa.Text),
                    sa.Column("as_of", sa.DateTime), sa.Column("on_hand_units", sa.BigInteger),
                    sa.Column("on_order_units", sa.BigInteger))
    op.create_table("fact_forecast", sa.Column("date", sa.DateTime), sa.Column("store_id", sa.Text),
                    sa.Column("sku_id", sa.Text), sa.Column("yhat", sa.Float), sa.Column("lo", sa.Float),
                    sa.Column("hi", sa.Float), sa.Column("model", sa.Text), sa.Column("run_id", sa.Text))
    op.create_table("fact_forecast_hierarchy", sa.Column("date", sa.DateTime), sa.Column("node", sa.Text),
                    sa.Column("yhat", sa.Float), sa.Column("run_id", sa.Text))
    op.create_table("proposals", sa.Column("id", sa.Text, primary_key=True),
                    sa.Column("created_at", sa.Float), sa.Column("store_id", sa.Text),
                    sa.Column("sku_id", sa.Text), sa.Column("run_id", sa.Text),
                    sa.Column("proposed_by", sa.Text), sa.Column("recommended_qty", sa.Float),
                    sa.Column("snapshot", sa.Text), sa.Column("status", sa.Text),
                    sa.Column("final_qty", sa.Float), sa.Column("decided_by", sa.Text),
                    sa.Column("reason", sa.Text), sa.Column("decided_at", sa.Float),
                    sa.Column("actual_demand", sa.Float), sa.Column("outcome_at", sa.Float))
    op.create_index("ix_prop", "proposals", ["store_id", "sku_id", "created_at"])
    op.create_table("audit", sa.Column("seq", sa.Integer, primary_key=True, autoincrement=True),
                    sa.Column("ts", sa.Float), sa.Column("proposal_id", sa.Text),
                    sa.Column("action", sa.Text), sa.Column("actor", sa.Text),
                    sa.Column("data", sa.Text), sa.Column("prev_hash", sa.Text), sa.Column("hash", sa.Text))
    op.create_table("turns", sa.Column("session_id", sa.Text), sa.Column("ts", sa.Float),
                    sa.Column("question", sa.Text), sa.Column("answer", sa.Text))
    op.create_index("ix_turns", "turns", ["session_id", "ts"])
    op.create_table("prefs", sa.Column("session_id", sa.Text, primary_key=True),
                    sa.Column("key", sa.Text, primary_key=True), sa.Column("value", sa.Text))


def downgrade() -> None:
    op.drop_table("prefs")
    op.drop_index("ix_turns", table_name="turns")
    op.drop_table("turns")
    op.drop_table("audit")
    op.drop_index("ix_prop", table_name="proposals")
    op.drop_table("proposals")
    for table in ("fact_forecast_hierarchy", "fact_forecast", "fact_inventory", "fact_sales",
                  "dim_supplier", "dim_sku", "dim_store"):
        op.drop_table(table)
