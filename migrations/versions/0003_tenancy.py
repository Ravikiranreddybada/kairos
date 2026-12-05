"""Multi-tenancy: tenant id on every tenant table, enforced by row-level security.

Existing rows are backfilled to the ``default`` tenant. ``api_keys`` and
``tenants`` carry no policy: a key is looked up before its tenant is known
(ADR-0029).

Revision ID: 0003_tenancy
Revises: 0002_api_keys
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_tenancy"
down_revision = "0002_api_keys"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "dim_store", "dim_sku", "dim_supplier", "fact_sales", "fact_inventory",
    "fact_forecast", "fact_forecast_hierarchy", "proposals", "audit", "turns", "prefs",
)
# Rows written without a tenant setting fail the policy's WITH CHECK; the fallback only
# applies to roles that bypass row-level security (migrations, local test superuser).
SESSION_TENANT = "coalesce(nullif(current_setting('kairos.tenant_id', true), ''), 'default')"


def upgrade() -> None:
    op.create_table(
        "tenants",
        sa.Column("id", sa.Text, primary_key=True),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("created_at", sa.Float, nullable=False),
    )
    op.execute(
        "INSERT INTO tenants(id, name, created_at) "
        "VALUES ('default', 'default', extract(epoch FROM now()))"
    )
    op.execute(
        "INSERT INTO tenants(id, name, created_at) "
        "SELECT DISTINCT tenant_id, tenant_id, extract(epoch FROM now()) FROM api_keys "
        "ON CONFLICT (id) DO NOTHING"
    )

    for table in TENANT_TABLES:
        op.add_column(table, sa.Column("tenant_id", sa.Text, nullable=False, server_default="default"))
        op.execute(f"ALTER TABLE {table} ALTER COLUMN tenant_id SET DEFAULT {SESSION_TENANT}")

    op.drop_constraint("prefs_pkey", "prefs", type_="primary")
    op.create_primary_key("prefs_pkey", "prefs", ["tenant_id", "session_id", "key"])
    op.drop_index("ix_turns", table_name="turns")
    op.create_index("ix_turns", "turns", ["tenant_id", "session_id", "ts"])
    op.drop_index("ix_prop", table_name="proposals")
    op.create_index("ix_prop", "proposals", ["tenant_id", "store_id", "sku_id", "created_at"])
    op.create_index("ix_audit_tenant", "audit", ["tenant_id", "seq"])
    op.create_index("ix_sales_tenant", "fact_sales", ["tenant_id", "store_id", "sku_id", "date"])
    op.create_index("ix_forecast_tenant", "fact_forecast", ["tenant_id", "store_id", "sku_id", "date"])

    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (tenant_id = current_setting('kairos.tenant_id', true)) "
            "WITH CHECK (tenant_id = current_setting('kairos.tenant_id', true))"
        )


def downgrade() -> None:
    bind = op.get_bind()
    for table in TENANT_TABLES:
        op.execute(f"DROP POLICY tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    # Dropping the column would merge every tenant's rows into one shared dataset.
    for table in TENANT_TABLES:
        others = bind.execute(
            sa.text(f"SELECT count(*) FROM {table} WHERE tenant_id <> 'default'")
        ).scalar_one()
        if others:
            raise RuntimeError(
                f"{table} holds {others} rows of other tenants; export or delete them before downgrading"
            )

    op.drop_index("ix_forecast_tenant", table_name="fact_forecast")
    op.drop_index("ix_sales_tenant", table_name="fact_sales")
    op.drop_index("ix_audit_tenant", table_name="audit")
    op.drop_index("ix_prop", table_name="proposals")
    op.create_index("ix_prop", "proposals", ["store_id", "sku_id", "created_at"])
    op.drop_index("ix_turns", table_name="turns")
    op.create_index("ix_turns", "turns", ["session_id", "ts"])
    op.drop_constraint("prefs_pkey", "prefs", type_="primary")
    op.create_primary_key("prefs_pkey", "prefs", ["session_id", "key"])
    for table in TENANT_TABLES:
        op.drop_column(table, "tenant_id")
    op.drop_table("tenants")
