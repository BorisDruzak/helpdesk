"""Verify current requester authority for VK Teams links and browser sessions."""

import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import UiToken, UiUser
from app.db.vk_teams_models import VkTeamsAccountLink, VkTeamsActivity, VkTeamsBrowserSession
from app.repos.auth_tokens_repo import AuthTokensRepo
from app.repos.ui_users_repo import UiUsersRepo
from auth.service import AuthService
from requester.identity_service import RequesterIdentityResolver
from vk_teams.identity import PrivateChat


SESSION_TTL = timedelta(hours=8)
AUTH_METHOD = "vk_teams"


class VkTeamsAccounts:
    def __init__(self, session: AsyncSession, bot_id: str, *, now: datetime | None = None):
        self.session = session
        self.bot_id = bot_id
        self.now = now or datetime.now(timezone.utc)

    async def _live_user(self, login: str) -> UiUser | None:
        user = await UiUsersRepo(self.session).get_by_login(login)
        if user is None or not user.is_active or user.actor_role != "user":
            return None
        if user.locked_until is not None and user.locked_until > self.now:
            return None
        if await AuthService._registry_person_block_for_ui_user(self.session, user.user_login):
            return None
        return user

    async def _person_id(self, login: str) -> str | None:
        person = await RequesterIdentityResolver(self.session).resolve_person_for_web_user(login)
        return person.person_id if person else None

    async def active_link(self, actor: PrivateChat, *, lock=False) -> VkTeamsAccountLink | None:
        stmt = select(VkTeamsAccountLink).where(
            VkTeamsAccountLink.bot_id == self.bot_id,
            VkTeamsAccountLink.vk_user_id == actor.vk_user_id,
            VkTeamsAccountLink.chat_id == actor.chat_id,
            VkTeamsAccountLink.revoked_at.is_(None),
        )
        return await self.session.scalar(stmt.with_for_update(read=True) if lock else stmt)

    async def active_login_link(self, login: str) -> VkTeamsAccountLink | None:
        user = await UiUsersRepo(self.session).get_by_login(login)
        if user is None:
            return None
        return await self.session.scalar(select(VkTeamsAccountLink).where(
            VkTeamsAccountLink.bot_id == self.bot_id,
            VkTeamsAccountLink.user_login == user.user_login,
            VkTeamsAccountLink.revoked_at.is_(None),
        ))

    async def link_account(self, actor: PrivateChat, login: str) -> VkTeamsAccountLink | None:
        user = await self._live_user(login)
        if user is None:
            return None
        link = await self.session.scalar(
            insert(VkTeamsAccountLink).values(
                id=secrets.token_hex(16), bot_id=self.bot_id, vk_user_id=actor.vk_user_id,
                chat_id=actor.chat_id, user_login=user.user_login, person_id=await self._person_id(user.user_login),
                linked_at=self.now,
            ).on_conflict_do_nothing().returning(VkTeamsAccountLink)
        )
        if link is not None:
            self.record("account_linked", "success", user_login=user.user_login)
        return link

    async def resolve_link(self, link: VkTeamsAccountLink) -> UiUser | None:
        if link.bot_id != self.bot_id or link.revoked_at is not None:
            return None
        user = await self._live_user(link.user_login)
        if user is None or link.person_id != await self._person_id(user.user_login):
            return None
        return user

    async def resolve_actor(self, actor: PrivateChat) -> UiUser | None:
        link = await self.active_link(actor)
        return await self.resolve_link(link) if link is not None else None

    async def issue_browser_session(self, link: VkTeamsAccountLink) -> str | None:
        locked = await self.session.scalar(select(VkTeamsAccountLink).where(
            VkTeamsAccountLink.id == link.id,
        ).with_for_update().execution_options(populate_existing=True))
        user = await self.resolve_link(locked) if locked is not None else None
        if user is None or not user.password_login_enabled:
            return None
        raw = secrets.token_hex(32)
        token_hash = AuthTokensRepo.hash_token(raw)
        self.session.add(UiToken(
            token_hash=token_hash, token_prefix="vk_teams", user_login=user.user_login,
            actor_role="user", auth_method=AUTH_METHOD, created_at=self.now, expires_at=self.now + SESSION_TTL,
        ))
        await self.session.flush()
        self.session.add(VkTeamsBrowserSession(token_hash=token_hash, link_id=locked.id))
        locked.last_login_at = self.now
        self.record("browser_login", "success", user_login=user.user_login)
        await self.session.flush()
        return raw

    async def revoke(self, link_id: str) -> bool:
        login = await self.session.scalar(update(VkTeamsAccountLink).where(
            VkTeamsAccountLink.id == link_id, VkTeamsAccountLink.bot_id == self.bot_id,
            VkTeamsAccountLink.revoked_at.is_(None),
        ).values(revoked_at=self.now).returning(VkTeamsAccountLink.user_login))
        if login is None:
            return False
        await self.session.execute(update(UiToken).where(
            UiToken.token_hash.in_(select(VkTeamsBrowserSession.token_hash).where(VkTeamsBrowserSession.link_id == link_id)),
            UiToken.revoked_at.is_(None),
        ).values(revoked_at=self.now))
        self.record("account_revoked", "success", user_login=login)
        return True

    def record(self, action: str, outcome: str, *, user_login: str | None = None,
               error_code: str | None = None, event_id: int | None = None) -> None:
        self.session.add(VkTeamsActivity(
            bot_id=self.bot_id, at=self.now, action=action, outcome=outcome,
            user_login=user_login, error_code=error_code, event_id=event_id,
        ))


async def validate_vk_session(session: AsyncSession, token: UiToken, user: UiUser, *, now: datetime | None = None) -> bool:
    if (token.auth_method != AUTH_METHOD or token.revoked_at is not None or
            token.user_login != user.user_login or user.actor_role != "user" or not user.password_login_enabled):
        return False
    link = await session.scalar(select(VkTeamsAccountLink).join(
        VkTeamsBrowserSession, VkTeamsBrowserSession.link_id == VkTeamsAccountLink.id,
    ).where(VkTeamsBrowserSession.token_hash == token.token_hash, VkTeamsAccountLink.user_login == user.user_login))
    if link is None:
        return False
    return await VkTeamsAccounts(session, link.bot_id, now=now).resolve_link(link) is not None
