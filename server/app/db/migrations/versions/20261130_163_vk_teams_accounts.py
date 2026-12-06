"""Persist VK Teams account bindings, browser authority and activity."""

from alembic import op
import sqlalchemy as sa


revision = "163"
down_revision = "162"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "vk_teams_account_links",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("bot_id", sa.String(128), nullable=False),
        sa.Column("vk_user_id", sa.String(255), nullable=False),
        sa.Column("chat_id", sa.String(255), nullable=False),
        sa.Column("user_login", sa.String(100), sa.ForeignKey("ui_users.user_login", ondelete="CASCADE"), nullable=False),
        sa.Column("person_id", sa.String(36)),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
    )
    active = sa.text("revoked_at IS NULL")
    op.create_index("uq_vk_teams_active_user", "vk_teams_account_links", ["bot_id", "vk_user_id"], unique=True, postgresql_where=active)
    op.create_index("uq_vk_teams_active_login", "vk_teams_account_links", ["bot_id", "user_login"], unique=True, postgresql_where=active)
    op.create_table(
        "vk_teams_browser_sessions",
        sa.Column("token_hash", sa.String(64), sa.ForeignKey("ui_tokens.token_hash", ondelete="CASCADE"), primary_key=True),
        sa.Column("link_id", sa.String(32), sa.ForeignKey("vk_teams_account_links.id", ondelete="CASCADE"), nullable=False),
    )
    op.create_index("ix_vk_teams_browser_sessions_link_id", "vk_teams_browser_sessions", ["link_id"])
    op.create_table(
        "vk_teams_activity",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("bot_id", sa.String(128), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("action", sa.String(48), nullable=False),
        sa.Column("outcome", sa.String(24), nullable=False),
        sa.Column("error_code", sa.String(48)),
        sa.Column("user_login", sa.String(100)),
        sa.Column("event_id", sa.BigInteger()),
    )
    op.create_index("ix_vk_teams_activity_bot_time", "vk_teams_activity", ["bot_id", "at", "id"])


def downgrade():
    connection = op.get_bind()
    if connection.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM vk_teams_account_links)")):
        raise RuntimeError("Cannot downgrade while VK Teams account history exists")
    if connection.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM vk_teams_activity)")):
        raise RuntimeError("Cannot downgrade while VK Teams activity exists")
    op.drop_table("vk_teams_activity")
    op.drop_table("vk_teams_browser_sessions")
    op.drop_table("vk_teams_account_links")
