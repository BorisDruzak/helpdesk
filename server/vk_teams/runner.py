"""Single-owner long polling for the Helpdesk VK Teams integration."""

import asyncio
import hashlib
from contextlib import suppress
from datetime import datetime, timedelta, timezone

from aiohttp import ClientSession, web
from loguru import logger
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession, async_sessionmaker

from app.db.vk_teams_models import VkTeamsBotState
from vk_teams.accounts import VkTeamsAccounts
from vk_teams.api import VkTeamsApi, VkTeamsApiError, VkTeamsEvent, chat_chunks
from vk_teams.config import VkTeamsSettings
from vk_teams.conversation import conversation_reply
from vk_teams.identity import VkTeamsIdentityRepo
from vk_teams.notifications import VkTeamsNotifications
from vk_teams.screens import get_chat_screen, update_chat_screen
from websocket.ui_handler import push_ticket_event_committed


class VkTeamsRunner:
    def __init__(self, settings: VkTeamsSettings, engine: AsyncEngine, sessions: async_sessionmaker[AsyncSession],
                 *, request_state=None):
        self.settings = settings
        self.engine = engine
        self.sessions = sessions
        self.request_state = request_state
        self.notifications = VkTeamsNotifications(settings, sessions)
        self.task: asyncio.Task | None = None
        label = ("helpdesk-vk-teams:" + settings.bot_id).encode("ascii")
        self.lock_key = int.from_bytes(hashlib.blake2b(label, digest_size=8).digest(), "big", signed=True)

    def start(self) -> None:
        self.task = asyncio.create_task(self._run(), name="helpdesk-vk-teams")

    async def stop(self) -> None:
        if self.task is not None:
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task
            self.task = None

    async def _run(self) -> None:
        async with ClientSession(trust_env=False) as client:
            api = VkTeamsApi(client, self.settings.token)
            while True:
                try:
                    async with self.engine.connect() as owner:
                        acquired = await owner.scalar(select(func.pg_try_advisory_lock(self.lock_key)))
                        owner_pid = await owner.scalar(select(func.pg_backend_pid())) if acquired else None
                        await owner.commit()
                        if acquired:
                            try:
                                await self._poll(api, owner, owner_pid)
                            finally:
                                try:
                                    await owner.execute(select(func.pg_advisory_unlock(self.lock_key)))
                                    await owner.commit()
                                except Exception:
                                    await owner.invalidate()
                except VkTeamsApiError as exc:
                    await self._record_failure(str(exc))
                except Exception as exc:
                    logger.warning("VK Teams worker failed: {}", type(exc).__name__)
                    await self._record_failure("worker_error")
                await asyncio.sleep(15)

    async def _state(self, session: AsyncSession) -> VkTeamsBotState:
        bot_id = self.settings.bot_id
        await session.execute(insert(VkTeamsBotState).values(bot_id=bot_id).on_conflict_do_nothing())
        return await session.get(VkTeamsBotState, bot_id)

    async def _poll(self, api: VkTeamsApi, owner: AsyncConnection, owner_pid: int) -> None:
        await api.verify_bot(self.settings.bot_id)
        async with self.sessions.begin() as session:
            cursor = (await self._state(session)).last_event_id
        prune_at = datetime.now(timezone.utc)
        while True:
            events = await api.events(self.settings.bot_id, cursor)
            if await owner.scalar(select(func.pg_backend_pid())) != owner_pid:
                raise VkTeamsApiError("poll_owner_lost")
            await owner.commit()
            now = datetime.now(timezone.utc)
            async with self.sessions.begin() as session:
                state = await self._state(session)
                state.last_poll_at = now
                state.last_error_at = None
                state.last_error_code = None
                if now >= prune_at:
                    await VkTeamsIdentityRepo(session, self.settings.bot_id, now=now).purge_expired_intents()
                    prune_at = now + timedelta(minutes=3)
            for event in events:
                if event.event_id > cursor:
                    await self._handle(api, event)
                    cursor = event.event_id
            await self.notifications.send_due(api)

    async def _handle(self, api: VkTeamsApi, event: VkTeamsEvent) -> None:
        bot_id = self.settings.bot_id
        pushes = []
        async with self.sessions.begin() as session:
            state = await self._state(session)
            if event.event_id <= state.last_event_id:
                return
            reply = await conversation_reply(event, session, self.settings, self.request_state, pushes, api)
            state.last_event_id = event.event_id
        if self.request_state is not None:
            for ticket_id, result, event_type, payload in pushes:
                try:
                    await push_ticket_event_committed(self.request_state, ticket_id=ticket_id, event_id=result[0],
                                                      created_at=result[1], event_type=event_type, payload=payload,
                                                      operation_id=None, agent_seq=None)
                except Exception as exc:
                    logger.warning("VK Teams ticket broadcast failed: {}", type(exc).__name__)
        try:
            if reply is not None:
                if reply.screen_link_id is None:
                    chunks = list(chat_chunks(reply.text))
                    for chunk in chunks[:-1]:
                        await api.send_text(reply.chat_id, chunk)
                    await api.send_text(reply.chat_id, chunks[-1], keyboard=reply.keyboard)
                else:
                    rendered = False
                    async with self.sessions.begin() as session:
                        accounts = VkTeamsAccounts(session, bot_id)
                        link = await accounts.active_link(event.actor, lock=True)
                        if link is not None and link.id == reply.screen_link_id and await accounts.resolve_link(link):
                            screen = await get_chat_screen(session, link.id)
                            await update_chat_screen(api, reply.chat_id, screen, reply.text, keyboard=reply.keyboard)
                            rendered = True
                    if rendered:
                        for attachment in reply.files:
                            await api.send_file(reply.chat_id, attachment)
        except VkTeamsApiError as exc:
            await self._record_failure(str(exc), event_id=event.event_id)
        if event.callback_id is not None:
            with suppress(VkTeamsApiError):
                await api.answer_callback(event.callback_id)

    async def _record_failure(self, code: str, *, event_id: int | None = None) -> None:
        try:
            now = datetime.now(timezone.utc)
            async with self.sessions.begin() as session:
                state = await self._state(session)
                if event_id is not None or state.last_error_code != code:
                    VkTeamsAccounts(session, self.settings.bot_id, now=now).record(
                        "delivery" if event_id is not None else "poll", "error", error_code=code, event_id=event_id,
                    )
                state.last_error_at, state.last_error_code = now, code
        except Exception as exc:
            logger.warning("VK Teams could not persist status: {}", type(exc).__name__)


RUNNER_KEY = web.AppKey("vk_teams_runner", VkTeamsRunner)
