from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.vk_teams_models import VkTeamsLoginIntent
from vk_teams.identity import PrivateChat, VkTeamsIdentityRepo


pytestmark = pytest.mark.db_cleanup("full")


BOT_ID = "vk-test-bot"
NOW = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)


async def test_browser_intent_requires_private_proof_and_is_consumed_once(test_engine):
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    owner = PrivateChat("vk-user-17", "private-chat-32")
    async with sessions.begin() as session:
        repo = VkTeamsIdentityRepo(session, BOT_ID, now=NOW)
        intent = await repo.start_browser_login()
        proof = await repo.issue_proof(owner, intent_id=intent.intent_id)
        assert proof is not None
        saved = await session.scalar(select(VkTeamsLoginIntent).where(VkTeamsLoginIntent.id == intent.intent_id))
        assert saved.proof_hash != proof.secret
        assert saved.browser_hash != intent.browser_secret

    async with sessions.begin() as session:
        repo = VkTeamsIdentityRepo(session, BOT_ID, now=NOW)
        assert await repo.consume_proof(proof, browser_secret=None) is None
        assert await repo.consume_proof(proof, browser_secret=intent.browser_secret[::-1]) is None
        assert await repo.consume_proof(proof, browser_secret=intent.browser_secret) == owner
        assert await repo.consume_proof(proof, browser_secret=intent.browser_secret) is None


async def test_bot_proof_expires_and_is_scoped_to_bot(test_engine):
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    owner = PrivateChat("vk-user-20", "private-chat-40")
    async with sessions.begin() as session:
        issuer = VkTeamsIdentityRepo(session, BOT_ID, now=NOW)
        proof = await issuer.issue_proof(owner)
        assert proof is not None

    async with sessions.begin() as session:
        wrong_bot = VkTeamsIdentityRepo(session, "other-bot", now=NOW)
        assert await wrong_bot.consume_proof(proof, browser_secret=None) is None
        issuer = VkTeamsIdentityRepo(session, BOT_ID, now=NOW + timedelta(minutes=6))
        assert await issuer.consume_proof(proof, browser_secret=None) is None


async def test_second_vk_actor_cannot_replace_a_claimed_browser_intent(test_engine):
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    async with sessions.begin() as session:
        repo = VkTeamsIdentityRepo(session, BOT_ID, now=NOW)
        intent = await repo.start_browser_login()
        alice = PrivateChat("vk-user-alice", "private-alice")
        bob = PrivateChat("vk-user-bob", "private-bob")
        proof = await repo.issue_proof(alice, intent_id=intent.intent_id)
        assert proof is not None
        assert await repo.issue_proof(bob, intent_id=intent.intent_id) is None
        assert await repo.consume_proof(proof, browser_secret=intent.browser_secret) == alice
