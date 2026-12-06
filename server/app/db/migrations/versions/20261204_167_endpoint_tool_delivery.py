"""Add retained Endpoint delivery snapshot to Helpdesk module runs."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "167_endpoint_tool_delivery"
down_revision = "166"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("endpoint_tool_runs", sa.Column("delivery_snapshot_json", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("endpoint_tool_runs", "delivery_snapshot_json")
