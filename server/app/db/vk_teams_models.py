"""Persistent identities and handoff proofs for the VK Teams integration."""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Identity, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class VkTeamsLoginIntent(Base):
    __tablename__ = "vk_teams_login_intents"
    __table_args__ = (
        Index("ix_vk_teams_login_intents_expires", "expires_at"),
        CheckConstraint(
            "(proof_hash IS NULL AND vk_user_id IS NULL AND chat_id IS NULL AND consumed_at IS NULL) OR "
            "(proof_hash IS NOT NULL AND vk_user_id IS NOT NULL AND chat_id IS NOT NULL)",
            name="ck_vk_teams_login_intent_proof",
        ),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    bot_id: Mapped[str] = mapped_column(String(128), nullable=False)
    browser_hash: Mapped[str | None] = mapped_column(String(64))
    proof_hash: Mapped[str | None] = mapped_column(String(64))
    vk_user_id: Mapped[str | None] = mapped_column(String(255))
    chat_id: Mapped[str | None] = mapped_column(String(255))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class VkTeamsLoginChat(Base):
    __tablename__ = "vk_teams_login_chats"
    __table_args__ = (
        Index("ix_vk_teams_login_chats_due", "bot_id", "menu_due_at", postgresql_where=text("menu_link_id IS NOT NULL")),
    )

    bot_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    vk_user_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    chat_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    prompt_message_id: Mapped[str | None] = mapped_column(String(255))
    menu_link_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("vk_teams_account_links.id", ondelete="SET NULL"),
    )
    menu_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    menu_delivered: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))


class VkTeamsAccountLink(Base):
    __tablename__ = "vk_teams_account_links"
    __table_args__ = (
        Index("uq_vk_teams_active_user", "bot_id", "vk_user_id", unique=True, postgresql_where=text("revoked_at IS NULL")),
        Index("uq_vk_teams_active_login", "bot_id", "user_login", unique=True, postgresql_where=text("revoked_at IS NULL")),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    bot_id: Mapped[str] = mapped_column(String(128), nullable=False)
    vk_user_id: Mapped[str] = mapped_column(String(255), nullable=False)
    chat_id: Mapped[str] = mapped_column(String(255), nullable=False)
    user_login: Mapped[str] = mapped_column(String(100), ForeignKey("ui_users.user_login", ondelete="CASCADE"), nullable=False)
    person_id: Mapped[str | None] = mapped_column(String(36))
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class VkTeamsBrowserSession(Base):
    __tablename__ = "vk_teams_browser_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), ForeignKey("ui_tokens.token_hash", ondelete="CASCADE"), primary_key=True)
    link_id: Mapped[str] = mapped_column(String(32), ForeignKey("vk_teams_account_links.id", ondelete="CASCADE"), nullable=False, index=True)


class VkTeamsActivity(Base):
    __tablename__ = "vk_teams_activity"
    __table_args__ = (Index("ix_vk_teams_activity_bot_time", "bot_id", "at", "id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    bot_id: Mapped[str] = mapped_column(String(128), nullable=False)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    action: Mapped[str] = mapped_column(String(48), nullable=False)
    outcome: Mapped[str] = mapped_column(String(24), nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(48))
    user_login: Mapped[str | None] = mapped_column(String(100))
    event_id: Mapped[int | None] = mapped_column(BigInteger)


class VkTeamsBotState(Base):
    __tablename__ = "vk_teams_bot_state"

    bot_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    last_event_id: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    last_poll_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_code: Mapped[str | None] = mapped_column(String(48))


class VkTeamsConversation(Base):
    __tablename__ = "vk_teams_conversations"

    link_id: Mapped[str] = mapped_column(String(32), ForeignKey("vk_teams_account_links.id", ondelete="CASCADE"), primary_key=True)
    scenario_session_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("request_studio_sessions.id", ondelete="SET NULL"),
    )
    state: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))


class VkTeamsNotification(Base):
    __tablename__ = "vk_teams_notifications"
    __table_args__ = (Index("ix_vk_teams_notifications_due", "bot_id", "status", "due_at"),)

    notification_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("ticket_notifications.id", ondelete="CASCADE"), primary_key=True,
    )
    link_id: Mapped[str] = mapped_column(String(32), ForeignKey("vk_teams_account_links.id", ondelete="CASCADE"), primary_key=True)
    bot_id: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, server_default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
