"""Published Studio, requester isolation and delivery through one real database."""

from datetime import datetime, timedelta, timezone
from itertools import count
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import Ticket, TicketNotification, UiUser
from app.db.vk_teams_models import VkTeamsNotification
from app.repos.ticket_events_repo import TicketEventsRepo
from tests.test_request_scenario_submit_api import setup
from tickets.statuses import requester_status_label_for_internal
from vk_teams.accounts import VkTeamsAccounts
from vk_teams.api import VkTeamsEvent
from vk_teams.config import VkTeamsSettings
from vk_teams.conversation import conversation_reply
from vk_teams.identity import PrivateChat
from vk_teams.notifications import VkTeamsNotifications


pytestmark = pytest.mark.db_cleanup("full")
SETTINGS = VkTeamsSettings("123", "https://helpdesk.example.test", "test-value")


def button_for(reply, label):
    return next(button["callbackData"] for row in reply.keyboard for button in row if label in button["text"])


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

    for actor in (alice, bob):
        prompt = await chat(actor, "/new")
        assert "Введите название нужной категории" in prompt.text and "Printer" not in prompt.text
        assert button_for(prompt, "Нет моего обращения") and button_for(prompt, "Общий список")
        assert button_for(prompt, "Отменить создание")
        assert not any(button["text"] == "Главное меню" for row in prompt.keyboard for button in row)
        missing = await chat(actor, "not-a-real-topic")
        assert "ничего не найдено" in missing.text.lower()
        assert button_for(missing, "Нет моего обращения") and button_for(missing, "Общий список")
        results = await chat(actor, "Print")
        assert "Найдено" in results.text and "Введите номер" not in results.text
        assert "Summary" in (await chat(actor, callback=button_for(results, "Printer"))).text
    await chat(alice, "Printer has a paper jam")
    bob_answer = await chat(bob, "Bob-only draft")
    cancelled = await chat(bob, callback=button_for(bob_answer, "Отменить создание"))
    assert "Создание остановлено" in cancelled.text
    resumed = await chat(bob, callback=button_for(cancelled, "Продолжить сценарий"))
    assert "Bob-only draft" in resumed.text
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
        await TicketEventsRepo(session).add_event(
            ticket_id=ticket.ticket_id, device_id=ticket.device_id, agent_seq=None, event_type="chat_message",
            payload={"sender_role": "support", "visibility": "public", "text": "Длинный ответ. " * 200 + "Конец ответа."},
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
    api.send_text.side_effect = ["screen-a", "reply-1", "reply-2"]
    worker = VkTeamsNotifications(SETTINGS, sessions)
    await worker.send_due(api, limit=20)
    await worker.send_due(api, limit=20)
    sent = [(call.args[0], call.args[1], call.kwargs) for call in api.send_text.await_args_list]
    edits = [(call.args[0], call.args[2], call.kwargs) for call in api.edit_text.await_args_list]
    calls = sent + edits
    assert all(chat_id == alice.chat_id and "reply-internal" not in text for chat_id, text, _ in calls)
    assert not any("reply-public" in text or "Длинный ответ" in text for _, text, _ in edits)
    public_reply, = ((text, options) for _, text, options in sent if "Поддержка: reply-public" in text)
    assert f"Новое сообщение по обращению {ticket.ticket_code}" in public_reply[0]
    assert f"Статус: {requester_status_label_for_internal(ticket.status)}" in public_reply[0]
    long_reply, = (options for _, text, options in sent if "Длинный ответ" in text)
    full_reply = next(button["callbackData"] for row in long_reply["keyboard"] for button in row
                      if button["text"] == "Открыть сообщение целиком")
    page = await chat(alice, callback=full_reply)
    assert "Длинный ответ" in page.text
    for _ in range(10):
        if "Конец ответа." in page.text:
            break
        page = await chat(alice, callback=button_for(page, "Далее по сообщению"))
    assert "Конец ответа." in page.text
    keyboard = [button for row in public_reply[1]["keyboard"] for button in row]
    buttons = {button["text"]: button["callbackData"] for button in keyboard}
    assert buttons["Главное меню"] == "screen:menu"
    assert "недоступно" in (await chat(bob, callback=buttons["Ответить"])).text
    assert "reply-public" in (await chat(alice, callback=buttons["Открыть переписку"])).text
    entry = await chat(alice, callback=buttons["Ответить"])
    assert "Напишите" in entry.text and ticket.ticket_code in entry.text and ticket.title in entry.text
    sent = await chat(alice, "Ответ из уведомления")
    assert "Ответ отправлен" in sent.text and ticket.ticket_code in sent.text
    async with sessions.begin() as session:
        second = await TicketEventsRepo(session).create_ticket(
            str(uuid4()), None, "Another owned conversation", "Test", status="new", requester_id="vk-a",
        )
    search = await chat(alice, "/tickets")
    assert "Введите название" in search.text and button_for(search, "Общий список")
    assert button_for(search, "Главное меню")
    matches = await chat(alice, "OWNED another")
    assert second.ticket_code in (await chat(alice, callback=button_for(matches, second.title))).text
    assert second.ticket_code in (await chat(alice, "/reply")).text
    for text in ("First reply in second", "Second reply in second"):
        assert second.ticket_code in (await chat(alice, text)).text
    async with sessions() as session:
        repo = TicketEventsRepo(session)
        first_messages = await repo.get_recent_timeline_events(ticket.ticket_id, chat_visibility="public")
        second_messages = await repo.get_recent_timeline_events(second.ticket_id, chat_visibility="public")
        assert all("reply in second" not in item.payload.get("text", "") for item in first_messages)
        assert [item.payload.get("text") for item in second_messages] == ["First reply in second", "Second reply in second"]
    async with sessions() as session:
        statuses = list(await session.scalars(select(VkTeamsNotification.status)))
        assert statuses.count("sent") == len(calls) and set(statuses) <= {"sent", "skipped"}


async def test_ticket_search_reaches_history_beyond_first_hundred(test_engine, monkeypatch):
    monkeypatch.setenv("HELPDESK_VK_TEAMS_ENABLED", "1")
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    actor = PrivateChat("vk-history", "dm-history")
    now = datetime.now(timezone.utc)
    archive_title = "Oldest personal request"
    own = [
        Ticket(ticket_id=str(uuid4()), title=f"Own request {index}", description="Fixture", status="new",
               requester_id="vk-history", created_at=now)
        for index in range(104)
    ]
    own.append(Ticket(ticket_id=str(uuid4()), title=archive_title, description="Fixture", status="closed",
                      requester_id="vk-history", created_at=now - timedelta(days=10)))
    other = Ticket(ticket_id=str(uuid4()), title="Another user's request", description="Fixture", status="new",
                   requester_id="vk-other", created_at=now + timedelta(days=1))
    async with sessions.begin() as session:
        session.add(UiUser(user_login="vk-history", actor_role="user", password_hash="unused"))
        session.add_all([*own, other])
        await session.flush()
        assert await VkTeamsAccounts(session, SETTINGS.bot_id).link_account(actor, "vk-history")

    events = count(1)

    async def chat(message=None, callback=None):
        async with sessions.begin() as session:
            event = VkTeamsEvent(next(events), actor, text=message, callback_data=callback)
            return await conversation_reply(event, session, SETTINGS, None, [])

    def labels(prompt):
        return [button["text"] for row in (prompt.keyboard or []) for button in row]

    prompt = await chat("/tickets")
    assert "Введите название" in prompt.text
    listing = await chat(callback=button_for(prompt, "Общий список"))
    assert any("Own request" in label for label in labels(listing))
    assert not any("Another user's request" in label for label in labels(listing))
    assert "не найдено" in (await chat("Another user's request")).text
    assert "не найдено" in (await chat("%")).text
    archived = await chat("oldest personal")
    assert any(archive_title in label for label in labels(archived))
    page = await chat("own request")
    first_page = labels(page)
    history = [first_page]
    while any(button["text"] == "Следующие" for row in (page.keyboard or []) for button in row):
        assert len(history) < 35
        page = await chat("/more")
        history.append(labels(page))
    combined = [label for page_labels in history for label in page_labels]
    assert len(history) == 35
    assert all(f"{ticket.ticket_code} {ticket.title}" in combined for ticket in own[:-1])
    assert not any("Another user's request" in item for item in combined)
    assert labels(await chat("/more")) == history[-1]
    assert labels(await chat("/previous")) == history[-2]
    last = await chat("/more")
    assert labels(last) == history[-1]
    archived = await chat("oldest personal")
    assert archive_title in (await chat(callback=button_for(archived, archive_title))).text
    assert "недоступно" in (await chat("/open " + other.ticket_id)).text


async def test_ticket_history_reaches_older_public_replies_in_chat(test_engine):
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    actor = PrivateChat("vk-timeline", "dm-timeline")
    long_reply = "Полный текст старого ответа. " * 90
    async with sessions.begin() as session:
        session.add(UiUser(user_login="vk-timeline", actor_role="user", password_hash="unused"))
        await session.flush()
        assert await VkTeamsAccounts(session, SETTINGS.bot_id).link_account(actor, "vk-timeline")
        repo = TicketEventsRepo(session)
        ticket = await repo.create_ticket(str(uuid4()), None, "Timeline", "Test", status="new", requester_id="vk-timeline")
        for body, visibility in [(long_reply, "public"), ("Hidden note", "internal"), *(
            (f"new reply {index}", "public") for index in range(7)
        )]:
            await repo.add_event(
                ticket_id=ticket.ticket_id, device_id=None, agent_seq=None, event_type="chat_message",
                payload={"sender_role": "support", "visibility": visibility, "text": body},
            )

    events = count(1)

    async def chat(text=None, callback=None):
        async with sessions.begin() as session:
            return await conversation_reply(VkTeamsEvent(next(events), actor, text=text, callback_data=callback),
                                            session, SETTINGS, None, [])

    def callback_for(reply, title):
        return next(button["callbackData"] for row in reply.keyboard for button in row if button["text"] == title)

    current = await chat(f"/open {ticket.ticket_code}")
    assert "new reply 6" in current.text and "Полный текст" not in current.text
    older = await chat(callback=callback_for(current, "Более ранние сообщения"))
    assert ticket.ticket_code in older.text and "Полный текст" in older.text and "Hidden note" not in older.text
    details = await chat(callback=callback_for(older, "Читать сообщение 1 целиком"))
    assert ticket.ticket_code in details.text
    parts = [details.text.rsplit("\n\nЧасть", 1)[0]]
    while any(button["text"] == "Далее по сообщению" for row in details.keyboard for button in row):
        details = await chat(callback=callback_for(details, "Далее по сообщению"))
        parts.append(details.text.rsplit("\n\nЧасть", 1)[0])
    assert long_reply.rstrip() in "".join(parts)
