"""Published Studio, requester isolation and delivery through one real database."""

from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import Ticket, TicketNotification, UiUser
from app.db.vk_teams_models import VkTeamsNotification
from app.repos.ticket_events_repo import TicketEventsRepo
from tests.test_request_scenario_submit_api import setup
from vk_teams.accounts import VkTeamsAccounts
from vk_teams.api import VkTeamsEvent
from vk_teams.config import VkTeamsSettings
from vk_teams.conversation import conversation_reply
from vk_teams.identity import PrivateChat
from vk_teams.notifications import VkTeamsNotifications


pytestmark = pytest.mark.db_cleanup("full")
SETTINGS = VkTeamsSettings("123", "https://helpdesk.example.test", "test-value")


async def test_bound_users_run_separate_studio_sessions_and_receive_only_public_updates(test_engine, monkeypatch):
    monkeypatch.setenv("HELPDESK_VK_TEAMS_ENABLED", "1")
    await setup(test_engine)
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    alice, bob = PrivateChat("vk-a", "dm-a"), PrivateChat("vk-b", "dm-b")
    async with sessions.begin() as session:
        session.add_all(UiUser(user_login=login, actor_role="user", password_hash="unused") for login in ("vk-a", "vk-b"))
        await session.flush()
        accounts = VkTeamsAccounts(session, SETTINGS.bot_id)
        assert await accounts.link_account(alice, "vk-a")
        assert await accounts.link_account(bob, "vk-b")

    event_id = 0

    async def chat(actor, text=None, callback=None):
        nonlocal event_id
        event_id += 1
        async with sessions.begin() as session:
            event = VkTeamsEvent(event_id, actor, text=text, callback_data=callback)
            return await conversation_reply(event, session, SETTINGS, None, [])

    assert "Выберите тему" in (await chat(alice, "/new")).text
    assert "Summary" in (await chat(alice, "1")).text
    assert "Выберите тему" in (await chat(bob, "/new")).text
    assert "Summary" in (await chat(bob, "1")).text
    await chat(alice, "Printer has a paper jam")
    await chat(bob, "Bob-only draft")
    alice_review = await chat(alice, "/next")
    assert "paper jam" in alice_review.text and "Bob-only" not in alice_review.text
    confirmation = await chat(alice, "/next")
    button = confirmation.keyboard[0][0]["callbackData"]
    assert "устарела" in (await chat(bob, callback=button)).text
    assert "отправлено" in (await chat(alice, callback=button)).text
    assert "устарела" in (await chat(alice, callback=button)).text
    assert "Bob-only draft" in (await chat(bob, "/next")).text

    async with sessions.begin() as session:
        tickets = list(await session.scalars(select(Ticket).where(Ticket.requester_id.in_(("vk-a", "vk-b")))))
        assert len(tickets) == 1
        ticket = tickets[0]
        for visibility in ("internal", "public"):
            await TicketEventsRepo(session).add_event(
                ticket_id=ticket.ticket_id, device_id=ticket.device_id, agent_seq=None, event_type="chat_message",
                payload={"sender_role": "support", "visibility": visibility, "text": f"reply-{visibility}"},
            )
    assert "недоступно" in (await chat(bob, "/open " + ticket.ticket_id)).text
    opened = await chat(alice, "/open " + ticket.ticket_id)
    assert "reply-public" in opened.text and "reply-internal" not in opened.text
    assert "Напишите" in (await chat(alice, "/reply")).text
    assert "Ответ отправлен" in (await chat(alice, "Спасибо")).text
    async with sessions() as session:
        notices = list(await session.scalars(select(TicketNotification).join(
            VkTeamsNotification, VkTeamsNotification.notification_id == TicketNotification.id,
        )))
        texts = [notice.payload.get("text") for notice in notices]
        assert texts.count("reply-public") == 1
        assert "reply-internal" not in texts and "Спасибо" not in texts
        assert all(notice.actor_id == "vk-a" for notice in notices)
        assert any(notice.event_type == "status_changed" for notice in notices)
    api = AsyncMock()
    await VkTeamsNotifications(SETTINGS, sessions).send_due(api, limit=20)
    assert api.send_text.await_count == len(notices)
    assert all(call.args[0] == alice.chat_id and "reply-public" not in call.args[1] for call in api.send_text.await_args_list)
    async with sessions() as session:
        assert list(await session.scalars(select(VkTeamsNotification.status))) == ["sent"] * len(notices)
