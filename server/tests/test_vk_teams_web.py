from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import UiToken, UiUser
from app.repos.auth_tokens_repo import AuthTokensRepo
from auth.middleware import WEB_SESSION_COOKIE_NAME, auth_middleware
from auth.rate_limit import reset_rate_limits
from routes import setup_routes
from vk_teams.config import SETTINGS_KEY, VkTeamsSettings
from vk_teams.identity import PrivateChat, VkTeamsIdentityRepo
from vk_teams.login_links import private_confirmation_link
from web_api.vk_teams_handlers import BROWSER_COOKIE


pytestmark = pytest.mark.db_cleanup("full")
ORIGIN = "https://helpdesk.example.test"
API = "/api/web/session/vk-teams"


async def test_bound_exchange_requires_same_browser_and_authorizes_only_requester(test_engine, monkeypatch):
    reset_rate_limits()
    monkeypatch.setenv("HELPDESK_VK_TEAMS_ENABLED", "true")
    settings = VkTeamsSettings("123", ORIGIN, "fixture-value")
    app = web.Application(middlewares=[auth_middleware])
    app["state"] = SimpleNamespace(users={})
    app[SETTINGS_KEY] = settings
    setup_routes(app)
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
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

    async with TestClient(TestServer(app)) as client:
        assert (await client.post(API + "/start", headers={"Origin": "https://example.test"})).status == 403

        async def begin():
            response = await client.post(API + "/start", headers={"Origin": ORIGIN})
            assert response.status == 200
            browser = response.cookies[BROWSER_COOKIE]
            assert browser["secure"] and browser["httponly"]
            data = (await response.json())["data"]
            start = parse_qs(urlsplit(data["bot_url"]).query)["start"][0]
            async with sessions.begin() as session:
                proof = await VkTeamsIdentityRepo(session, settings.bot_id).issue_proof(
                    PrivateChat("recognized-vk", "recognized-dm"), intent_id=start.removeprefix("hl_"),
                )
            return browser.value, {"fragment": "#" + urlsplit(private_confirmation_link(ORIGIN, proof)).fragment}

        browser, body = await begin()
        response = await client.post(API + "/inspect", json=body, headers={"Origin": ORIGIN})
        assert response.status == 400
        headers = {"Origin": ORIGIN, "Cookie": f"{BROWSER_COOKIE}={browser}"}
        response = await client.post(API + "/inspect", json=body, headers=headers)
        assert (await response.json())["data"]["mode"] == "existing_login_required"
        response = await client.post(API + "/complete", json=body, headers=headers)
        assert response.status == 401
        headers["Cookie"] += f"; {WEB_SESSION_COOKIE_NAME}=http-fixture-user"
        response = await client.post(API + "/complete", json=body, headers=headers)
        assert response.status == 200
        assert (await response.json())["data"] == {"connected": True, "signed_in": False}
        assert (await client.post(API + "/complete", json=body, headers=headers)).status == 400

        browser, body = await begin()
        response = await client.post(API + "/complete", json=body, headers={"Origin": ORIGIN, "Cookie": f"{BROWSER_COOKIE}={browser}"})
        assert response.status == 200
        issued = response.cookies[WEB_SESSION_COOKIE_NAME]
        assert issued["secure"] and issued["httponly"]
        user_headers = {"Authorization": f"Bearer {issued.value}"}
        response = await client.get("/api/web/session/me", headers={"Cookie": f"{WEB_SESSION_COOKIE_NAME}={issued.value}"})
        assert (await response.json())["data"]["login_method"] == "vk_teams"
        response = await client.get(API + "/link", headers=user_headers)
        assert (await response.json())["data"]["connected"] is True
        assert (await client.get("/api/web/admin/vk-teams", headers=user_headers)).status == 403
        response = await client.get("/api/web/admin/vk-teams", headers={"Authorization": "Bearer http-fixture-admin"})
        report = (await response.json())["data"]
        assert report["accounts"][0]["user_login"] == "vk-http"
        assert report["activity"][0]["action"] == "browser_login"

        response = await client.delete(API + "/link", headers={**user_headers, "Origin": ORIGIN})
        assert response.status == 200
        assert (await client.get(API + "/link", headers=user_headers)).status == 401
