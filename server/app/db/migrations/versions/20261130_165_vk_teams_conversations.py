"""Persist per-link chat navigation and the pinned Studio session."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB


revision = "165"
down_revision = "164"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "vk_teams_conversations",
        sa.Column("link_id", sa.String(32), sa.ForeignKey("vk_teams_account_links.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("scenario_session_id", sa.String(36), sa.ForeignKey("request_studio_sessions.id", ondelete="SET NULL")),
        sa.Column("state", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
    )


def downgrade():
    op.drop_table("vk_teams_conversations")
