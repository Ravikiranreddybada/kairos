"""Idempotency keys for mutating routes (used when Redis is not configured).

Revision ID: 0004_idempotency
Revises: 0003_tenancy
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_idempotency"
down_revision = "0003_tenancy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "idempotency_keys",
        sa.Column("tenant_id", sa.Text, primary_key=True),
        sa.Column("key_hash", sa.Text, primary_key=True),
        sa.Column("fingerprint", sa.Text, nullable=False),
        sa.Column("token", sa.Text, nullable=False),
        sa.Column("status_code", sa.Integer),
        sa.Column("body", sa.Text),
        sa.Column("expires_at", sa.Float, nullable=False),
    )
    op.execute("ALTER TABLE idempotency_keys ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE idempotency_keys FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON idempotency_keys "
        "USING (tenant_id = current_setting('kairos.tenant_id', true)) "
        "WITH CHECK (tenant_id = current_setting('kairos.tenant_id', true))"
    )


def downgrade() -> None:
    op.drop_table("idempotency_keys")
