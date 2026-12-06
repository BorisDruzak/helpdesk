"""Persist the VK Teams event cursor and bot health."""

from alembic import op
import sqlalchemy as sa


revision = "164"
down_revision = "163"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "vk_teams_bot_state",
        sa.Column("bot_id", sa.String(128), primary_key=True),
        sa.Column("last_event_id", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("last_poll_at", sa.DateTime(timezone=True)),
        sa.Column("last_error_at", sa.DateTime(timezone=True)),
        sa.Column("last_error_code", sa.String(48)),
    )


def downgrade():
    op.drop_table("vk_teams_bot_state")
