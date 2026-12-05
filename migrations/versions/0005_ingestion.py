"""Ingestion run log and quarantine for rejected rows.

Revision ID: 0005_ingestion
Revises: 0004_idempotency
"""

import sqlalchemy as sa
from alembic import op

revision = "0005_ingestion"
down_revision = "0004_idempotency"
branch_labels = None
depends_on = None

SESSION_TENANT = "coalesce(nullif(current_setting('kairos.tenant_id', true), ''), 'default')"


def upgrade() -> None:
    op.create_table(
        "ingest_runs",
        sa.Column("run_id", sa.Text, primary_key=True),
        sa.Column("tenant_id", sa.Text, nullable=False, server_default=sa.text(SESSION_TENANT)),
        sa.Column("connector", sa.Text, nullable=False),
        sa.Column("source", sa.Text, nullable=False),
        sa.Column("table_name", sa.Text, nullable=False),
        sa.Column("file_hash", sa.Text, nullable=False),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("rows_read", sa.BigInteger, nullable=False),
        sa.Column("rows_loaded", sa.BigInteger, nullable=False),
        sa.Column("rows_quarantined", sa.BigInteger, nullable=False),
        sa.Column("started_at", sa.Float, nullable=False),
        sa.Column("finished_at", sa.Float, nullable=False),
        sa.Column("error", sa.Text),
    )
    # One successful load per file content: concurrent duplicates fail at commit.
    op.create_index(
        "ux_ingest_succeeded",
        "ingest_runs",
        ["tenant_id", "table_name", "file_hash"],
        unique=True,
        postgresql_where=sa.text("status = 'succeeded'"),
    )
    op.create_table(
        "quarantine",
        sa.Column("tenant_id", sa.Text, nullable=False, server_default=sa.text(SESSION_TENANT)),
        sa.Column("run_id", sa.Text, nullable=False),
        sa.Column("table_name", sa.Text, nullable=False),
        sa.Column("source_file", sa.Text, nullable=False),
        sa.Column("row_number", sa.BigInteger, nullable=False),
        sa.Column("reasons", sa.Text, nullable=False),
        sa.Column("payload", sa.Text, nullable=False),
        sa.Column("created_at", sa.Float, nullable=False),
    )
    op.create_index("ix_quarantine_run", "quarantine", ["tenant_id", "run_id"])
    for table in ("ingest_runs", "quarantine"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (tenant_id = current_setting('kairos.tenant_id', true)) "
            "WITH CHECK (tenant_id = current_setting('kairos.tenant_id', true))"
        )


def downgrade() -> None:
    op.drop_table("quarantine")
    op.drop_table("ingest_runs")
