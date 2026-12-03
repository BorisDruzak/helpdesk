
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
    status: Mapped[str] = mapped_column(sa.String(16), server_default="pending")
    attempts: Mapped[int] = mapped_column(sa.Integer, server_default="0")
    due_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), server_default=sa.func.now())
    expires_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(sa.String(40))

    __table_args__ = (sa.Index("ix_mail_deliveries_due", "status", "due_at"),)
