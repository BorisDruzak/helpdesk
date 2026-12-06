"""Persist one-use VK Teams login handoffs."""

import sqlalchemy as sa
from alembic import op


revision = "162"
down_revision = "161"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "vk_teams_login_intents",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("bot_id", sa.String(128), nullable=False),
        sa.Column("browser_hash", sa.String(64)),
        sa.Column("proof_hash", sa.String(64)),
        sa.Column("vk_user_id", sa.String(255)),
        sa.Column("chat_id", sa.String(255)),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "(proof_hash IS NULL AND vk_user_id IS NULL AND chat_id IS NULL AND consumed_at IS NULL) OR "
            "(proof_hash IS NOT NULL AND vk_user_id IS NOT NULL AND chat_id IS NOT NULL)",
            name="ck_vk_teams_login_intent_proof",
        ),
    )
    op.create_index("ix_vk_teams_login_intents_expires", "vk_teams_login_intents", ["expires_at"])


def downgrade():
    op.drop_table("vk_teams_login_intents")
