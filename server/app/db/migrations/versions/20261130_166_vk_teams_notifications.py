"""Persist VK Teams notification delivery alongside requester events."""

import sqlalchemy as sa
from alembic import op


revision = "166"
down_revision = "165"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "vk_teams_notifications",
        sa.Column("notification_id", sa.BigInteger(), sa.ForeignKey("ticket_notifications.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("link_id", sa.String(32), sa.ForeignKey("vk_teams_account_links.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("bot_id", sa.String(128), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_vk_teams_notifications_due", "vk_teams_notifications", ["bot_id", "status", "due_at"])


def downgrade():
    op.drop_table("vk_teams_notifications")
