import re

from aiohttp import web
from loguru import logger
from pydantic import ValidationError

import config as config_module
from access_control.service import resolve_effective_access
from access_control.service import resolve_session_access
from app.db import get_session
from app.repos.access_control_repo import AccessControlRepo
from app.repos.ui_actor_memberships import ui_actor_membership_ids
from app.repos.ui_users_repo import VALID_ROLES, UiUsersRepo, normalize_user_login
from auth.middleware import WEB_SESSION_COOKIE_NAME, ensure_server_request_id, extract_auth_context, require_auth, extract_token_from_web_cookie, extract_token_from_header
from auth.password_service import PasswordPolicyError, hash_password, validate_password_policy
from auth.rate_limit import check_rate_limit, client_ip, rate_limited_response
from auth.service import AuthService
from config import WEB_SESSION_COOKIE_HTTPONLY, WEB_SESSION_COOKIE_SAMESITE, WEB_SESSION_COOKIE_SECURE
from observer.web_event_writer import write_web_cabinet_observer_event
from registry.inventory_directory import inventory_enabled, registration_search_enabled
from registry.password_reset_service import PasswordResetRequestService
from mail_service.accounts import eligible_account
from mail_service.config import normalize_address, ticket_email_login_consent_required
from mail_service.models import MailAddress
from mail_service.registration import InvalidRegistrationCode, check_code, confirm_registration_address
from vk_teams.config import SETTINGS_KEY as VK_TEAMS_SETTINGS_KEY
from web_api.mail_handlers import CONFIG_KEY as MAIL_CONFIG_KEY
from web_api.dto.common import SuccessResponse, json_model_response
from web_api.dto.session import (
    WebSessionCapabilities,
    WebSessionLoginRequest,
    WebSessionLogoutPayload,
    WebSessionPayload,
    WebSessionRegisterPayload,
    WebSessionRegisterRequest,
    WebRequesterRegisterRequest,
)


_LOGIN_RE = re.compile(r"^[A-Za-z0-9._@-]{3,100}$")


async def handle_web_session_capabilities(request):
    mail_config = request.app.get(MAIL_CONFIG_KEY)
    payload = SuccessResponse[WebSessionCapabilities](
        data=WebSessionCapabilities(
            self_registration_enabled=bool(getattr(config_module, "WEB_SELF_REGISTRATION_ENABLED", False)),
            sso_enabled=bool(getattr(config_module, "OIDC_ENABLED", False)),
            inventory_invitation_enabled=True if config_module.WEB_SELF_REGISTRATION_ENABLED and inventory_enabled() else None,
            vk_teams_enabled=True if request.app.get(VK_TEAMS_SETTINGS_KEY) is not None else None,
            mail_recovery_enabled=True if mail_config is not None else None,
            ticket_email_login_consent_required=True if ticket_email_login_consent_required(mail_config) else None,
        ),
    )
    response = web.json_response(payload.model_dump(mode="json", exclude_none=True))
    response.headers["Cache-Control"] = "no-store"
    return response


def _error(message: str, code: str, *, status: int) -> web.Response:
    return web.json_response({"status": "error", "error": message, "error_code": code}, status=status)


def _normalize_login(value: object) -> str:
    return normalize_user_login(value)


def _password_policy_message(exc: PasswordPolicyError) -> str:
    message = str(exc)
    if "at least" in message:
        return "Пароль должен быть не короче 12 символов."
    if "must not match login" in message:
        return "Пароль не должен совпадать с логином."
    if "too common" in message:
        return "Выберите более надежный пароль."
    if "empty" in message or "whitespace" in message:
        return "Введите пароль."
    return "Пароль не соответствует политике безопасности."


def _resolve_workspace_access(actor_role: str) -> tuple[str | None, list[str]]:
    default_workspace, available_workspaces, _permissions, _permissions_version = resolve_session_access(actor_role)
    return default_workspace, available_workspaces


def _worktime_portal_url() -> str | None:
    value = str(getattr(config_module, "WORKTIME_PORTAL_URL", "") or "").strip()
    origin = str(getattr(config_module, "SERVER_PUBLIC_BASE_URL", "") or "").strip()
    expected = {
        "https://helpdesk.sosnadmin.local": "https://endpoint.sosnadmin.local/employee",
        "https://helpdesk-staging.sosnadmin.local": "https://endpoint-staging.sosnadmin.local/employee",
    }.get(origin)
    return value if expected is not None and value == expected else None


def _build_session_payload(*, user_login: str, actor_role: str, auth_type: str, login_method: str = "password") -> WebSessionPayload:
    default_workspace, available_workspaces, permissions, permissions_version = resolve_session_access(actor_role)
    return WebSessionPayload(
        user_login=user_login,
        actor_role=actor_role,
        auth_type=auth_type,
        login_method=login_method if login_method in {"oidc", "vk_teams"} else "password",
        worktime_portal_url=_worktime_portal_url(),
        worktime_handoff_enabled=bool(getattr(config_module,"WORKTIME_HANDOFF_ENABLED",False) and _worktime_portal_url()),
        default_workspace=default_workspace,
        available_workspaces=available_workspaces,
        permissions=permissions,
        permissions_version=permissions_version,
    )


def _clean_header(value: object, *, max_length: int = 120) -> str | None:
    text = str(value or "").strip()
    return text[:max_length] if text else None


def _web_session_observer_actor_context(
    request: web.Request,
    *,
    actor_id: str | None,
    actor_role: str | None,
) -> dict[str, str | None]:
    return {
        "actor_id": actor_id,
        "actor_role": actor_role,
        "method": request.method,
        "server_request_id": ensure_server_request_id(request),
        "request_id": _clean_header(request.headers.get("X-Request-ID")),
        "correlation_id": (
            _clean_header(request.headers.get("X-Request-ID"))
            or _clean_header(request.headers.get("X-Correlation-ID"))
        ),
    }


async def _write_web_session_observer_event(
    request: web.Request,
    *,
    event_type: str,
    severity: str,
    result: str,
    actor_id: str | None = None,
    actor_role: str | None = None,
    error_code: str | None = None,
    payload: dict | None = None,
) -> None:
    try:
        async with get_session() as session:
            await write_web_cabinet_observer_event(
                session,
                source="web_session",
                event_type=event_type,
                severity=severity,
                route=request.path,
                actor_context=_web_session_observer_actor_context(
                    request,
                    actor_id=actor_id,
                    actor_role=actor_role,
                ),
                result=result,
                error_code=error_code,
                payload=payload,
            )
    except Exception as exc:
        logger.warning(f"[web_session_observer] failed to write {event_type}: {exc}")


async def _build_effective_session_payload(*, user_login: str, actor_role: str, auth_type: str, login_method: str = "password") -> WebSessionPayload:
    try:
        async with get_session() as session:
            repo = AccessControlRepo(session)
            group_permissions = await repo.get_actor_group_permissions(user_login)
            groups = await repo.get_actor_group_codes(user_login)
        effective = resolve_effective_access(
            actor_id=user_login,
            actor_role=actor_role,
            groups=groups,
            group_permissions=group_permissions,
        )
        return WebSessionPayload(
            user_login=user_login,
            actor_role=actor_role,
            auth_type=auth_type,
            login_method=login_method if login_method in {"oidc", "vk_teams"} else "password",
            worktime_portal_url=_worktime_portal_url(),
            worktime_handoff_enabled=bool(getattr(config_module,"WORKTIME_HANDOFF_ENABLED",False) and _worktime_portal_url()),
            default_workspace=effective.workspaces[0] if effective.workspaces else None,
            available_workspaces=effective.workspaces,
            permissions=effective.permissions,
            permissions_version=resolve_session_access(actor_role)[3],
        )
    except Exception:
        return _build_session_payload(user_login=user_login, actor_role=actor_role, auth_type=auth_type, login_method=login_method)


async def handle_web_session_login(request):
    try:
        payload = WebSessionLoginRequest.model_validate(await request.json())
    except (ValidationError, ValueError):
        return web.json_response(
            {
                "status": "error",
                "error": "Некорректные данные входа",
                "error_code": "VALIDATION_ERROR",
            },
            status=400,
        )

    login = _normalize_login(payload.login)
    auth_service = AuthService(request.app["state"])
    if not check_rate_limit("web_session_login", f"{client_ip(request)}:{login}", limit=10, window_seconds=60):
        return rate_limited_response()
    try:
        ok, actor_role = await auth_service.authenticate(login, payload.password)
    except Exception:
        return web.json_response(
            {
                "status": "error",
                "error": "Authentication backend unavailable",
                "error_code": "AUTH_BACKEND_UNAVAILABLE",
            },
            status=503,
        )
    if not ok:
        return web.json_response(
            {
                "status": "error",
                "error": "Неверный логин или пароль",
                "error_code": "INVALID_CREDENTIALS",
            },
            status=401,
        )
    if actor_role not in VALID_ROLES:
        return web.json_response(
            {"status": "error", "error": "Invalid account role", "error_code": "ROLE_INVALID"},
            status=403,
        )
    expected_role = str(payload.expected_role or "").strip().lower()
    if expected_role and expected_role in VALID_ROLES and actor_role != expected_role:
        await _write_web_session_observer_event(
            request,
            event_type="role_mismatch",
            severity="warning",
            result="failed",
            actor_id=login,
            actor_role=actor_role,
            error_code="ROLE_MISMATCH",
            payload={
                "expected_role": expected_role,
                "actual_role": actor_role,
            },
        )
        return web.json_response(
            {
                "status": "error",
                "error": f"Account role mismatch: expected {expected_role}, got {actor_role}",
                "error_code": "ROLE_MISMATCH",
                "actor_role": actor_role,
            },
            status=403,
        )

    try:
        mail_config = request.app.get(MAIL_CONFIG_KEY)
        if actor_role == "user" and ticket_email_login_consent_required(mail_config):
            async with get_session() as session:
                logins = await ui_actor_membership_ids(session, login)
                user = await eligible_account(session, logins[0], lock=True) if logins else None
                if user is not None:
                    if not payload.ticket_email_consent:
                        return _error(
                            "Отметьте получение служебных уведомлений по своим заявкам.",
                            "TICKET_EMAIL_CONSENT_REQUIRED",
                            status=400,
                        )
                    address = await session.get(MailAddress, user.user_login)
                    if address is not None and address.confirmed_at and not address.blocked:
                        address.ticket_notifications = True
        token = await auth_service.generate_ui_token(
            user_login=login,
            actor_role=actor_role,
            expires_hours=24,
        )
    except Exception:
        return web.json_response(
            {
                "status": "error",
                "error": "Authentication backend unavailable",
                "error_code": "AUTH_BACKEND_UNAVAILABLE",
            },
            status=503,
        )
    session_payload = await _build_effective_session_payload(
        user_login=login,
        actor_role=actor_role,
        auth_type="ui_token",
    )
    session_payload.vk_teams_enabled = actor_role == "user" and request.app.get(VK_TEAMS_SETTINGS_KEY) is not None
    await _write_web_session_observer_event(
        request,
        event_type="login_succeeded",
        severity="info",
        result="succeeded",
        actor_id=login,
        actor_role=actor_role,
        payload={
            "auth_type": "ui_token",
            "default_workspace": session_payload.default_workspace,
            "available_workspace_count": len(session_payload.available_workspaces),
        },
    )
    response = json_model_response(
        SuccessResponse[WebSessionPayload](
            data=session_payload
        )
    )
    response.set_cookie(
        WEB_SESSION_COOKIE_NAME,
        token,
        httponly=WEB_SESSION_COOKIE_HTTPONLY,
        max_age=24 * 60 * 60,
        path="/",
        samesite=WEB_SESSION_COOKIE_SAMESITE,
        secure=WEB_SESSION_COOKIE_SECURE,
    )
    return response


async def handle_web_session_password_reset_request(request):
    try:
        data = await request.json()
    except Exception:
        return _error("Некорректные данные заявки", "VALIDATION_ERROR", status=400)

    login = _normalize_login(data.get("login"))
    if not login:
        return _error("Введите логин для восстановления.", "VALIDATION_ERROR", status=400)
    if not check_rate_limit("web_session_password_reset", f"{client_ip(request)}:{login.lower()}", limit=5, window_seconds=60):
        return rate_limited_response()

    try:
        async with get_session() as session:
            await PasswordResetRequestService(session).create_request(
                login=login,
                client_ip=client_ip(request),
                user_agent=request.headers.get("User-Agent"),
            )
            commit = getattr(session, "commit", None)
            if commit:
                await commit()
    except Exception as exc:
        logger.warning(f"[web_session_password_reset] failed to create request: {exc}")
        return _error("Не удалось отправить заявку. Повторите попытку позже.", "PASSWORD_RESET_REQUEST_FAILED", status=503)

    return json_model_response(SuccessResponse[dict[str, bool]](data={"accepted": True}))


async def handle_web_session_register(request):
    if not getattr(config_module, "WEB_SELF_REGISTRATION_ENABLED", False):
        return _error(
            "Самостоятельная регистрация временно недоступна. Обратитесь к администратору.",
            "SELF_REGISTRATION_DISABLED",
            status=403,
        )

    try:
        payload = WebSessionRegisterRequest.model_validate(await request.json())
    except (ValidationError, ValueError):
        return _error("Некорректные данные регистрации", "VALIDATION_ERROR", status=400)

    login = _normalize_login(payload.login)
    if not _LOGIN_RE.match(login):
        return _error(
            "Логин должен содержать от 3 до 100 символов: латиницу, цифры, точку, дефис, подчеркивание или @.",
            "VALIDATION_ERROR",
            status=400,
        )
    if payload.password != payload.password_repeat:
        return _error("Пароли не совпадают.", "PASSWORD_REPEAT_MISMATCH", status=400)
    try:
        validate_password_policy(payload.password, login=login)
    except PasswordPolicyError as exc:
        return _error(_password_policy_message(exc), "PASSWORD_POLICY_ERROR", status=400)

    if not check_rate_limit("web_session_register", f"{client_ip(request)}:{login}", limit=5, window_seconds=60):
        return rate_limited_response()

    email = normalize_address(payload.email)
    if email is None:
        return _registration_email_required()
    if payload.request_id is None or payload.email_code is None:
        return _registration_code_invalid()
    from auth.requester_registration import RegistrationConflict
    try:
        async with get_session() as session:
            try:
                challenge = await check_code(session, str(payload.request_id), email, payload.email_code)
            except InvalidRegistrationCode:
                return _registration_code_invalid()
            user = await UiUsersRepo(session).create_user(
                login, hash_password(payload.password), actor_role="user", actor_id=login, commit=False,
            )
            if not await confirm_registration_address(session, challenge, login, False):
                raise RegistrationConflict("Не удалось подтвердить адрес для этого аккаунта. Укажите другой адрес.")
    except RegistrationConflict as exc:
        return _error(str(exc), "REGISTRATION_CONFLICT", status=409)
    except ValueError as exc:
        if "already exists" in str(exc).lower():
            return _error("Пользователь с таким логином уже существует.", "LOGIN_ALREADY_EXISTS", status=409)
        return _error("Не удалось создать аккаунт.", "VALIDATION_ERROR", status=400)

    await _write_web_session_observer_event(
        request,
        event_type="register_succeeded",
        severity="info",
        result="succeeded",
        actor_id=login,
        actor_role="user",
        payload={
            "next_path": "/app/login?registered=1",
        },
    )
    return json_model_response(
        SuccessResponse[WebSessionRegisterPayload](
            data=WebSessionRegisterPayload(
                user_login=user.user_login,
                actor_role="user",
                next_path="/app/login?registered=1",
            )
        ),
        status=201,
    )


def _registration_email_required():
    message = "Укажите корректный адрес почты."
    return web.json_response({"status": "error", "error": message, "error_code": "REGISTRATION_EMAIL_REQUIRED",
                              "details": {"email": message}}, status=400)


def _registration_code_invalid():
    message = "Проверьте код подтверждения или запросите новый."
    return web.json_response({"status": "error", "error": message, "error_code": "REGISTRATION_EMAIL_CODE_INVALID",
                              "details": {"email_code": message}}, status=400)


async def handle_web_registration_options(request):
    if not getattr(config_module, "WEB_SELF_REGISTRATION_ENABLED", False):
        return _error("Самостоятельная регистрация недоступна.", "SELF_REGISTRATION_DISABLED", status=403)
    from app.repos.registry_repo import RegistryRepo
    from registry.profile_schema_service import RequesterProfileSchemaService
    from registry.registration_form_service import build_department_options
    from requester.identity_service import RequesterIdentityResolver
    async with get_session() as session:
        departments = await build_department_options(RegistryRepo(session))
        schema = await RequesterProfileSchemaService(session).get_schema()
        public_schema = RequesterIdentityResolver(session).serialize_profile_schema_for_requester(schema)
        fields = [field for field in public_schema["fields"]
            if field.get("visible", True) and field.get("editable", True)
            and field["key"] not in {"location_id", "login_identity", "active_device_links"}]
        public_schema = {"schema_key": public_schema["schema_key"], "version": public_schema.get("version"),
            "fields": fields, "custom_fields": [field for field in fields if field.get("custom")],
            "required_fields": [{"key": field["key"], "label": field["label"]} for field in fields if field.get("required")]}
        data = {"departments": departments, "profile_schema": public_schema}
        if inventory_enabled():
            data["inventory_invitation_enabled"] = True
        if registration_search_enabled():
            data["inventory_search_enabled"] = True
        if mail_config := request.app.get(MAIL_CONFIG_KEY):
            data["registration_mail_enabled"] = True
            data["registration_ticket_mail_enabled"] = mail_config.ticket_mail
    response = web.json_response({"status": "success", "data": data})
    response.headers["Cache-Control"] = "no-store"
    return response


async def handle_web_requester_register(request):
    if not getattr(config_module, "WEB_SELF_REGISTRATION_ENABLED", False):
        return _error("Самостоятельная регистрация недоступна.", "SELF_REGISTRATION_DISABLED", status=403)
    from auth.middleware import _same_origin_error
    origin_error = _same_origin_error(request)
    if origin_error:
        return _error("Откройте регистрацию на странице Helpdesk и повторите попытку.", origin_error[0], status=403)
    if not check_rate_limit("requester_registration", client_ip(request), limit=5, window_seconds=60):
        return rate_limited_response()
    try:
        payload = WebRequesterRegisterRequest.model_validate(await request.json())
    except (ValidationError, ValueError):
        return _error("Проверьте поля регистрации.", "VALIDATION_ERROR", status=400)
    from auth.requester_registration import register_requester, RegistrationConflict, RegistrationEmailRequired
    from requester.identity_service import RequesterProfileValidationError
    try:
        async with get_session() as session:
            try:
                result = await register_requester(session, payload.model_dump(mode="json"))
            except InvalidRegistrationCode:
                # Commit the failed attempt without starting account creation.
                return _registration_code_invalid()
    except RegistrationEmailRequired:
        return _registration_email_required()
    except RegistrationConflict as exc:
        return _error(str(exc), "REGISTRATION_CONFLICT", status=409)
    except PasswordPolicyError as exc:
        return _error(_password_policy_message(exc), "PASSWORD_POLICY_ERROR", status=400)
    except RequesterProfileValidationError as exc:
        return web.json_response({"status": "error", "error": str(exc), "error_code": "PROFILE_VALIDATION_ERROR", "details": exc.details}, status=400)
    except ValueError as exc:
        return _error(str(exc), "VALIDATION_ERROR", status=400)
    except Exception:
        logger.warning("[web_requester_register] registration transaction unavailable")
        return _error("Ответ о регистрации не получен. Повторите завершение с теми же данными или используйте вход.", "REGISTRATION_UNAVAILABLE", status=503)
    if not result["replayed"]:
        await _write_web_session_observer_event(request, event_type="register_succeeded", severity="info",
            result="succeeded", actor_id=result["user_login"], actor_role="user", payload={"profile_complete": True})
    return web.json_response({"status": "success", "data": result}, status=200 if result["replayed"] else 201)


async def handle_web_session_logout(request):
    auth_context = request.get("auth_context")
    auth_service = AuthService(request.app["state"])
    token_revoked = False
    token = (auth_context.token if auth_context else None) or extract_token_from_web_cookie(request) or extract_token_from_header(request)
    # Logout has no upstream authentication requirement. Recover local attribution
    # only for its audit event; never attach this metadata as request authority.
    audit_actor = (auth_context.actor_id, auth_context.actor_role) if auth_context else None
    if token and audit_actor is None:
        try:
            async with get_session() as session:
                audit_actor = await auth_service.logout_audit_actor(session, token)
        except Exception:
            pass  # Audit enrichment cannot prevent local credential disposal.
    if token:
        token_revoked = await auth_service.revoke_ui_token(token)
    auth_type = getattr(auth_context.auth_type, "value", str(auth_context.auth_type)) if auth_context else ("ui_token" if audit_actor else "local_logout")
    await _write_web_session_observer_event(
        request,
        event_type="logout_succeeded",
        severity="info",
        result="succeeded",
        actor_id=audit_actor[0] if audit_actor else None,
        actor_role=audit_actor[1] if audit_actor else None,
        payload={
            "auth_type": auth_type,
            "credential_seen": bool(token),
            "revoked": bool(token_revoked),
        },
    )

    response = json_model_response(
        SuccessResponse[WebSessionLogoutPayload](data=WebSessionLogoutPayload(cleared=True))
    )
    response.del_cookie(WEB_SESSION_COOKIE_NAME, path="/")
    return response


async def handle_web_session_me(request):
    auth_context = request.get("auth_context") or await extract_auth_context(request)
    if not auth_context:
        return json_model_response(SuccessResponse[WebSessionPayload | None](data=None))

    payload = await _build_effective_session_payload(
        user_login=auth_context.actor_id,
        actor_role=auth_context.actor_role,
        auth_type=auth_context.auth_type.value,
        login_method=request.get("ui_login_method", "password"),
    )
    payload.vk_teams_enabled = (
        auth_context.actor_role == "user" and request.app.get(VK_TEAMS_SETTINGS_KEY) is not None
    )
    return json_model_response(SuccessResponse[WebSessionPayload](data=payload))
