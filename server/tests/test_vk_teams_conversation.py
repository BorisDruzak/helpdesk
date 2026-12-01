"""Published Studio, requester isolation and delivery through one real database."""

from datetime import datetime, timedelta, timezone
from itertools import count
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import Ticket, TicketNotification, UiUser
from app.db.request_scenario_models import RequestStudioSession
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
from vk_teams.screens import get_chat_screen


pytestmark = pytest.mark.db_cleanup("full")
SETTINGS = VkTeamsSettings("123", "https://helpdesk.example.test", "test-value")


def button_for(reply, label):
    return next(button["callbackData"] for row in reply.keyboard for button in row if label in button["text"])


def draft_labels(reply):
    return [button["text"] for row in reply.keyboard for button in row
            if button["text"].startswith(("Черновик", "Продолжить сценарий"))]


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
        menu = await chat(actor, "/menu")
        assert not draft_labels(menu)
        prompt = await chat(actor, "/new")
        assert "Введите название нужной категории" in prompt.text and "Printer" not in prompt.text
        assert button_for(prompt, "Нет моего обращения") and button_for(prompt, "Общий список")
        assert button_for(prompt, "Отменить создание")
        assert not any(button["text"] == "Главное меню" for row in prompt.keyboard for button in row)
        category = await chat(actor, callback=button_for(prompt, "Session test"))
        cancelled = await chat(actor, callback=button_for(category, "Отменить создание"))
        assert not draft_labels(cancelled)
        async with sessions() as session:
            assert await session.scalar(select(RequestStudioSession.id).where(
                RequestStudioSession.owner_actor_id == actor.vk_user_id,
            )) is None
        await chat(actor, "/new")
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
    assert draft_labels(cancelled) == ["Черновик: Printer · Question"]
    resumed = await chat(bob, callback=button_for(cancelled, "Черновик: Printer · Question"))
    assert "Bob-only draft" in resumed.text
    await chat(bob, "/next")
    review_menu = await chat(bob, "/menu")
    assert draft_labels(review_menu) == ["Черновик: Printer · Review"]
    assert "Bob-only draft" in (await chat(bob, callback=button_for(review_menu, "Черновик: Printer · Review"))).text
    alice_review = await chat(alice, "/next")
    assert "paper jam" in alice_review.text and "Bob-only" not in alice_review.text
    confirmation = await chat(alice, "/next")
    button = confirmation.keyboard[0][0]["callbackData"]
    assert "устарела" in (await chat(bob, callback=button)).text
    assert "отправлено" in (await chat(alice, callback=button)).text
    assert "устарела" in (await chat(alice, callback=button)).text
    submitted_menu = await chat(alice, "/menu")
    assert not draft_labels(submitted_menu)
    assert "Bob-only draft" in (await chat(bob, "/next")).text

    async with sessions.begin() as session:
        draft = await session.scalar(select(RequestStudioSession).where(RequestStudioSession.owner_actor_id == "vk-b"))
        assert draft.answers == {"summary": "Bob-only draft"}
        draft.created_at = datetime.now(timezone.utc) - timedelta(days=2)
        draft.expires_at = draft.created_at + timedelta(days=1)
        tickets = list(await session.scalars(select(Ticket).where(Ticket.requester_id.in_(("vk-a", "vk-b")))))
        assert len(tickets) == 1
        ticket = tickets[0]
        link = await VkTeamsAccounts(session, SETTINGS.bot_id).active_link(alice)
        screen = await get_chat_screen(session, link.id)
        screen.state = {**screen.state, "screen_message_id": "existing-screen"}
        await TicketEventsRepo(session).add_event(
            ticket_id=ticket.ticket_id, device_id=ticket.device_id, agent_seq=None, event_type="status_changed",
            payload={"from_status": "new", "to_status": "waiting_on_user"},
        )
        for visibility in ("internal", "public"):
            await TicketEventsRepo(session).add_event(
                ticket_id=ticket.ticket_id, device_id=ticket.device_id, agent_seq=None, event_type="chat_message",
                payload={"sender_role": "support", "visibility": visibility, "text": f"reply-{visibility}"},
            )
        await TicketEventsRepo(session).add_event(
            ticket_id=ticket.ticket_id, device_id=ticket.device_id, agent_seq=None, event_type="chat_message",
            payload={"sender_role": "support", "visibility": "public", "text": "Длинный ответ. " * 200 + "Конец ответа."},
        )
    expired_menu = await chat(bob, "/menu")
    assert not draft_labels(expired_menu)
    denied = await chat(bob, "/open " + ticket.ticket_id)
    assert "недоступно" in denied.text and not any("url" in button for row in denied.keyboard for button in row)
    opened = await chat(alice, "/open " + ticket.ticket_id)
    assert "reply-public" in opened.text and "reply-internal" not in opened.text
    web_button = {
        "text": "Открыть в Helpdesk",
        "url": f"{SETTINGS.origin}/app/requester/tickets/{ticket.ticket_code}",
    }
    assert [web_button] in opened.keyboard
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
    api.send_text.return_value = "outgoing-notice"
    worker = VkTeamsNotifications(SETTINGS, sessions)
    await worker.send_due(api, limit=20)
    await worker.send_due(api, limit=20)
    sent = [(call.args[0], call.args[1], call.kwargs) for call in api.send_text.await_args_list]
    api.edit_text.assert_not_awaited()
    api.delete_message.assert_not_awaited()
    assert len(sent) == 3
    assert all(chat_id == alice.chat_id and "reply-internal" not in text for chat_id, text, _ in sent)
    assert all([web_button] in options["keyboard"] for _, _, options in sent)
    ticket_heading = f"Обращение {ticket.ticket_code} · {ticket.title}"
    (status_text, status_options), = ((text, options) for _, text, options in sent if "Стало:" in text)
    assert status_text.startswith(
        f"🔄 Статус обращения изменён\n{ticket_heading}\n\n"
        f"Было: {requester_status_label_for_internal('new')}\n"
        f"Стало: {requester_status_label_for_internal('waiting_on_user')}"
    )
    assert status_options["keyboard"][0][0]["text"] == "Открыть переписку"
    public_reply, = ((text, options) for _, text, options in sent if "\n\nreply-public" in text)
    assert public_reply[0].startswith(f"💬 Новый ответ поддержки\n{ticket_heading}\n")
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
    buttons = {button["text"]: button["callbackData"] for button in keyboard if "callbackData" in button}
    assert buttons["Главное меню"] == "screen:menu"
    assert "недоступно" in (await chat(bob, callback=buttons["Ответить"])).text
    assert "reply-public" in (await chat(alice, callback=buttons["Открыть переписку"])).text
    entry = await chat(alice, callback=buttons["Ответить"])
    assert "Напишите" in entry.text and ticket.ticket_code in entry.text and ticket.title in entry.text
    sent_reply = await chat(alice, "Ответ из уведомления")
    assert "Ответ отправлен" in sent_reply.text and ticket.ticket_code in sent_reply.text
    async with sessions.begin() as session:
        second = await TicketEventsRepo(session).create_ticket(
            str(uuid4()), None, "Another owned conversation", "Test", status="new", requester_id="vk-a",
        )
    menu = await chat(alice, "/menu")
    listing = await chat(alice, callback=button_for(menu, "Мои обращения"))
    assert button_for(listing, second.title)
    assert button_for(listing, "Главное меню")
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
        assert statuses.count("sent") == len(sent) and set(statuses) <= {"sent", "skipped"}


async def test_ticket_search_reaches_history_beyond_first_hundred(test_engine, monkeypatch):
    monkeypatch.setenv("HELPDESK_VK_TEAMS_ENABLED", "1")
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    actor = PrivateChat("vk-history", "dm-history")
    now = datetime.now(timezone.utc)
    oldest_title = "Oldest personal request"
    own = [
        Ticket(ticket_id=str(uuid4()), title=f"Own request {index}", description="Fixture", status="new",
               requester_id="vk-history", created_at=now)
        for index in range(104)
    ]
    own.append(Ticket(ticket_id=str(uuid4()), title=oldest_title, description="Fixture", status="resolved",
                      requester_id="vk-history", created_at=now - timedelta(days=10)))
    closed = [
        Ticket(ticket_id=str(uuid4()), title=f"Own request closed {index}", description="Fixture", status="closed",
               requester_id="vk-history", created_at=now + timedelta(days=1))
        for index in range(5)
    ]
    other = Ticket(ticket_id=str(uuid4()), title="Another user's request", description="Fixture", status="new",
                   requester_id="vk-other", created_at=now + timedelta(days=1))
    async with sessions.begin() as session:
        session.add(UiUser(user_login="vk-history", actor_role="user", password_hash="unused"))
        session.add_all([*own, *closed, other])
        await session.flush()
        assert await VkTeamsAccounts(session, SETTINGS.bot_id).link_account(actor, "vk-history")

    events = count(1)

    async def chat(message=None, callback=None):
        async with sessions.begin() as session:
            event = VkTeamsEvent(next(events), actor, text=message, callback_data=callback)
            return await conversation_reply(event, session, SETTINGS, None, [])

    def labels(prompt):
        return [button["text"] for row in (prompt.keyboard or []) for button in row]

    listing = await chat("/tickets")
    assert "для поиска" in listing.text
    assert sum("Own request" in label for label in labels(listing)) == 3
    assert not any("Another user's request" in label for label in labels(listing))
    assert not any("closed" in label for label in labels(listing))
    assert "не найдено" in (await chat("request closed")).text
    assert "не найдено" in (await chat("Another user's request")).text
    assert "не найдено" in (await chat("%")).text
    oldest = await chat("oldest personal")
    assert any(oldest_title in label for label in labels(oldest))
    assert labels(await chat(callback=button_for(oldest, "Общий список"))) == labels(listing)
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
    assert not any("closed" in item for item in combined)
    assert labels(await chat("/more")) == history[-1]
    assert labels(await chat("/previous")) == history[-2]
    last = await chat("/more")
    assert labels(last) == history[-1]
    oldest = await chat("oldest personal")
    history = await chat(callback=button_for(oldest, oldest_title))
    assert oldest_title in history.text and "Проверьте решение" in history.text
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


async def test_requester_can_close_or_reopen_the_current_resolution_in_vk_teams(test_engine, monkeypatch):
    monkeypatch.setenv("HELPDESK_VK_TEAMS_ENABLED", "1")
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    owner = PrivateChat("vk-resolution-owner", "dm-resolution-owner")
    other = PrivateChat("vk-resolution-other", "dm-resolution-other")
    confirmation = {"pending": True, "request_id": str(uuid4())}
    async with sessions.begin() as session:
        accounts = VkTeamsAccounts(session, SETTINGS.bot_id)
        for actor in (owner, other):
            session.add(UiUser(user_login=actor.vk_user_id, actor_role="user", password_hash="unused"))
            await session.flush()
            assert await accounts.link_account(actor, actor.vk_user_id)
        repo = TicketEventsRepo(session)
        tickets = []
        for title in ("Confirm", "Reject", "No pending resolution"):
            ticket = await repo.create_ticket(str(uuid4()), None, title, "Test", status="resolved", requester_id=owner.vk_user_id)
            ticket.resolved_at = datetime.now(timezone.utc)
            if title != "No pending resolution":
                ticket.custom_fields = {"resolution_confirmation": confirmation, "resolution_confirmation_pending": True}
            tickets.append(ticket)
        to_close, to_reopen, no_pending = tickets
        await repo.add_event(
            ticket_id=to_reopen.ticket_id, device_id=None, agent_seq=None, event_type="chat_message",
            payload={"sender_role": "support", "visibility": "public", "text": "Проверьте решение."},
        )

    events = count(1)

    async def chat(actor=owner, *, text=None, callback=None, pushes=None):
        async with sessions.begin() as session:
            return await conversation_reply(
                VkTeamsEvent(next(events), actor, text=text, callback_data=callback),
                session, SETTINGS, None, pushes if pushes is not None else [],
            )

    async def buttons_from_notice(text):
        api = AsyncMock()
        await VkTeamsNotifications(SETTINGS, sessions).send_due(api, limit=20)
        sent = next(
            call for call in api.send_text.await_args_list
            if call.args[0] == owner.chat_id and text in call.args[1]
        )
        return {button["text"]: button["callbackData"] for row in sent.kwargs["keyboard"]
                for button in row if "callbackData" in button}

    notice_buttons = await buttons_from_notice("Проверьте решение.")
    confirm_from_notice = notice_buttons["Подтвердить и закрыть"]
    reject_from_notice = notice_buttons["Решение не помогло"]
    denied = await chat(other, callback=confirm_from_notice)
    assert "Обращение недоступно" in denied.text and to_reopen.ticket_code not in denied.text

    async with sessions.begin() as session:
        renewed = await session.get(Ticket, to_reopen.ticket_id)
        renewed.custom_fields = {
            "resolution_confirmation": {"pending": True, "request_id": str(uuid4())},
            "resolution_confirmation_pending": True,
        }
        await TicketEventsRepo(session).add_event(
            ticket_id=to_reopen.ticket_id, device_id=None, agent_seq=None, event_type="chat_message",
            payload={"sender_role": "support", "visibility": "public", "text": "Проверьте новое решение."},
        )
    outdated = await chat(callback=confirm_from_notice)
    assert "Решение изменилось" in outdated.text
    async with sessions.begin() as session:
        assert (await session.get(Ticket, to_reopen.ticket_id)).status == "resolved"

    current = await chat(text=f"/open {to_close.ticket_code}")
    confirm_from_history = button_for(current, "Подтвердить и закрыть")
    button_for(current, "Решение не помогло")
    close_pushes = []
    closed = await chat(callback=confirm_from_history, pushes=close_pushes)
    assert "Обращение закрыто" in closed.text and to_close.ticket_code in closed.text
    assert "Подтвердить и закрыть" not in repr(closed.keyboard)
    assert [event[2] for event in close_pushes] == ["status_changed"]

    fresh_notice = await buttons_from_notice("Проверьте новое решение.")
    reopen_pushes = []
    reopened = await chat(callback=fresh_notice["Решение не помогло"], pushes=reopen_pushes)
    assert reopened.text.startswith("Обращение возвращено в работу.") and to_reopen.ticket_code in reopened.text
    assert [event[2] for event in reopen_pushes] == ["chat_message"]
    repeat_pushes = []
    assert "Решение изменилось" in (await chat(callback=reject_from_notice, pushes=repeat_pushes)).text
    assert not repeat_pushes

    inactive = await chat(text=f"/open {no_pending.ticket_code}")
    assert "Подтвердить и закрыть" not in repr(inactive.keyboard)
    assert "Решение не помогло" not in repr(inactive.keyboard)
    async with sessions.begin() as session:
        persisted_close = await session.get(Ticket, to_close.ticket_id)
        assert persisted_close.status == "closed" and persisted_close.closed_at is not None
        assert persisted_close.custom_fields["resolution_confirmation"]["pending"] is False
        assert persisted_close.custom_fields["resolution_confirmation"]["responded_option_id"] == "confirm"
        persisted_reopen = await session.get(Ticket, to_reopen.ticket_id)
        assert persisted_reopen.status == "in_progress" and persisted_reopen.reopen_count == 1
        assert persisted_reopen.custom_fields["resolution_confirmation"]["pending"] is False
        assert persisted_reopen.custom_fields["resolution_confirmation"]["responded_option_id"] == "reject"
