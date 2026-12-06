"""Browser handoff endpoints and the Helpdesk administrator bot dashboard API."""

import json
from asyncio import IncompleteReadError

from aiohttp import web
from sqlalchemy import select

from app.db import get_session
from app.db.vk_teams_models import VkTeamsAccountLink, VkTeamsActivity, VkTeamsBotState
from app.repos.ui_users_repo import normalize_user_login
from auth.context import AuthContext, AuthType
from auth.middleware import WEB_SESSION_COOKIE_NAME, extract_auth_context, extract_token_from_web_cookie, require_auth
from auth.rate_limit import check_rate_limit, client_ip, rate_limited_response
from vk_teams.accounts import SESSION_TTL, VkTeamsAccounts
from vk_teams.config import SETTINGS_KEY, VkTeamsSettings
from vk_teams.identity import LOGIN_TTL, VkTeamsIdentityRepo
from vk_teams.login_chat import queue_login_menu
from vk_teams.login_links import VK_TEAMS_LOGIN_PATH, browser_link, parse_login_fragment


BROWSER_COOKIE = "__Host-helpdesk_vk_login"
HANDOFF_COOKIE = "__Host-helpdesk_vk_proof"
DASHBOARD_PAGE_SIZE = 25


def _reply(data=None, *, error=None, status=200):
    body = {"status": "error", "error_code": error} if error else {"status": "success", "data": data}
    return web.json_response(body, status=status, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


def _origin_allowed(request: web.Request, settings: VkTeamsSettings) -> bool:
    return request.headers.get("Origin") == settings.origin


def _guard(request: web.Request, scope: str) -> VkTeamsSettings | web.Response:
    settings = request.app.get(SETTINGS_KEY)
    if settings is None:
        return _reply(error="VK_TEAMS_DISABLED", status=404)
    if not _origin_allowed(request, settings):
        return _reply(error="CSRF_ORIGIN_MISMATCH", status=403)
    if not check_rate_limit("vk-teams-" + scope, client_ip(request), limit=30, window_seconds=60):
        response = rate_limited_response()
        response.headers["Cache-Control"] = "no-store"
        return response
    return settings


async def _request_proof(request: web.Request, *, complete: bool):
    if request.content_type != "application/json":
        return None
    # Bound the public request even when Content-Length is omitted.
    try:
        await request.content.readexactly(513)
    except IncompleteReadError as exc:
        raw = exc.partial
    else:
        return None
    try:
        body = json.loads(raw)
    except (ValueError, UnicodeError):
        return None
    if isinstance(body, dict) and set(body) == {"fragment"}:
        return parse_login_fragment(body["fragment"])
    if isinstance(body, dict) and set(body) == ({"confirmation_id"} if complete else set()):
        intent, separator, secret = request.cookies.get(HANDOFF_COOKIE, "").partition(".")
        if separator and (not complete or body["confirmation_id"] == intent):
            return parse_login_fragment(f"intent={intent}&proof={secret}")
    return None


async def _browser_actor(request: web.Request) -> AuthContext | None:
    if not extract_token_from_web_cookie(request):
        return None
    ctx = await extract_auth_context(request)
    if ctx is None or ctx.auth_type != AuthType.UI_TOKEN:
        return None
    return ctx


async def handle_vk_teams_capability(request):
    return _reply({"enabled": request.app.get(SETTINGS_KEY) is not None})


async def handle_vk_teams_open(request):
    settings = request.app.get(SETTINGS_KEY)
    if settings is None or not settings.link_handoff_enabled:
        return _reply(error="VK_TEAMS_DISABLED", status=404)
    proof = parse_login_fragment(request.rel_url.raw_query_string)
    if proof is None:
        return _reply(error="VK_LOGIN_INVALID", status=400)
    response = web.Response(status=303, headers={
        "Location": settings.origin + VK_TEAMS_LOGIN_PATH,
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
    })
    response.set_cookie(HANDOFF_COOKIE, f"{proof.intent_id}.{proof.secret}",
                        secure=True, httponly=True, samesite="Lax", path="/",
                        max_age=int(LOGIN_TTL.total_seconds()))
    return response


async def handle_vk_teams_begin(request):
    settings = _guard(request, "begin")
    if isinstance(settings, web.Response):
        return settings
    async with get_session() as session:
        intent = await VkTeamsIdentityRepo(session, settings.bot_id).start_browser_login()
    response = _reply({"bot_url": browser_link(settings.bot_id, intent.intent_id)})
    response.set_cookie(BROWSER_COOKIE, intent.browser_secret, secure=True, httponly=True,
                        samesite="Lax", path="/", max_age=int(LOGIN_TTL.total_seconds()))
    return response


async def _exchange(request: web.Request, *, complete: bool):
    settings = _guard(request, "complete" if complete else "inspect")
    if isinstance(settings, web.Response):
        return settings
    proof = await _request_proof(request, complete=complete)
    if proof is None:
        return _reply(error="VK_LOGIN_INVALID", status=400)

    browser_actor = await _browser_actor(request)
    if browser_actor is not None and browser_actor.actor_role != "user":
        return _reply(error="VK_ROLE_UNAVAILABLE", status=403)
    login = browser_actor.actor_id if browser_actor else None
    browser_secret = request.cookies.get(BROWSER_COOKIE)
    async with get_session() as session:
        identities = VkTeamsIdentityRepo(session, settings.bot_id)
        accounts = VkTeamsAccounts(session, settings.bot_id)
        actor = await identities.check_proof(proof, browser_secret=browser_secret)
        if actor is None:
            return _reply(error="VK_LOGIN_EXPIRED", status=400)
        link = await accounts.active_link(actor)
        if login and link and normalize_user_login(link.user_login) != normalize_user_login(login):
            if complete:
                accounts.record("browser_login", "error", user_login=login, error_code="VK_ACCOUNT_MISMATCH")
            return _reply(error="VK_ACCOUNT_MISMATCH", status=409)
        if login and link and await accounts.resolve_actor(actor) is None:
            return _reply(error="VK_LINK_UNAVAILABLE", status=409)

        if not complete:
            return _reply({"mode": "confirm" if login or link else "existing_login_required",
                           "confirmation_id": proof.intent_id,
                           "vk_user_id": actor.vk_user_id,
                           "user_login": login or (link.user_login if link else None)})
        if link is None and login is None:
            return _reply(error="VK_EXISTING_LOGIN_REQUIRED", status=401)
        if await identities.consume_proof(proof, browser_secret=browser_secret) != actor:
            return _reply(error="VK_LOGIN_EXPIRED", status=400)

        session_token = None
        if login:
            if link is None:
                link = await accounts.link_account(actor, login)
                if link is None:
                    await session.rollback()
                    accounts.record("browser_login", "error", user_login=login, error_code="VK_LINK_UNAVAILABLE")
                    return _reply(error="VK_LINK_UNAVAILABLE", status=409)
        else:
            session_token = await accounts.issue_browser_session(link)
            if session_token is None:
                await session.rollback()
                accounts.record("browser_login", "error", error_code="VK_EXISTING_LOGIN_REQUIRED")
                return _reply(error="VK_EXISTING_LOGIN_REQUIRED", status=401)
        await queue_login_menu(session, settings.bot_id, actor, link.id)

    response = _reply({"connected": True, "signed_in": session_token is not None})
    for name in (BROWSER_COOKIE, HANDOFF_COOKIE):
        response.set_cookie(name, "", secure=True, httponly=True, path="/", max_age=0, samesite="Lax")
    if session_token is not None:
        response.set_cookie(WEB_SESSION_COOKIE_NAME, session_token, secure=True, httponly=True,
                            path="/", max_age=int(SESSION_TTL.total_seconds()), samesite="Lax")
    return response


async def handle_vk_teams_inspect(request):
    return await _exchange(request, complete=False)


async def handle_vk_teams_complete(request):
    return await _exchange(request, complete=True)


@require_auth("user")
async def handle_vk_teams_link(request):
    settings = request.app.get(SETTINGS_KEY)
    if settings is None:
        return _reply({"enabled": False, "connected": False})
    if request.method == "DELETE" and not _origin_allowed(request, settings):
        return _reply(error="CSRF_ORIGIN_MISMATCH", status=403)
    async with get_session() as session:
        accounts = VkTeamsAccounts(session, settings.bot_id)
        link = await accounts.active_login_link(request["auth_context"].actor_id)
        if request.method == "DELETE" and link is not None:
            await accounts.revoke(link.id)
            return _reply({"enabled": True, "connected": False})
        return _reply({"enabled": True, "connected": link is not None,
                       "linked_at": link.linked_at.isoformat() if link else None})


@require_auth("admin")
async def handle_vk_teams_dashboard(request):
    settings = request.app.get(SETTINGS_KEY)
    if settings is None:
        return _reply({"enabled": False, "accounts": [], "activity": []})
    try:
        account_page = _dashboard_page(request.query.get("accounts_page", "0"))
        activity_page = _dashboard_page(request.query.get("activity_page", "0"))
    except ValueError:
        return _reply(error="VALIDATION_ERROR", status=400)
    async with get_session() as session:
        state = await session.get(VkTeamsBotState, settings.bot_id)
        links = (await session.scalars(select(VkTeamsAccountLink).where(
            VkTeamsAccountLink.bot_id == settings.bot_id,
        ).order_by(VkTeamsAccountLink.linked_at.desc(), VkTeamsAccountLink.id)
            .offset(account_page * DASHBOARD_PAGE_SIZE).limit(DASHBOARD_PAGE_SIZE + 1))).all()
        events = (await session.scalars(select(VkTeamsActivity).where(
            VkTeamsActivity.bot_id == settings.bot_id,
        ).order_by(VkTeamsActivity.at.desc(), VkTeamsActivity.id.desc())
            .offset(activity_page * DASHBOARD_PAGE_SIZE).limit(DASHBOARD_PAGE_SIZE + 1))).all()
        return _reply({"enabled": True, "bot_id": settings.bot_id,
            "last_poll_at": state.last_poll_at.isoformat() if state and state.last_poll_at else None,
            "last_error_code": state.last_error_code if state else None,
            "more_accounts": len(links) > DASHBOARD_PAGE_SIZE,
            "more_activity": len(events) > DASHBOARD_PAGE_SIZE,
            "accounts": [{"id": row.id, "user_login": row.user_login, "linked_at": row.linked_at.isoformat(),
                          "last_login_at": row.last_login_at.isoformat() if row.last_login_at else None,
                          "revoked_at": row.revoked_at.isoformat() if row.revoked_at else None} for row in links[:DASHBOARD_PAGE_SIZE]],
            "activity": [{"id": row.id, "at": row.at.isoformat(), "action": row.action, "outcome": row.outcome,
                          "user_login": row.user_login, "error_code": row.error_code, "event_id": row.event_id}
                         for row in events[:DASHBOARD_PAGE_SIZE]]})


def _dashboard_page(value: str) -> int:
    if not value.isascii() or not value.isdecimal() or len(value) > 4:
        raise ValueError("invalid dashboard page")
    return int(value)
