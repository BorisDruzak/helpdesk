
import asyncio
from datetime import timedelta
import hmac
import re
import secrets
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from access_control.service import resolve_effective_access
from app.db.models import ConfirmedIdentityBinding, UiUser, UiUserAudit
from app.repos.access_control_repo import AccessControlRepo
from app.repos.auth_tokens_repo import AuthTokensRepo
from app.repos.ui_users_repo import normalize_user_login
from auth.password_service import hash_password, validate_password_policy, verify_password
from auth.service import AuthService
from mail_service.config import normalize_address
from mail_service.inbound_identity import claim_verified_mailbox, lock_inbound_address
from mail_service.models import MailAddress, MailLink
from mail_service.queue import digest, enqueue, utcnow


LINK_FORMAT = re.compile(r"([0-9a-f]{32})\.([A-Za-z0-9_-]{43})")
LINK_TTL = {"confirm": timedelta(hours=24), "reset": timedelta(minutes=30)}
MAX_LINK_ATTEMPTS = 5


async def eligible_account(session, login: str, *, lock: bool = False) -> UiUser | None:
    options = {"with_for_update": True, "populate_existing": True} if lock else {}
    user = await session.get(UiUser, login, **options)
    if user is None or not user.is_active or not user.password_login_enabled or user.actor_role != "user":
        return None
    if await AuthService._registry_person_block_for_ui_user(session, login):
        return None
    binding = await session.scalar(select(ConfirmedIdentityBinding.binding_id).where(
        ConfirmedIdentityBinding.user_login == login, ConfirmedIdentityBinding.revoked_at.is_(None),
    ))
    if binding is not None:
        return None
    permissions = await AccessControlRepo(session).get_actor_group_permissions(login)
    effective = resolve_effective_access(actor_id=login, actor_role="user", group_permissions=permissions)
    if {"support", "admin"}.intersection(effective.workspaces):
        return None
    return user


async def _issue_link(session, config, user: UiUser, address: MailAddress, kind: str) -> None:
    link_id = uuid4().hex
    token = f"{link_id}.{secrets.token_urlsafe(32)}"
    expires_at = utcnow() + LINK_TTL[kind]
    session.add(MailLink(
        id=link_id, login=user.user_login, version=address.version, kind=kind,
        digest=digest(token), password_version=digest(user.password_hash), expires_at=expires_at,
    ))
    await session.flush()
    await enqueue(
        session, kind, user.user_login, link_id, expires_at=expires_at,
        version=address.version, link_id=link_id, secret=config.cipher.encrypt(token.encode()),
    )


async def authorize_address_change(session, login: str, password: str) -> UiUser | None:
    if not password or len(password) > 1024:
        return None
    user = await eligible_account(session, login, lock=True)
    if user is None or not await asyncio.to_thread(verify_password, password, user.password_hash):
        return None
    return user


async def set_address(session, config, login: str, password: str, email: str) -> bool:
    email = normalize_address(email)
    if email is None:
        return False
    user = await authorize_address_change(session, login, password)
    if user is None:
        return False
    address = await session.get(MailAddress, login)
    if address and address.email == email and address.confirmed_at and not address.blocked:
        return True
    existing = await session.scalar(select(MailLink.id).where(
        MailLink.login == login, MailLink.kind == "confirm",
        MailLink.expires_at > utcnow() + LINK_TTL["confirm"] - timedelta(minutes=5),
    ).limit(1))
    if existing is not None:
        return True
    if address is None:
        address = MailAddress(login=login)
        session.add(address)
    address.email, address.version = email, uuid4().hex
    address.confirmed_at, address.blocked = None, False
    address.ticket_notifications = False
    await _issue_link(session, config, user, address, "confirm")
    return True


async def issue_recovery(session, config, normalized_login: str) -> None:
    matching = (await session.scalars(select(UiUser.user_login).where(
        func.lower(func.trim(UiUser.user_login)) == normalize_user_login(normalized_login),
    ).limit(2))).all()
    if len(matching) != 1:
        return
    user = await eligible_account(session, matching[0], lock=True)
    if user is None:
        return
    address = await session.get(MailAddress, user.user_login)
    if address is None or not address.confirmed_at or address.blocked:
        return
    existing = await session.scalar(select(MailLink.id).where(
        MailLink.login == user.user_login, MailLink.kind == "reset", MailLink.version == address.version,
        MailLink.password_version == digest(user.password_hash), MailLink.consumed_at.is_(None),
        MailLink.expires_at > utcnow(), MailLink.failed_attempts < MAX_LINK_ATTEMPTS,
    ).limit(1))
    if existing is None:
        await _issue_link(session, config, user, address, "reset")


async def use_link(session, kind: str, token: str, password: str | None = None) -> bool:
    match = LINK_FORMAT.fullmatch(token)
    if match is None:
        return False
    link_id = match.group(1)
    original = await session.get(MailLink, link_id)
    if original is None or original.kind != kind:
        return False
    user = await eligible_account(session, original.login, lock=True)
    if user is None:
        return False
    link = await session.get(MailLink, link_id, with_for_update=True, populate_existing=True)
    address = await session.get(MailAddress, user.user_login, populate_existing=True)
    now = utcnow()
    if (
        link is None or link.consumed_at or link.expires_at <= now or link.failed_attempts >= MAX_LINK_ATTEMPTS
        or address is None or address.version != link.version or address.blocked
        or link.password_version != digest(user.password_hash)
    ):
        return False
    if not hmac.compare_digest(link.digest, digest(token)):
        link.failed_attempts += 1
        return False
    if kind == "confirm":
        await lock_inbound_address(session, address.email)
        try:
            async with session.begin_nested():
                address.confirmed_at = now
                link.consumed_at = now
                await session.flush()
        except IntegrityError:
            # The address is already confirmed by another account. Keep the public error generic.
            return False
        await claim_verified_mailbox(session, address.email)
        return True
    if not address.confirmed_at or password is None or len(password) > 1024:
        return False
    validate_password_policy(password, login=user.user_login)
    user.password_hash = await asyncio.to_thread(hash_password, password)
    user.failed_attempts, user.locked_until = 0, None
    link.consumed_at = now
    await AuthTokensRepo(session).revoke_active_ui_tokens_for_user(user.user_login, commit=False)
    session.add(UiUserAudit(
        user_login=user.user_login, action="password_changed", actor_id=user.user_login,
        details_json={"source": "mail_recovery"},
    ))
    return True
