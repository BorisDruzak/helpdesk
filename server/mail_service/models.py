
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class MailAddress(Base):
    __tablename__ = "mail_addresses"

    login: Mapped[str] = mapped_column(sa.ForeignKey("ui_users.user_login", ondelete="CASCADE"), primary_key=True)
    email: Mapped[str] = mapped_column(sa.String(254))
    version: Mapped[str] = mapped_column(sa.String(32))
    confirmed_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    ticket_notifications: Mapped[bool] = mapped_column(sa.Boolean, server_default=sa.false())
    blocked: Mapped[bool] = mapped_column(sa.Boolean, server_default=sa.false())

    __table_args__ = (
        sa.Index("uq_mail_confirmed_address", "email", unique=True, postgresql_where=sa.text("confirmed_at IS NOT NULL")),
    )


class MailLink(Base):
    __tablename__ = "mail_links"

    id: Mapped[str] = mapped_column(sa.String(32), primary_key=True)
    login: Mapped[str] = mapped_column(sa.ForeignKey("ui_users.user_login", ondelete="CASCADE"))
    version: Mapped[str] = mapped_column(sa.String(32))
    kind: Mapped[str] = mapped_column(sa.String(8))
    digest: Mapped[str] = mapped_column(sa.String(64))
    password_version: Mapped[str] = mapped_column(sa.String(64))
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    failed_attempts: Mapped[int] = mapped_column(sa.Integer, server_default="0")

    __table_args__ = (
        sa.Index("ix_mail_links_login_kind", "login", "kind", "expires_at"),
        sa.Index("ix_mail_links_expires", "expires_at"),
    )


class MailRegistrationCode(Base):
    __tablename__ = "mail_registration_codes"

    request_id: Mapped[str] = mapped_column(sa.String(36), primary_key=True)
    version: Mapped[str] = mapped_column(sa.String(32))
    email: Mapped[str] = mapped_column(sa.String(254))
    code_hash: Mapped[str] = mapped_column(sa.String(160))
    issued_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    failed_attempts: Mapped[int] = mapped_column(sa.Integer, server_default="0")

    __table_args__ = (
        sa.Index("ix_mail_registration_codes_email_issued", "email", "issued_at"),
        sa.Index("ix_mail_registration_codes_expires", "expires_at"),
    )


class MailDelivery(Base):
    __tablename__ = "mail_deliveries"

    id: Mapped[str] = mapped_column(sa.String(32), primary_key=True)
    dedupe_key: Mapped[str] = mapped_column(sa.String(64), unique=True)
    kind: Mapped[str] = mapped_column(sa.String(20))
    login: Mapped[str] = mapped_column(sa.String(100))
    version: Mapped[str | None] = mapped_column(sa.String(32))
    link_id: Mapped[str | None] = mapped_column(sa.String(32))
    secret: Mapped[bytes | None] = mapped_column(sa.LargeBinary)
    ticket_id: Mapped[str | None] = mapped_column(sa.String(100))
    public_status: Mapped[str | None] = mapped_column(sa.String(160))
    inbound_contact_id: Mapped[str | None] = mapped_column(sa.ForeignKey("mail_inbound_contacts.id", ondelete="CASCADE"))
    inbound_event_id: Mapped[int | None] = mapped_column(sa.BigInteger)
    thread_parent: Mapped[str | None] = mapped_column(sa.String(512))
    outbound_message_id: Mapped[str | None] = mapped_column(sa.String(512), unique=True)
    status: Mapped[str] = mapped_column(sa.String(16), server_default="pending")
    attempts: Mapped[int] = mapped_column(sa.Integer, server_default="0")
    due_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), server_default=sa.func.now())
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(sa.String(40))

    __table_args__ = (sa.Index("ix_mail_deliveries_due", "status", "due_at"),)

class MailInboundContact(Base):
    __tablename__ = "mail_inbound_contacts"

    id: Mapped[str] = mapped_column(sa.String(32), primary_key=True)
    email: Mapped[str] = mapped_column(sa.String(254), unique=True)
    state: Mapped[str] = mapped_column(sa.String(16), server_default="pending")
    target_kind: Mapped[str | None] = mapped_column(sa.String(16))
    display_name: Mapped[str | None] = mapped_column(sa.String(200))
    person_id: Mapped[str | None] = mapped_column(sa.String(36))
    organization: Mapped[str | None] = mapped_column(sa.String(200))
    department: Mapped[str | None] = mapped_column(sa.String(200))
    owner_login: Mapped[str | None] = mapped_column(sa.String(100))
    owner_created_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), server_default=sa.func.now())
    updated_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), server_default=sa.func.now())
    updated_by: Mapped[str | None] = mapped_column(sa.String(100))

    __table_args__ = (
        sa.CheckConstraint("state IN ('pending', 'mapped', 'blocked')", name="ck_mail_inbound_contact_state"),
        sa.CheckConstraint("target_kind IN ('person', 'external', 'organization')", name="ck_mail_inbound_contact_target"),
        sa.CheckConstraint("state <> 'mapped' OR target_kind IS NOT NULL", name="ck_mail_inbound_contact_mapped"),
        sa.CheckConstraint("(target_kind = 'person' AND person_id IS NOT NULL) OR "
                           "(target_kind IS DISTINCT FROM 'person' AND person_id IS NULL)",
                           name="ck_mail_inbound_contact_person"),
        sa.CheckConstraint("(owner_login IS NULL) = (owner_created_at IS NULL)", name="ck_mail_inbound_contact_owner"),
    )


class MailInboundContactMember(Base):
    __tablename__ = "mail_inbound_contact_members"

    contact_id: Mapped[str] = mapped_column(sa.ForeignKey("mail_inbound_contacts.id", ondelete="CASCADE"), primary_key=True)
    login: Mapped[str] = mapped_column(sa.ForeignKey("ui_users.user_login", ondelete="CASCADE"), primary_key=True)


class MailInboundContactAudit(Base):
    __tablename__ = "mail_inbound_contact_audit"

    id: Mapped[str] = mapped_column(sa.String(32), primary_key=True)
    contact_id: Mapped[str] = mapped_column(sa.ForeignKey("mail_inbound_contacts.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[str] = mapped_column(sa.String(100))
    action: Mapped[str] = mapped_column(sa.String(24))
    before: Mapped[dict | None] = mapped_column(sa.JSON)
    after: Mapped[dict | None] = mapped_column(sa.JSON)
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), server_default=sa.func.now())


class MailInboundMailbox(Base):
    __tablename__ = "mail_inbound_mailboxes"

    address: Mapped[str] = mapped_column(sa.String(254), primary_key=True)
    source_key: Mapped[str | None] = mapped_column(sa.String(64))
    uidvalidity: Mapped[int | None] = mapped_column(sa.BigInteger)
    last_uid: Mapped[int] = mapped_column(sa.BigInteger, server_default="0")
    last_poll_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(sa.String(64))


class MailInboundTicket(Base):
    __tablename__ = "mail_inbound_tickets"

    ticket_id: Mapped[str] = mapped_column(sa.ForeignKey("tickets.ticket_id", ondelete="CASCADE"), primary_key=True)
    contact_id: Mapped[str] = mapped_column(sa.ForeignKey("mail_inbound_contacts.id", ondelete="RESTRICT"), index=True)
    mailbox: Mapped[str] = mapped_column(sa.String(254))
    authenticated: Mapped[bool] = mapped_column(sa.Boolean)


class MailInboundReceipt(Base):
    __tablename__ = "mail_inbound_receipts"

    mailbox: Mapped[str] = mapped_column(sa.String(254), primary_key=True)
    source_key: Mapped[str] = mapped_column(sa.String(64), primary_key=True, server_default="")
    uidvalidity: Mapped[int] = mapped_column(sa.BigInteger, primary_key=True)
    uid: Mapped[int] = mapped_column(sa.BigInteger, primary_key=True)
    ticket_id: Mapped[str | None] = mapped_column(sa.ForeignKey("tickets.ticket_id", ondelete="SET NULL"), index=True)
    sender: Mapped[str | None] = mapped_column(sa.String(254))
    message_id: Mapped[str | None] = mapped_column(sa.String(512))
    authenticated: Mapped[bool] = mapped_column(sa.Boolean, server_default=sa.false())
    outcome: Mapped[str] = mapped_column(sa.String(24))
    reason: Mapped[str | None] = mapped_column(sa.String(64))
    received_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), server_default=sa.func.now())

    __table_args__ = (sa.Index("ix_mail_inbound_receipt_message", "mailbox", "sender", "message_id"),)
