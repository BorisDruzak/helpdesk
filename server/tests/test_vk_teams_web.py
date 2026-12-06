from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import UiToken, UiUser
from app.db.vk_teams_models import VkTeamsConversation, VkTeamsLoginIntent
from app.repos.auth_tokens_repo import AuthTokensRepo
from app.repos.ticket_events_repo import TicketEventsRepo
from auth.middleware import WEB_SESSION_COOKIE_NAME, auth_middleware
from auth.rate_limit import reset_rate_limits
from routes import setup_routes
from vk_teams.accounts import VkTeamsAccounts
from vk_teams.api import VkTeamsApiError, VkTeamsEvent, decode_event
from vk_teams.config import SETTINGS_KEY, VkTeamsSettings
from vk_teams.identity import PrivateChat
from vk_teams.runner import VkTeamsRunner
from web_api.vk_teams_handlers import BROWSER_COOKIE, HANDOFF_COOKIE


pytestmark = pytest.mark.db_cleanup("full")
ORIGIN = "https://helpdesk.example.test"
API = "/api/web/session/vk-teams"


async def test_cloud_chat_login_button_sends_and_acknowledges_one_proof(test_engine):
    settings = VkTeamsSettings("123", ORIGIN, "fixture-value", link_handoff_enabled=True)
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    runner = VkTeamsRunner(settings, test_engine, sessions)
    api = AsyncMock()
    api.send_text.side_effect = ["login-1", "login-2", "login-3"]
    event = decode_event({
        "eventId": 40,
        "type": "callbackQuery",
        "payload": {
            "from": {"userId": "345"},
            "message": {"chat": {"chatId": "345", "type": "private"}, "from": {"userId": "123"}},
            "queryId": "fixture-query",
            "callbackData": "login",
        },
    }, bot_id=settings.bot_id)

    await runner._handle(api, event)
    await runner._handle(api, event)

    api.answer_callback.assert_awaited_once_with("fixture-query")
    api.send_text.assert_awaited_once()
    api.edit_text.assert_not_awaited()
    assert api.send_text.await_args.args[0] == "345"
    button = api.send_text.await_args.kwargs["keyboard"][0][0]
    assert button["text"] == "Войти в Helpdesk"
    fragment = parse_qs(urlsplit(button["url"]).query)
    async with sessions() as session:
        intent = (await session.scalars(select(VkTeamsLoginIntent))).one()
        assert intent.id == fragment["intent"][0]
        assert intent.vk_user_id == intent.chat_id == "345"
        assert intent.proof_hash != fragment["proof"][0]

    restarted = VkTeamsRunner(settings, test_engine, sessions)
    await restarted._handle(api, VkTeamsEvent(41, event.actor, callback_id="second-query", callback_data="login"))
    assert api.send_text.await_count == 2
    api.delete_message.assert_awaited_once_with("345", "login-1")
    assert api.send_text.await_args.kwargs["keyboard"][0][0]["url"] != button["url"]
    assert api.answer_callback.await_count == 2
    api.answer_callback.assert_awaited_with("second-query")

    await restarted._handle(api, VkTeamsEvent(42, PrivateChat("346", "346"), text="/login"))
    assert api.send_text.await_args.args[0] == "346"
    api.edit_text.assert_not_awaited()


async def test_unlinked_menu_opens_standard_helpdesk_login_in_one_click(test_engine):
    settings = VkTeamsSettings("123", ORIGIN, "fixture-value", link_handoff_enabled=True)
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    actor = PrivateChat("fixture-vk-user", "fixture-vk-chat")
    api = AsyncMock()
    api.send_text.return_value = "first-prompt"

    await VkTeamsRunner(settings, test_engine, sessions)._handle(api, VkTeamsEvent(1, actor, text="/menu"))

    button = api.send_text.await_args.kwargs["keyboard"][0][0]
    assert button["text"] == "Войти в Helpdesk"
    assert "callbackData" not in button
    target = urlsplit(button["url"])
    assert target.netloc == "helpdesk.example.test" and target.path == API + "/open"
    params = parse_qs(target.query)
    async with sessions() as session:
        intent = (await session.scalars(select(VkTeamsLoginIntent))).one()
        assert intent.id == params["intent"][0] and intent.browser_hash is None
        assert intent.vk_user_id == actor.vk_user_id and intent.chat_id == actor.chat_id

    app = web.Application(middlewares=[auth_middleware])
    app[SETTINGS_KEY] = settings
    setup_routes(app)
    async with TestClient(TestServer(app)) as client:
        result = await client.get(target.path + "?" + target.query, allow_redirects=False)
        assert result.status == 303
        assert result.headers["Location"] == ORIGIN + "/app/login?vk_teams=1"


@pytest.mark.no_db
async def test_open_link_redirects_into_standard_login_without_claiming_the_code():
    app = web.Application(middlewares=[auth_middleware])
    app[SETTINGS_KEY] = VkTeamsSettings("123", ORIGIN, "fixture-value", link_handoff_enabled=True)
    setup_routes(app)
    fields = {"intent": "a" * 32, "proof": "Z" * 43}
    async with TestClient(TestServer(app)) as client:
        for _ in range(2):
            res = await client.get(API + "/open", params=fields, allow_redirects=False)
            assert res.status == 303
            assert res.headers["Cache-Control"] == "no-store"
            assert res.headers["Referrer-Policy"] == "no-referrer"
            cookie = res.cookies[HANDOFF_COOKIE]
            assert cookie["secure"] and cookie["httponly"] and cookie["samesite"] == "Lax"
            assert cookie["path"] == "/" and cookie["max-age"] == "300"
            assert cookie.value == fields["intent"] + "." + fields["proof"]
            target = urlsplit(res.headers["Location"])
            assert target.netloc == "helpdesk.example.test" and target.path == "/app/login"
            assert target.query == "vk_teams=1" and not target.fragment
        invalid = await client.get(API + "/open", params={**fields, "next": "https://example.test"}, allow_redirects=False)
        assert invalid.status == 400


async def test_bound_chat_stays_after_user_message_and_edits_on_click_after_reload(test_engine):
    settings = VkTeamsSettings("123", ORIGIN, "fixture-value")
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    actor = PrivateChat("vk-screen", "screen-dm")
    async with sessions.begin() as session:
        session.add(UiUser(user_login="vk-screen", actor_role="user", password_hash="unused"))
        await session.flush()
        await VkTeamsAccounts(session, settings.bot_id).link_account(actor, "vk-screen")
    api = AsyncMock()
    api.send_text.side_effect = ["screen-1", "login-prompt", "screen-2", "unlinked"]
    await VkTeamsRunner(settings, test_engine, sessions)._handle(api, VkTeamsEvent(1, actor, text="/menu"))
    menu = {button["text"]: button for row in api.send_text.await_args.kwargs["keyboard"] for button in row}
    assert menu["Открыть веб-версию"] == {"text": "Открыть веб-версию", "url": ORIGIN + "/app"}
    request_login = menu["Получить ссылку для входа"]
    assert "url" not in request_login
    assert not any(label.startswith("Войти") for label in menu)
    assert "аккаунтом Helpdesk vk-screen." in api.send_text.await_args.args[1]
    restarted = VkTeamsRunner(settings, test_engine, sessions)
    await restarted._handle(api, VkTeamsEvent(2, actor, callback_id="login-click",
                                             callback_data=request_login["callbackData"]))
    confirmation = api.send_text.await_args.kwargs["keyboard"][0][0]
    assert confirmation["text"] == "Подтвердить в Helpdesk"
    assert urlsplit(confirmation["url"]).path == "/app/auth/vk-teams"
    await restarted._handle(api, VkTeamsEvent(3, actor, text="/new"))
    assert api.send_text.await_count == 3
    api.delete_message.assert_awaited_once_with(actor.chat_id, "screen-1")
    keyboard = api.send_text.await_args.kwargs["keyboard"]
    callback = next(button["callbackData"] for row in keyboard for button in row if button["text"] == "Общий список")
    await restarted._handle(api, VkTeamsEvent(4, actor, callback_data=callback))
    api.edit_text.assert_awaited_once()
    assert api.edit_text.await_args.args[:2] == (actor.chat_id, "screen-2")
    assert "Введите название нужной категории" in api.edit_text.await_args.args[2]
    async with sessions() as session:
        row = (await session.scalars(select(VkTeamsConversation))).one()
        assert row.state["screen_message_id"] == "screen-2"
    await restarted._handle(api, VkTeamsEvent(5, PrivateChat("unlinked", "other-dm"), text="/menu"))
    assert "vk-screen" not in api.send_text.await_args.args[1]
    assert api.send_text.await_args.kwargs["keyboard"][0][0]["text"] == "Войти в Helpdesk"


@pytest.mark.parametrize("message", [
    {"text": "Добрый день"},
    {"parts": [{"type": "sticker", "payload": {}}]},
    {"parts": [{"type": "file", "payload": {"fileId": "fixture-file"}}]},
], ids=["text", "sticker", "file"])
async def test_message_outside_input_moves_main_menu_to_the_end(test_engine, message):
    settings = VkTeamsSettings("123", ORIGIN, "fixture-value")
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    actor = PrivateChat("vk-idle", "idle-dm")
    async with sessions.begin() as session:
        session.add(UiUser(user_login="vk-idle", actor_role="user", password_hash="unused"))
        await session.flush()
        await VkTeamsAccounts(session, settings.bot_id).link_account(actor, "vk-idle")
        ticket = await TicketEventsRepo(session).create_ticket(
            str(uuid4()), None, "Fixture", "Test", status="new", requester_id="vk-idle",
        )

    api = AsyncMock()
    api.send_text.side_effect = ["ticket-card", "latest-menu"]
    runner = VkTeamsRunner(settings, test_engine, sessions)
    await runner._handle(api, VkTeamsEvent(1, actor, text=f"/open {ticket.ticket_code}"))
    assert ticket.ticket_code in api.send_text.await_args.args[1]
    inbound = decode_event({
        "eventId": 2,
        "type": "newMessage",
        "payload": {"from": {"userId": actor.vk_user_id}, "chat": {"type": "private", "chatId": actor.chat_id}, **message},
    }, bot_id=settings.bot_id)
    await runner._handle(api, inbound)

    assert api.send_text.await_count == 2
    keyboard = api.send_text.await_args.kwargs["keyboard"]
    assert {"Новое обращение", "Мои обращения"} <= {button["text"] for row in keyboard for button in row}
    api.delete_message.assert_awaited_once_with(actor.chat_id, "ticket-card")
    api.edit_text.assert_not_awaited()
    api.download_file.assert_not_awaited()


async def test_bound_exchange_requires_same_browser_and_authorizes_only_requester(test_engine, monkeypatch):
    reset_rate_limits()
    monkeypatch.setenv("HELPDESK_VK_TEAMS_ENABLED", "true")
    settings = VkTeamsSettings("123", ORIGIN, "fixture-value", link_handoff_enabled=True)
    app = web.Application(middlewares=[auth_middleware])
    app["state"] = SimpleNamespace(users={})
    app[SETTINGS_KEY] = settings
    setup_routes(app)
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    actor = PrivateChat("recognized-vk", "recognized-dm")
    runner = VkTeamsRunner(settings, test_engine, sessions)
    api = AsyncMock()
    api.send_text.return_value = "login-first"
    event_id = 0
    async with sessions.begin() as session:
        session.add_all([
            UiUser(user_login="vk-http", actor_role="user", password_hash="unused"),
            UiUser(user_login="vk-http-admin", actor_role="admin", password_hash="unused"),
        ])
        await session.flush()
        session.add_all([
            UiToken(token_hash=AuthTokensRepo.hash_token("http-fixture-user"), token_prefix="fixture", user_login="vk-http", actor_role="user"),
            UiToken(token_hash=AuthTokensRepo.hash_token("http-fixture-admin"), token_prefix="fixture", user_login="vk-http-admin", actor_role="admin"),
        ])
        tickets = TicketEventsRepo(session)
        own_ticket = await tickets.create_ticket(str(uuid4()), None, "Own ticket", "", requester_id="vk-http")
        other_ticket = await tickets.create_ticket(str(uuid4()), None, "Other ticket", "", requester_id="vk-http-admin")

    async with TestClient(TestServer(app)) as client:
        assert (await client.post(API + "/start", headers={"Origin": "https://example.test"})).status == 403

        async def begin():
            nonlocal event_id
            response = await client.post(API + "/start", headers={"Origin": ORIGIN})
            assert response.status == 200
            browser = response.cookies[BROWSER_COOKIE]
            assert browser["secure"] and browser["httponly"]
            data = (await response.json())["data"]
            start = parse_qs(urlsplit(data["bot_url"]).query)["start"][0]
            event_id += 1
            await runner._handle(api, VkTeamsEvent(event_id, actor, text=f"/start {start}"))
            button = api.send_text.await_args.kwargs["keyboard"][0][0]
            return browser.value, {"fragment": "#" + urlsplit(button["url"]).query}

        browser, body = await begin()
        landing = await client.get(API + "/open?" + body["fragment"][1:], allow_redirects=False)
        assert landing.status == 303
        cookie = landing.cookies[HANDOFF_COOKIE].value
        callback_headers = {"Origin": ORIGIN, "Cookie": f"{HANDOFF_COOKIE}={cookie}"}
        response = await client.post(API + "/inspect", json={}, headers=callback_headers)
        assert response.status == 400
        headers = {**callback_headers, "Cookie": callback_headers["Cookie"] + f"; {BROWSER_COOKIE}={browser}"}
        response = await client.post(API + "/inspect", json={}, headers=headers)
        preview = (await response.json())["data"]
        assert preview["mode"] == "existing_login_required"
        body = {"confirmation_id": preview["confirmation_id"]}
        assert (await client.post(API + "/complete", json={"confirmation_id": "f" * 32}, headers=headers)).status == 400
        assert (await client.post(API + "/complete", json={}, headers=headers)).status == 400
        response = await client.post(API + "/complete", json=body, headers=headers)
        assert response.status == 401
        await runner._deliver_login_menus(api)
        api.edit_text.assert_not_awaited()
        headers["Cookie"] += f"; {WEB_SESSION_COOKIE_NAME}=http-fixture-user"
        response = await client.post(API + "/complete", json=body, headers=headers)
        assert response.status == 200
        assert response.cookies[HANDOFF_COOKIE]["max-age"] == "0"
        assert (await response.json())["data"] == {"connected": True, "signed_in": False}
        assert (await client.post(API + "/complete", json=body, headers=headers)).status == 400
        restarted = VkTeamsRunner(settings, test_engine, sessions)
        await restarted._deliver_login_menus(api)
        await restarted._deliver_login_menus(api)
        api.edit_text.assert_awaited_once()
        assert api.edit_text.await_args.args[:2] == (actor.chat_id, "login-first")
        assert api.edit_text.await_args.args[2].startswith("Вы вошли в бот под аккаунтом Helpdesk vk-http.")
        assert api.edit_text.await_args.kwargs["keyboard"][0][0]["text"] == "Новое обращение"
        api.send_text.assert_awaited_once()

        api.send_text.return_value = "login-repeat"
        menu = api.edit_text.await_args.kwargs["keyboard"]
        login = next(button for row in menu for button in row if button["text"] == "Получить ссылку для входа")
        event_id += 1
        await restarted._handle(api, VkTeamsEvent(event_id, actor, callback_id="web-login",
                                                  callback_data=login["callbackData"]))
        handoff = urlsplit(api.send_text.await_args.kwargs["keyboard"][0][0]["url"])
        landing = await client.get(handoff.path + "?" + handoff.query, allow_redirects=False)
        assert landing.status == 303
        cookie = landing.cookies[HANDOFF_COOKIE].value
        headers = {"Origin": ORIGIN, "Cookie": f"{HANDOFF_COOKIE}={cookie}"}
        preview = await client.post(API + "/inspect", json={}, headers=headers)
        assert preview.status == 200
        confirmation = (await preview.json())["data"]
        assert confirmation["mode"] == "confirm"
        body = {"confirmation_id": confirmation["confirmation_id"]}
        response = await client.post(API + "/complete", json=body, headers=headers)
        assert response.status == 200
        api.delete_message.side_effect = VkTeamsApiError("network_error")
        await restarted._deliver_login_menus(api)
        assert api.edit_text.await_count == 2
        assert api.edit_text.await_args.args[1] == "login-repeat"
        api.delete_message.assert_awaited_once_with(actor.chat_id, "login-first")
        menu = api.edit_text.await_args.kwargs["keyboard"]
        api.delete_message.side_effect = None
        await restarted._handle(api, VkTeamsEvent(event_id + 1, actor, callback_data=menu[0][0]["callbackData"]))
        assert api.delete_message.await_count == 2
        assert api.edit_text.await_count == 3
        issued = response.cookies[WEB_SESSION_COOKIE_NAME]
        assert issued["secure"] and issued["httponly"]
        user_headers = {"Authorization": f"Bearer {issued.value}"}
        response = await client.get("/api/web/session/me", headers={"Cookie": f"{WEB_SESSION_COOKIE_NAME}={issued.value}"})
        assert (await response.json())["data"]["login_method"] == "vk_teams"
        response = await client.get(API + "/link", headers=user_headers)
        assert (await response.json())["data"]["connected"] is True
        detail = "/api/web/requester/tickets/"
        assert (await client.get(detail + own_ticket.ticket_code)).status == 401
        response = await client.get(detail + own_ticket.ticket_code, headers=user_headers)
        assert response.status == 200 and (await response.json())["data"]["ticket"]["title"] == "Own ticket"
        assert (await client.get(detail + other_ticket.ticket_code, headers=user_headers)).status == 404
        assert (await client.get("/api/web/admin/vk-teams", headers=user_headers)).status == 403
        response = await client.get("/api/web/admin/vk-teams", headers={"Authorization": "Bearer http-fixture-admin"})
        report = (await response.json())["data"]
        assert report["accounts"][0]["user_login"] == "vk-http"
        assert any(event["action"] == "browser_login" and event["outcome"] == "success"
                   for event in report["activity"])

        response = await client.delete(API + "/link", headers={**user_headers, "Origin": ORIGIN})
        assert response.status == 200
        assert (await client.get(API + "/link", headers=user_headers)).status == 401
