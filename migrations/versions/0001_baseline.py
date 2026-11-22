"""Baseline: every table that exists today.

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TABLES = (
    "dim_store", "dim_sku", "dim_supplier", "fact_sales", "fact_inventory",
    "fact_forecast", "fact_forecast_hierarchy", "proposals", "audit", "turns", "prefs",
)


def upgrade() -> None:
    op.create_table(
        "dim_store",
        sa.Column("store_id", sa.Text, primary_key=True),
        sa.Column("region", sa.Text),
        sa.Column("size_factor", sa.Float),
    )
    op.create_table(
        "dim_supplier",
        sa.Column("supplier_id", sa.Text, primary_key=True),
        sa.Column("name", sa.Text),
        sa.Column("lead_time_mean_days", sa.Float),
        sa.Column("lead_time_std_days", sa.Float),
        sa.Column("moq_units", sa.Integer),
        sa.Column("on_time_rate", sa.Float),
    )
    op.create_table(
        "dim_sku",
        sa.Column("sku_id", sa.Text, primary_key=True),
        sa.Column("category", sa.Text),
        sa.Column("supplier_id", sa.Text, sa.ForeignKey("dim_supplier.supplier_id")),
        sa.Column("base_price", sa.Float),
        sa.Column("unit_cost", sa.Float),
        sa.Column("holding_cost_rate_annual", sa.Float),
        sa.Column("base_demand", sa.Float),
        sa.Column("is_intermittent", sa.Boolean),
    )
    op.create_table(
        "fact_sales",
        sa.Column("date", sa.Date, nullable=False),
        sa.Column("store_id", sa.Text, nullable=False),
        sa.Column("sku_id", sa.Text, nullable=False),
        sa.Column("units_sold", sa.Integer),
        sa.Column("price", sa.Float),
        sa.Column("on_promo", sa.Boolean),
        sa.Column("stockout", sa.Boolean),
        sa.PrimaryKeyConstraint("date", "store_id", "sku_id"),
    )
    op.create_table(
        "fact_inventory",
        sa.Column("store_id", sa.Text, nullable=False),
        sa.Column("sku_id", sa.Text, nullable=False),
        sa.Column("as_of", sa.Date, nullable=False),
        sa.Column("on_hand_units", sa.Integer),
        sa.Column("on_order_units", sa.Integer),
        sa.PrimaryKeyConstraint("store_id", "sku_id", "as_of"),
    )
    op.create_table(
        "fact_forecast",
        sa.Column("date", sa.Date, nullable=False),
        sa.Column("store_id", sa.Text, nullable=False),
        sa.Column("sku_id", sa.Text, nullable=False),
        sa.Column("yhat", sa.Float),
        sa.Column("lo", sa.Float),
        sa.Column("hi", sa.Float),
        sa.Column("model", sa.Text),
        sa.Column("run_id", sa.Text),
        sa.PrimaryKeyConstraint("date", "store_id", "sku_id"),
    )
    op.create_table(
        "fact_forecast_hierarchy",
        sa.Column("date", sa.Date, nullable=False),
        sa.Column("node", sa.Text, nullable=False),
        sa.Column("yhat", sa.Float),
        sa.Column("run_id", sa.Text),
        sa.PrimaryKeyConstraint("date", "node"),
    )
    op.create_table(
        "proposals",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("created_at", sa.Float),
        sa.Column("store_id", sa.Text),
        sa.Column("sku_id", sa.Text),
        sa.Column("run_id", sa.Text),
        sa.Column("proposed_by", sa.Text),
        sa.Column("recommended_qty", sa.Float),
        sa.Column("snapshot", sa.Text),
        sa.Column("status", sa.Text),
        sa.Column("final_qty", sa.Float),
        sa.Column("decided_by", sa.Text),
        sa.Column("reason", sa.Text),
        sa.Column("decided_at", sa.Float),
        sa.Column("actual_demand", sa.Float),
        sa.Column("outcome_at", sa.Float),
    )
    op.create_index("ix_prop", "proposals", ["store_id", "sku_id", "created_at"])
    op.create_table(
        "audit",
        sa.Column("seq", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("ts", sa.Float),
        sa.Column("proposal_id", sa.Text),
        sa.Column("action", sa.Text),
        sa.Column("actor", sa.Text),
        sa.Column("data", sa.Text),
        sa.Column("prev_hash", sa.Text),
        sa.Column("hash", sa.Text),
    )
    op.create_table(
        "turns",
        sa.Column("session_id", sa.Text),
        sa.Column("ts", sa.Float),
        sa.Column("question", sa.Text),
        sa.Column("answer", sa.Text),
    )
    op.create_index("ix_turns", "turns", ["session_id", "ts"])
    op.create_table(
        "prefs",
        sa.Column("session_id", sa.Text, nullable=False),
        sa.Column("key", sa.Text, nullable=False),
        sa.Column("value", sa.Text),
        sa.PrimaryKeyConstraint("session_id", "key"),
    )


def downgrade() -> None:
    op.drop_index("ix_turns", table_name="turns")
    op.drop_index("ix_prop", table_name="proposals")
    # dim_sku references dim_supplier, so drop it first.
    for name in ("dim_sku", "dim_supplier", *[t for t in reversed(TABLES) if t not in ("dim_sku", "dim_supplier")]):
        op.drop_table(name)
