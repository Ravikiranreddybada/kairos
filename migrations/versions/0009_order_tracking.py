"""Store order and receipt timestamps on approval ledger entries."""

import sqlalchemy as sa
from alembic import op

revision = "0009_order_tracking"
down_revision = "0008_receipts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("proposals", sa.Column("ordered_at", sa.Double(), nullable=True))
    op.add_column("proposals", sa.Column("received_at", sa.Double(), nullable=True))


def downgrade() -> None:
    op.drop_column("proposals", "received_at")
    op.drop_column("proposals", "ordered_at")
