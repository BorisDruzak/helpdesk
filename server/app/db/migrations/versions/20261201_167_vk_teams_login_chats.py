"""Persist one login prompt and the pending menu for a private VK Teams chat."""

import sqlalchemy as sa
from alembic import op


revision = "167"
down_revision = "166"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "vk_teams_login_chats",
        sa.Column("bot_id", sa.String(128), primary_key=True),
        sa.Column("vk_user_id", sa.String(255), primary_key=True),
        sa.Column("chat_id", sa.String(255), primary_key=True),
        sa.Column("prompt_message_id", sa.String(255)),
        sa.Column("menu_link_id", sa.String(32), sa.ForeignKey("vk_teams_account_links.id", ondelete="SET NULL")),
        sa.Column("menu_due_at", sa.DateTime(timezone=True)),
        sa.Column("menu_delivered", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index(
        "ix_vk_teams_login_chats_due", "vk_teams_login_chats", ["bot_id", "menu_due_at"],
        postgresql_where=sa.text("menu_link_id IS NOT NULL"),
    )


def downgrade():
    op.drop_table("vk_teams_login_chats")
