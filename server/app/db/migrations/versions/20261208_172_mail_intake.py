"""Store email intake, contact attribution, and threading receipts."""
from alembic import op
import sqlalchemy as sa

revision = "172_mail_intake"
down_revision = "171_endpoint_tool_delivery"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mail_inbound_contacts",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("state", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("target_kind", sa.String(16)),
        sa.Column("display_name", sa.String(200)),
        sa.Column("person_id", sa.String(36)),
        sa.Column("organization", sa.String(200)),
        sa.Column("department", sa.String(200)),
        sa.Column("owner_login", sa.String(100)),
        sa.Column("owner_created_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_by", sa.String(100)),
        sa.CheckConstraint("state IN ('pending', 'mapped', 'blocked')", name="ck_mail_inbound_contact_state"),
        sa.CheckConstraint("target_kind IN ('person', 'external', 'organization')", name="ck_mail_inbound_contact_target"),
        sa.CheckConstraint("state <> 'mapped' OR target_kind IS NOT NULL", name="ck_mail_inbound_contact_mapped"),
        sa.CheckConstraint("(target_kind = 'person' AND person_id IS NOT NULL) OR "
                           "(target_kind IS DISTINCT FROM 'person' AND person_id IS NULL)",
                           name="ck_mail_inbound_contact_person"),
        sa.CheckConstraint("(owner_login IS NULL) = (owner_created_at IS NULL)", name="ck_mail_inbound_contact_owner"),
    )
    op.create_table(
        "mail_inbound_contact_members",
        sa.Column("contact_id", sa.String(32), sa.ForeignKey("mail_inbound_contacts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("login", sa.String(100), sa.ForeignKey("ui_users.user_login", ondelete="CASCADE"), primary_key=True),
    )
    op.create_table(
        "mail_inbound_contact_audit",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("contact_id", sa.String(32), sa.ForeignKey("mail_inbound_contacts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_id", sa.String(100), nullable=False),
        sa.Column("action", sa.String(24), nullable=False),
        sa.Column("before", sa.JSON),
        sa.Column("after", sa.JSON),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_mail_inbound_contact_audit_contact_id", "mail_inbound_contact_audit", ["contact_id"])
    op.create_table(
        "mail_inbound_mailboxes",
        sa.Column("address", sa.String(254), primary_key=True),
        sa.Column("source_key", sa.String(64)),
        sa.Column("uidvalidity", sa.BigInteger),
        sa.Column("last_uid", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column("last_poll_at", sa.DateTime(timezone=True)),
        sa.Column("last_success_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.String(64)),
    )
    op.create_table(
        "mail_inbound_tickets",
        sa.Column("ticket_id", sa.String(36), sa.ForeignKey("tickets.ticket_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("contact_id", sa.String(32), sa.ForeignKey("mail_inbound_contacts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("mailbox", sa.String(254), nullable=False),
        sa.Column("authenticated", sa.Boolean, nullable=False),
    )
    op.create_index("ix_mail_inbound_tickets_contact_id", "mail_inbound_tickets", ["contact_id"])
    op.create_table(
        "mail_inbound_receipts",
        sa.Column("mailbox", sa.String(254), primary_key=True),
        sa.Column("source_key", sa.String(64), primary_key=True, server_default=""),
        sa.Column("uidvalidity", sa.BigInteger, primary_key=True),
        sa.Column("uid", sa.BigInteger, primary_key=True),
        sa.Column("ticket_id", sa.String(36), sa.ForeignKey("tickets.ticket_id", ondelete="SET NULL")),
        sa.Column("sender", sa.String(254)),
        sa.Column("message_id", sa.String(512)),
        sa.Column("authenticated", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("outcome", sa.String(24), nullable=False),
        sa.Column("reason", sa.String(64)),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_mail_inbound_receipts_ticket_id", "mail_inbound_receipts", ["ticket_id"])
    op.create_index("ix_mail_inbound_receipt_message", "mail_inbound_receipts", ["mailbox", "sender", "message_id"])
    op.add_column("mail_deliveries", sa.Column("inbound_contact_id", sa.String(32)))
    op.add_column("mail_deliveries", sa.Column("inbound_event_id", sa.BigInteger))
    op.add_column("mail_deliveries", sa.Column("thread_parent", sa.String(512)))
    op.add_column("mail_deliveries", sa.Column("outbound_message_id", sa.String(512)))
    op.add_column("artifacts", sa.Column("mail_requester_upload_login", sa.String(100)))
    op.add_column("artifacts", sa.Column("mail_requester_upload_created_at", sa.DateTime(timezone=True)))
    op.create_check_constraint(
        "ck_artifacts_mail_requester_upload", "artifacts",
        "(mail_requester_upload_login IS NULL) = (mail_requester_upload_created_at IS NULL)",
    )
    op.create_foreign_key("fk_mail_delivery_inbound_contact", "mail_deliveries", "mail_inbound_contacts",
                          ["inbound_contact_id"], ["id"], ondelete="CASCADE")
    op.create_unique_constraint("uq_mail_delivery_outbound_message_id", "mail_deliveries", ["outbound_message_id"])


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM mail_inbound_receipts) OR EXISTS (SELECT 1 FROM mail_inbound_contacts)
               OR EXISTS (SELECT 1 FROM mail_inbound_mailboxes)
               OR EXISTS (SELECT 1 FROM artifacts WHERE mail_requester_upload_login IS NOT NULL) THEN
                RAISE EXCEPTION 'Restore the reviewed pre-intake backup to remove the populated email intake schema';
            END IF;
        END $$;
    """)
    op.drop_constraint("uq_mail_delivery_outbound_message_id", "mail_deliveries", type_="unique")
    op.drop_constraint("fk_mail_delivery_inbound_contact", "mail_deliveries", type_="foreignkey")
    op.drop_column("mail_deliveries", "outbound_message_id")
    op.drop_column("mail_deliveries", "thread_parent")
    op.drop_column("mail_deliveries", "inbound_event_id")
    op.drop_constraint("ck_artifacts_mail_requester_upload", "artifacts", type_="check")
    op.drop_column("artifacts", "mail_requester_upload_created_at")
    op.drop_column("artifacts", "mail_requester_upload_login")
    op.drop_column("mail_deliveries", "inbound_contact_id")
    op.drop_table("mail_inbound_receipts")
    op.drop_table("mail_inbound_tickets")
    op.drop_table("mail_inbound_mailboxes")
    op.drop_table("mail_inbound_contact_audit")
    op.drop_table("mail_inbound_contact_members")
    op.drop_table("mail_inbound_contacts")
