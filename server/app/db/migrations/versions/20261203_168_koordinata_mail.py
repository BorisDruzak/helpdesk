
"""Koordinata email ownership, recovery and outbound delivery."""

import sqlalchemy as sa
from alembic import op

revision = "168"
down_revision = "167"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "mail_addresses",
        sa.Column("login", sa.String(100), sa.ForeignKey("ui_users.user_login", ondelete="CASCADE"), primary_key=True),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("version", sa.String(32), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("ticket_notifications", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("blocked", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.create_index("uq_mail_confirmed_address", "mail_addresses", ["email"], unique=True,
                    postgresql_where=sa.text("confirmed_at IS NOT NULL"))
    op.create_table(
        "mail_links",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("login", sa.String(100), sa.ForeignKey("ui_users.user_login", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.String(32), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("password_version", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
        sa.Column("failed_attempts", sa.Integer, nullable=False, server_default="0"),
    )
    op.create_index("ix_mail_links_login_kind", "mail_links", ["login", "kind", "expires_at"])
    op.create_index("ix_mail_links_expires", "mail_links", ["expires_at"])
    op.create_table(
        "mail_deliveries",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("dedupe_key", sa.String(64), nullable=False, unique=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("login", sa.String(100), nullable=False),
        sa.Column("version", sa.String(32)),
        sa.Column("link_id", sa.String(32)),
        sa.Column("secret", sa.LargeBinary),
        sa.Column("ticket_id", sa.String(100)),
        sa.Column("public_status", sa.String(160)),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("error_code", sa.String(40)),
    )
    op.create_index("ix_mail_deliveries_due", "mail_deliveries", ["status", "due_at"])


def downgrade():
    op.drop_table("mail_deliveries")
    op.drop_table("mail_links")
    op.drop_table("mail_addresses")
