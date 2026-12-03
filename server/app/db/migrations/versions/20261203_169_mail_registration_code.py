"""Short-lived mailbox proof for guided requester registration."""

import sqlalchemy as sa
from alembic import op

revision = "169"
down_revision = "168"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "mail_registration_codes",
        sa.Column("request_id", sa.String(36), primary_key=True),
        sa.Column("version", sa.String(32), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("code_hash", sa.String(160), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
        sa.Column("failed_attempts", sa.Integer, nullable=False, server_default="0"),
    )
    op.create_index("ix_mail_registration_codes_email_issued", "mail_registration_codes", ["email", "issued_at"])
    op.create_index("ix_mail_registration_codes_expires", "mail_registration_codes", ["expires_at"])


def downgrade():
    op.drop_table("mail_registration_codes")
