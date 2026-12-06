from datetime import datetime, timezone

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import UiToken, UiUser
from app.repos.auth_tokens_repo import AuthTokensRepo
from vk_teams.accounts import VkTeamsAccounts, validate_vk_session
from vk_teams.identity import PrivateChat


pytestmark = pytest.mark.db_cleanup("full")


NOW = datetime(2026, 11, 30, 14, tzinfo=timezone.utc)


async def test_binding_prevents_overwrite_and_revokes_browser_sessions(test_engine):
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    actor = PrivateChat("vk-1", "dm-1")
    async with sessions.begin() as session:
        session.add_all([
            UiUser(user_login="vk-alice", actor_role="user", password_hash="unused"),
            UiUser(user_login="vk-bob", actor_role="user", password_hash="unused"),
        ])
        await session.flush()
        accounts = VkTeamsAccounts(session, "bot-1", now=NOW)
        link = await accounts.link_account(actor, "vk-alice")
        assert link is not None
        assert await accounts.link_account(actor, "vk-bob") is None
        assert await accounts.link_account(PrivateChat("vk-2", "dm-2"), "vk-alice") is None
        assert await accounts.resolve_actor(PrivateChat("vk-1", "different")) is None
        token = await accounts.issue_browser_session(link)
        assert token is not None
        record = await session.get(UiToken, AuthTokensRepo.hash_token(token))
        alice = await session.get(UiUser, "vk-alice")
        assert record.auth_method == "vk_teams"
        assert await validate_vk_session(session, record, alice, now=NOW)
        assert await accounts.revoke(link.id)
        assert not await validate_vk_session(session, record, alice, now=NOW)
        assert await accounts.resolve_actor(actor) is None


async def test_sso_only_and_privileged_users_cannot_get_alternative_browser_authority(test_engine):
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    async with sessions.begin() as session:
        session.add_all([
            UiUser(user_login="vk-sso", actor_role="user", password_hash="unused", password_login_enabled=False),
            UiUser(user_login="vk-admin", actor_role="admin", password_hash="unused"),
        ])
        await session.flush()
        accounts = VkTeamsAccounts(session, "bot-1", now=NOW)
        link = await accounts.link_account(PrivateChat("vk-1", "dm-1"), "vk-sso")
        assert link is not None
        assert await accounts.issue_browser_session(link) is None
        assert await accounts.link_account(PrivateChat("vk-2", "dm-2"), "vk-admin") is None
