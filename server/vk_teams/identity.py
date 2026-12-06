"""Issue and consume a short-lived handoff from a verified private chat."""

import hashlib
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.vk_teams_models import VkTeamsLoginIntent


LOGIN_TTL = timedelta(minutes=5)
_INTENT_ID = re.compile(r"[0-9a-f]{32}")
_SECRET = re.compile(r"[A-Za-z0-9_-]{43}")


def _digest(secret: str) -> str:
    return hashlib.sha256(secret.encode("ascii")).hexdigest()


def _valid_secret(value: object) -> bool:
    return isinstance(value, str) and _SECRET.fullmatch(value) is not None


@dataclass(frozen=True, slots=True)
class PrivateChat:
    vk_user_id: str
    chat_id: str


@dataclass(frozen=True, slots=True)
class BrowserLoginIntent:
    intent_id: str
    browser_secret: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class LoginProof:
    intent_id: str
    secret: str = field(repr=False)


class VkTeamsIdentityRepo:
    def __init__(self, session: AsyncSession, bot_id: str, *, now: datetime | None = None):
        self.session = session
        self.bot_id = bot_id
        self.now = now or datetime.now(timezone.utc)

    async def start_browser_login(self) -> BrowserLoginIntent:
        intent = BrowserLoginIntent(secrets.token_hex(16), secrets.token_urlsafe(32))
        self.session.add(VkTeamsLoginIntent(
            id=intent.intent_id,
            bot_id=self.bot_id,
            browser_hash=_digest(intent.browser_secret),
            expires_at=self.now + LOGIN_TTL,
        ))
        await self.session.flush()
        return intent

    async def issue_proof(self, actor: PrivateChat, *, intent_id: str | None = None) -> LoginProof | None:
        """The caller must supply identity from a private VK Bot API event."""
        proof = LoginProof(secrets.token_hex(16) if intent_id is None else intent_id, secrets.token_urlsafe(32))
        values = {"proof_hash": _digest(proof.secret), "vk_user_id": actor.vk_user_id, "chat_id": actor.chat_id}
        if intent_id is None:
            self.session.add(VkTeamsLoginIntent(
                id=proof.intent_id, bot_id=self.bot_id, expires_at=self.now + LOGIN_TTL, **values,
            ))
            await self.session.flush()
            return proof

        if not isinstance(intent_id, str) or not _INTENT_ID.fullmatch(intent_id):
            return None
        claimed = await self.session.scalar(
            update(VkTeamsLoginIntent)
            .where(*self._active_intent(intent_id), VkTeamsLoginIntent.proof_hash.is_(None))
            .values(**values)
            .returning(VkTeamsLoginIntent.id)
        )
        return proof if claimed is not None else None

    async def check_proof(self, proof: LoginProof, *, browser_secret: str | None) -> PrivateChat | None:
        """Read the VK identity for explicit browser confirmation without consuming it."""
        conditions = self._proof_conditions(proof, browser_secret)
        if conditions is None:
            return None
        result = await self.session.execute(
            select(VkTeamsLoginIntent.vk_user_id, VkTeamsLoginIntent.chat_id).where(*conditions)
        )
        row = result.one_or_none()
        return PrivateChat(*row) if row is not None else None

    async def consume_proof(self, proof: LoginProof, *, browser_secret: str | None) -> PrivateChat | None:
        """Atomically claim the proof in the same transaction as the resulting login or link."""
        conditions = self._proof_conditions(proof, browser_secret)
        if conditions is None:
            return None
        result = await self.session.execute(
            update(VkTeamsLoginIntent)
            .where(*conditions)
            .values(consumed_at=self.now)
            .returning(VkTeamsLoginIntent.vk_user_id, VkTeamsLoginIntent.chat_id)
        )
        row = result.one_or_none()
        return PrivateChat(*row) if row is not None else None

    async def purge_expired_intents(self) -> None:
        await self.session.execute(delete(VkTeamsLoginIntent).where(
            VkTeamsLoginIntent.bot_id == self.bot_id, VkTeamsLoginIntent.expires_at <= self.now,
        ))

    def _active_intent(self, intent_id: str) -> tuple:
        return (
            VkTeamsLoginIntent.id == intent_id,
            VkTeamsLoginIntent.bot_id == self.bot_id,
            VkTeamsLoginIntent.expires_at > self.now,
            VkTeamsLoginIntent.consumed_at.is_(None),
        )

    def _proof_conditions(self, proof: LoginProof, browser_secret: str | None) -> tuple | None:
        if not isinstance(proof.intent_id, str) or not _INTENT_ID.fullmatch(proof.intent_id):
            return None
        if not _valid_secret(proof.secret):
            return None
        browser_match = VkTeamsLoginIntent.browser_hash.is_(None)
        if browser_secret is not None and _valid_secret(browser_secret):
            browser_match |= VkTeamsLoginIntent.browser_hash == _digest(browser_secret)
        return (*self._active_intent(proof.intent_id), VkTeamsLoginIntent.proof_hash == _digest(proof.secret), browser_match)
