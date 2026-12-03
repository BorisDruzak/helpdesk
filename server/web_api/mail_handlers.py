
import json
from uuid import UUID

from aiohttp import web
from loguru import logger

from app.db import get_session
from app.repos.ui_actor_memberships import ui_actor_membership_ids
from app.repos.ui_users_repo import normalize_user_login
import config as config_module
from auth.context import AuthType
from auth.middleware import _same_origin_error
from auth.password_service import PasswordPolicyError
from auth.rate_limit import check_rate_limit, client_ip
from mail_service import accounts
from mail_service.config import MailConfig, normalize_address
from mail_service.models import MailAddress
from mail_service.queue import queue_public_request
from mail_service.registration import issue_code


CONFIG_KEY = web.AppKey("koordinata_mail_config", MailConfig)


def _response(data: dict, status: int = 200) -> web.Response:
    return web.json_response(data, status=status, headers={
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
    })


async def _body(request) -> dict:
    try:
        if request.content_type == "application/json":
            size = request.content_length or 0
            if 0 < size <= 8192:
                parsed = json.loads(await request.content.readexactly(size))
                if isinstance(parsed, dict):
                    return parsed
    except (ValueError, EOFError):
        pass
    return {}


def _local_actor(request) -> str | None:
    actor = request.get("auth_context")
    if (
        actor is not None and actor.auth_type == AuthType.UI_TOKEN
        and actor.actor_role == "user" and not actor.ticket_scope
    ):
        return actor.actor_id
    return None


async def handle_mail_settings(request):
    config = request.app.get(CONFIG_KEY)
    login = _local_actor(request)
    if config is None or login is None:
        return _response({"enabled": False})
    async with get_session() as session:
        logins = await ui_actor_membership_ids(session, login)
        if not logins or await accounts.eligible_account(session, logins[0]) is None:
            return _response({"enabled": False})
        address = await session.get(MailAddress, logins[0])
        return _settings(config, address)


def _settings(config, address):
    return _response({
        "enabled": True,
        "ticket_mail_available": config.ticket_mail,
        "email": address.email if address else None,
        "confirmed": bool(address and address.confirmed_at),
        "blocked": bool(address and address.blocked),
        "ticket_notifications": bool(address and address.ticket_notifications),
    })


async def handle_update_mail_settings(request):
    config = request.app.get(CONFIG_KEY)
    login = _local_actor(request)
    if config is None or login is None:
        return _response({"error": "Почта недоступна."}, 403)
    if not check_rate_limit("mail_settings", login, limit=8, window_seconds=60):
        return _response({"error": "Слишком много попыток. Повторите позже."}, 429)
    body = await _body(request)
    action = body.get("action")
    password = body.get("password")
    password = password if isinstance(password, str) else ""
    async with get_session() as session:
        logins = await ui_actor_membership_ids(session, login)
        if not logins:
            return _response({"error": "Почта недоступна."}, 403)
        login = logins[0]
        if action == "set":
            email = normalize_address(body.get("email"))
            if email is None:
                return _response({"error": "Укажите корректный адрес почты."}, 400)
            if not await accounts.set_address(session, config, login, password, email):
                return _response({"error": "Не удалось подтвердить текущий пароль."}, 403)
        elif action == "revoke":
            if await accounts.authorize_address_change(session, login, password) is None:
                return _response({"error": "Не удалось подтвердить текущий пароль."}, 403)
            address = await session.get(MailAddress, login)
            if address is not None:
                await session.delete(address)
                await session.flush()
        elif action == "notifications" and isinstance(body.get("enabled"), bool):
            if await accounts.eligible_account(session, login, lock=True) is None:
                return _response({"error": "Почта недоступна."}, 403)
            address = await session.get(MailAddress, login)
            if address is None or not address.confirmed_at or address.blocked:
                return _response({"error": "Сначала подтвердите адрес почты."}, 400)
            address.ticket_notifications = body["enabled"]
        else:
            return _response({"error": "Некорректное действие."}, 400)
        return _settings(config, await session.get(MailAddress, login))


async def handle_mail_recovery_request(request):
    body = await _body(request)
    value = body.get("login")
    login = normalize_user_login(value) if isinstance(value, str) and len(value) <= 100 else ""
    config = request.app.get(CONFIG_KEY)
    if (
        login and config is not None
        and check_rate_limit("mail_recovery_ip", client_ip(request), limit=12, window_seconds=60)
        and check_rate_limit("mail_recovery_total", "all", limit=120, window_seconds=60)
    ):
        try:
            async with get_session() as session:
                await queue_public_request(session, config, login)
        except Exception:
            logger.warning("[mail] recovery request could not be queued")
    return _response({"accepted": True}, 202)


async def handle_registration_mail_code(request):
    config = request.app.get(CONFIG_KEY)
    if config is None or not config_module.WEB_SELF_REGISTRATION_ENABLED or _same_origin_error(request):
        return _response({"error": "Подтверждение почты недоступно."}, 403)
    body = await _body(request)
    email = normalize_address(body.get("email"))
    try:
        request_id = str(UUID(str(body.get("request_id"))))
    except ValueError:
        return _response({"error": "Обновите страницу регистрации."}, 400)
    if email is None or not config.allows_recipient(email):
        return _response({"error": "Укажите доступный адрес почты."}, 400)
    if (not check_rate_limit("signup_mail_ip", client_ip(request), limit=8, window_seconds=60)
            or not check_rate_limit("signup_mail_total", "all", limit=120, window_seconds=60)):
        return _response({"error": "Слишком много попыток. Повторите позже."}, 429)
    try:
        async with get_session() as session:
            await issue_code(session, config, request_id, email)
    except Exception:
        logger.warning("[mail] registration code could not be queued")
        return _response({"error": "Не удалось отправить код. Повторите позже."}, 503)
    return _response({"accepted": True}, 202)


async def _use_link(request, kind):
    if request.app.get(CONFIG_KEY) is None:
        return _response({"error": "Ссылка недействительна или устарела."}, 400)
    if (
        not check_rate_limit("mail_link_ip", client_ip(request), limit=15, window_seconds=60)
        or not check_rate_limit("mail_link_total", "all", limit=150, window_seconds=60)
    ):
        return _response({"error": "Слишком много попыток. Повторите позже."}, 429)
    data = await _body(request)
    token, password = data.get("token"), data.get("password")
    if isinstance(token, str) and len(token) == 76 and (kind == "confirm" or isinstance(password, str)):
        try:
            async with get_session() as session:
                if await accounts.use_link(session, kind, token, password):
                    return _response({"completed": True})
        except PasswordPolicyError:
            return _response({"error": "Новый пароль не соответствует требованиям безопасности."}, 400)
        except Exception:
            logger.warning("[mail] link could not be processed")
            return _response({"error": "Не удалось обработать ссылку. Повторите позже."}, 503)
    return _response({"error": "Ссылка недействительна или устарела."}, 400)


async def handle_mail_confirm(request):
    return await _use_link(request, "confirm")


async def handle_mail_reset(request):
    return await _use_link(request, "reset")
