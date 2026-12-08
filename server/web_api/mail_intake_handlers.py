"""Administrative and ticket-scoped access to inbound mail contacts."""

import json
import re
from asyncio import IncompleteReadError
from uuid import uuid4

from aiohttp import web
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from access_control.service import can, can_role
from app.db import get_session
from app.db.models import Ticket, UiUser
from app.repos.ticket_events_repo import TicketEventsRepo
from app.repos.ui_users_repo import MAX_USER_LOGIN_LENGTH, normalize_user_login
from auth.context import AuthContext, AuthType
from auth.middleware import require_auth
from domain_ports import ActorRef, DomainPortContainer, PersonRef, RegistryReadActor
from domain_ports.registry_contracts import DirectorySearchProjection, RegistryNotFound, RequesterProfileProjection
from mail_service.config import inbound_enabled
from mail_service.inbound_identity import lock_inbound_address
from mail_service.inbound_outbound import queue_mapped_contact_acknowledgment
from mail_service.inbound_transport import load_inbound_config
from mail_service.models import (
    MailInboundContact,
    MailInboundContactAudit,
    MailInboundContactMember,
    MailInboundMailbox,
    MailInboundTicket,
)
from mail_service.queue import utcnow
from tickets.handlers import _get_ticket_or_response, can_read_ui_ticket

_CONTACT_FIELDS = ("state", "target_kind", "display_name", "person_id", "organization", "department")
_TEXT_FIELDS = ("display_name", "organization", "department")
_CONTACT_ID = re.compile(r"[0-9a-f]{32}")
_INACTIVE_PERSON_STATES = {"archived", "disabled", "inactive", "merged"}
_MAX_JSON_BYTES = 48 * 1024
_MAX_MEMBERS = 100
_MAX_OPERATOR_CONTACT_TICKETS = 100


def _response(data: dict) -> web.Response:
    return web.json_response({"status": "ok", "data": data}, headers={"Cache-Control": "no-store"})


def _error(code: str, message: str, status: int = 400) -> web.Response:
    return web.json_response(
        {"status": "error", "error_code": code, "error": message},
        status=status,
        headers={"Cache-Control": "no-store"},
    )


def _invalid(message: str = "Некорректные данные почтового контакта.") -> web.Response:
    return _error("VALIDATION_ERROR", message)


def _not_found() -> web.Response:
    return _error("MAIL_CONTACT_NOT_FOUND", "Почтовый контакт не найден.", 404)


def _forbidden() -> web.Response:
    return _error("FORBIDDEN", "Нет доступа к почтовым контактам.", 403)


def _ui_login(request: web.Request) -> bool:
    actor = request["auth_context"]
    return actor.auth_type == AuthType.UI_TOKEN and not actor.ticket_scope


def _settings_access(request: web.Request) -> bool:
    return _ui_login(request) and can_role(request["auth_context"].actor_role, "settings.view")


def _timestamp(value) -> str | None:
    return value.isoformat() if value is not None else None


def _mapping_data(contact: MailInboundContact) -> dict:
    return {field: getattr(contact, field) for field in _CONTACT_FIELDS}


def _contact_data(contact: MailInboundContact) -> dict:
    return {
        "id": contact.id,
        "email": contact.email,
        **_mapping_data(contact),
        "updated_at": _timestamp(contact.updated_at),
        "updated_by": contact.updated_by,
    }


def _registry_actor(request: web.Request) -> RegistryReadActor:
    actor = request["auth_context"]
    return RegistryReadActor(actor=ActorRef(external_id=actor.actor_id), role=actor.actor_role)


async def _json_body(request: web.Request) -> dict | None:
    if request.content_type != "application/json":
        return None
    try:
        await request.content.readexactly(_MAX_JSON_BYTES + 1)
    except IncompleteReadError as exc:
        raw = exc.partial
    else:
        return None
    try:
        body = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    return body if isinstance(body, dict) else None


def _clean_text(value: str, maximum: int) -> bool:
    return len(value) <= maximum and (not value or value.isprintable())


async def _resolve_mapping(request: web.Request, session: AsyncSession) -> dict | web.Response:
    body = await _json_body(request)
    if body is None or body.keys() - set(_CONTACT_FIELDS):
        return _invalid()
    state = body.get("state")
    kind = body.get("target_kind")
    if state not in ("pending", "mapped", "blocked") or kind not in (None, "person", "external", "organization"):
        return _invalid()
    for field in _TEXT_FIELDS + ("person_id",):
        value = body.get(field)
        maximum = 36 if field == "person_id" else 200
        if value is not None and (not isinstance(value, str) or not _clean_text(value, maximum)):
            return _invalid()
    if state != "mapped":
        # Retain the prior identity while a contact is blocked or pending review.
        return {"state": state}
    if kind is None:
        return _invalid("Выберите тип почтового контакта.")

    mapping = {"state": state, "target_kind": kind}
    if kind != "person":
        if body.get("person_id"):
            return _invalid()
        mapping.update({field: (body.get(field) or "").strip() or None for field in _TEXT_FIELDS})
        mapping["person_id"] = None
        if kind == "organization" and mapping["organization"] is None:
            return _invalid("Укажите организацию.")
        return mapping

    person_id = body.get("person_id")
    if not person_id or person_id != person_id.strip():
        return _invalid("Выберите сотрудника из справочника.")
    registry = DomainPortContainer.from_config(registry_session=session).registry
    profile = await registry.requester_profile(PersonRef(external_id=person_id), actor=_registry_actor(request))
    if isinstance(profile, RegistryNotFound):
        return _invalid("Сотрудник недоступен в справочнике.")
    if not isinstance(profile, RequesterProfileProjection) or profile.requester.external_id != person_id:
        return _error("REGISTRY_UNAVAILABLE", "Не удалось получить данные справочника.", 503)
    if profile.status in _INACTIVE_PERSON_STATES:
        return _invalid("Сотрудник недоступен в справочнике.")
    return {
        **mapping,
        "person_id": profile.requester.external_id,
        "display_name": profile.display_name[:200],
        "department": profile.department_label[:200] if profile.department_label else None,
        "organization": None,
    }


async def _locked_contact(session: AsyncSession, contact_id: str) -> MailInboundContact | None:
    if not _CONTACT_ID.fullmatch(contact_id):
        return None
    email = await session.scalar(select(MailInboundContact.email).where(MailInboundContact.id == contact_id))
    if email is None:
        return None
    await lock_inbound_address(session, email)
    return await session.get(MailInboundContact, contact_id, with_for_update=True, populate_existing=True)


def _add_audit(session: AsyncSession, contact: MailInboundContact, actor_id: str, action: str, before, after):
    session.add(MailInboundContactAudit(
        id=uuid4().hex,
        contact_id=contact.id,
        actor_id=actor_id,
        action=action,
        before=before,
        after=after,
    ))


async def _apply_mapping(
    session: AsyncSession, contact: MailInboundContact, actor_id: str, mapping: dict,
) -> web.Response | None:
    before = _mapping_data(contact)
    if before == {**before, **mapping}:
        return None
    is_organization = contact.target_kind == "organization"
    will_be_organization = mapping.get("target_kind", contact.target_kind) == "organization"
    if contact.target_kind is not None and is_organization != will_be_organization:
        linked = await session.scalar(
            select(MailInboundTicket.ticket_id).where(MailInboundTicket.contact_id == contact.id).limit(1),
        )
        if linked is not None:
            return _error("MAIL_CONTACT_SCOPE_CONFLICT", "У контакта есть заявки с другой областью доступа.", 409)
    if is_organization and not will_be_organization:
        logins = await _member_logins(session, contact.id)
        if logins:
            await session.execute(delete(MailInboundContactMember).where(MailInboundContactMember.contact_id == contact.id))
            _add_audit(session, contact, actor_id, "members_changed", {"logins": logins}, {"logins": []})
    for field, value in mapping.items():
        setattr(contact, field, value)
    contact.updated_at = utcnow()
    contact.updated_by = actor_id
    _add_audit(session, contact, actor_id, "mapping_changed", before, _mapping_data(contact))
    return None


@require_auth("admin")
async def handle_admin_mail_intake_status(request: web.Request) -> web.Response:
    if not _settings_access(request):
        return _forbidden()
    enabled = inbound_enabled()
    try:
        config = load_inbound_config()
        last_error = None
    except ValueError:
        config = None
        last_error = "inbound_configuration_invalid"
    mailbox = None
    if config is not None:
        async with get_session() as session:
            mailbox = await session.get(MailInboundMailbox, config.address)
    if mailbox is not None and mailbox.last_error:
        last_error = (
            mailbox.last_error if mailbox.last_error in {"inbound_poll_failed", "inbox_message_failed"}
            else "inbound_poll_failed"
        )
    return _response({
        "enabled": enabled,
        "configured": config is not None,
        "inbox_address": config.address if config else None,
        "last_poll_at": _timestamp(mailbox.last_poll_at) if mailbox else None,
        "last_success_at": _timestamp(mailbox.last_success_at) if mailbox else None,
        "last_error": last_error,
    })


@require_auth("admin")
async def handle_admin_mail_intake_contacts(request: web.Request) -> web.Response:
    if not _settings_access(request):
        return _forbidden()
    query = request.query.get("q", "").strip()
    try:
        limit = int(request.query.get("limit", "25"))
        offset = int(request.query.get("offset", "0"))
    except ValueError:
        return _invalid("Некорректные параметры списка.")
    if not (1 <= limit <= 100 and 0 <= offset <= 2**31 - 1 and _clean_text(query, 254)):
        return _invalid("Некорректные параметры списка.")
    filters = ()
    if query:
        filters = (or_(*(
            column.icontains(query, autoescape=True) for column in (
                MailInboundContact.email, MailInboundContact.display_name,
                MailInboundContact.organization, MailInboundContact.department,
            )
        )),)
    async with get_session() as session:
        total = await session.scalar(select(func.count()).select_from(MailInboundContact).where(*filters))
        rows = (await session.scalars(
            select(MailInboundContact).where(*filters)
            .order_by(MailInboundContact.updated_at.desc(), MailInboundContact.id.desc()).offset(offset).limit(limit),
        )).all()
        return _response({"contacts": [_contact_data(row) for row in rows], "total": total})


@require_auth("admin")
async def handle_admin_mail_intake_contact_put(request: web.Request) -> web.Response:
    if not _settings_access(request):
        return _forbidden()
    async with get_session() as session:
        mapping = await _resolve_mapping(request, session)
        if isinstance(mapping, web.Response):
            return mapping
        contact = await _locked_contact(session, request.match_info["contact_id"])
        if contact is None:
            return _not_found()
        error = await _apply_mapping(session, contact, request["auth_context"].actor_id, mapping)
        return error if error is not None else _response({"contact": _contact_data(contact)})


async def _member_logins(session: AsyncSession, contact_id: str) -> list[str]:
    return sorted((await session.scalars(
        select(MailInboundContactMember.login).where(MailInboundContactMember.contact_id == contact_id),
    )).all())


async def _resolve_member_logins(request: web.Request, session: AsyncSession) -> list[str] | web.Response:
    body = await _json_body(request)
    if body is None or body.keys() != {"logins"}:
        return _invalid("Укажите список учётных записей.")
    values = body["logins"]
    if not isinstance(values, list) or len(values) > _MAX_MEMBERS:
        return _invalid("Укажите список учётных записей.")
    requested = set()
    for value in values:
        if not isinstance(value, str) or not value.strip() or not _clean_text(value, MAX_USER_LOGIN_LENGTH):
            return _invalid("Укажите корректные логины.")
        requested.add(normalize_user_login(value))
    if not requested:
        return []
    matches = (await session.scalars(
        select(UiUser.user_login).where(
            func.lower(func.trim(UiUser.user_login)).in_(requested), UiUser.is_active.is_(True),
            UiUser.actor_role == "user",
        ),
    )).all()
    if len(matches) != len(requested) or {normalize_user_login(login) for login in matches} != requested:
        return _invalid("Участниками могут быть только действующие учётные записи заявителей.")
    return sorted(matches)


@require_auth("admin")
async def handle_admin_mail_intake_contact_members(request: web.Request) -> web.Response:
    if not _settings_access(request):
        return _forbidden()
    contact_id = request.match_info["contact_id"]
    if not _CONTACT_ID.fullmatch(contact_id):
        return _not_found()
    writing = request.method == "PUT"
    async with get_session() as session:
        if writing:
            contact = await _locked_contact(session, contact_id)
        else:
            contact = await session.get(MailInboundContact, contact_id)
        if contact is None:
            return _not_found()
        if contact.target_kind != "organization":
            return _error("MAIL_CONTACT_NOT_ORGANIZATION", "Участники доступны для контакта организации.", 409)
        before = await _member_logins(session, contact_id)
        if not writing:
            return _response({"logins": before})
        after = await _resolve_member_logins(request, session)
        if isinstance(after, web.Response):
            return after
        if before != after:
            await session.execute(delete(MailInboundContactMember).where(MailInboundContactMember.contact_id == contact_id))
            session.add_all(MailInboundContactMember(contact_id=contact_id, login=login) for login in after)
            contact.updated_at = utcnow()
            contact.updated_by = request["auth_context"].actor_id
            _add_audit(session, contact, contact.updated_by, "members_changed", {"logins": before}, {"logins": after})
        return _response({"logins": after})


async def _can_first_map_contact(
    session: AsyncSession,
    repo: TicketEventsRepo,
    contact: MailInboundContact,
    actor: AuthContext,
    *,
    lock_tickets: bool = False,
) -> bool:
    # A prior staff decision is global, including block followed by return to review.
    if contact.state != "pending" or contact.target_kind is not None or contact.updated_by is not None:
        return False

    linked_tickets = (
        select(Ticket.ticket_id, Ticket.queue_id, Ticket.assignee_id)
        .join(MailInboundTicket, MailInboundTicket.ticket_id == Ticket.ticket_id)
        .where(MailInboundTicket.contact_id == contact.id)
        .order_by(Ticket.ticket_id)
        .limit(_MAX_OPERATOR_CONTACT_TICKETS + 1)
    )
    if lock_tickets:
        # The address is locked first, as in intake. Reassignments wait for this
        # transaction, and bulk ticket updates use the same ticket ID order.
        linked_tickets = linked_tickets.with_for_update(of=Ticket)
    rows = (await session.execute(linked_tickets)).all()
    if not rows or len(rows) > _MAX_OPERATOR_CONTACT_TICKETS:
        return False
    # Canonical operator visibility depends on the queue and exact assignment.
    scopes = {(row.queue_id, row.assignee_id == actor.actor_id): row for row in rows}
    for row in scopes.values():
        if not await can_read_ui_ticket(repo, row, actor):
            return False
    return True


@require_auth("admin", "support")
async def handle_support_ticket_mail_contact(request: web.Request) -> web.Response:
    if not _ui_login(request):
        return _forbidden()
    writing = request.method == "PUT"
    async with get_session() as session:
        if not await can(session, request["auth_context"], "ticket.detail.view"):
            return _forbidden()
        ticket, error, repo, actor = await _get_ticket_or_response(request, session, write=writing)
        if error is not None:
            return error
        link = await session.get(MailInboundTicket, ticket.ticket_id)
        if link is None:
            if writing:
                return _not_found()
            return _response({
                "contact": None, "requires_triage": False, "sender_authenticated": None,
                "can_edit_contact": False, "can_manage_contact_state": False,
            })

        admin = actor.actor_role == "admin"

        if writing:
            mapping = await _resolve_mapping(request, session)
            if isinstance(mapping, web.Response):
                return mapping
            contact = await _locked_contact(session, link.contact_id)
            if contact is None:
                return _not_found()
            if not admin and (
                mapping["state"] != "mapped"
                or not await _can_first_map_contact(session, repo, contact, actor, lock_tickets=True)
            ):
                return _forbidden()
            # Recheck scope after the contact lock; the queue may have changed.
            ticket, error, _, actor = await _get_ticket_or_response(request, session, write=True, for_update=True)
            if error is not None:
                return error
            error = await _apply_mapping(session, contact, actor.actor_id, mapping)
            if error is not None:
                return error
            if contact.state == "mapped":
                await queue_mapped_contact_acknowledgment(session, link, contact)
        else:
            contact = await session.get(MailInboundContact, link.contact_id)
        can_edit = contact is not None and (admin or await _can_first_map_contact(session, repo, contact, actor))
        custom_fields = ticket.custom_fields or {}
        return _response({
            "contact": _contact_data(contact) if contact is not None else None,
            "requires_triage": custom_fields.get("requires_manual_triage") is True,
            "sender_authenticated": link.authenticated,
            "can_edit_contact": can_edit,
            "can_manage_contact_state": admin and contact is not None,
        })


@require_auth("admin", "support")
async def handle_support_mail_contact_people(request: web.Request) -> web.Response:
    if not _ui_login(request):
        return _forbidden()
    query = request.query.get("q", "").strip()
    if not _clean_text(query, 120):
        return _invalid("Некорректный запрос к справочнику.")
    async with get_session() as session:
        if not await can(session, request["auth_context"], "ticket.detail.view"):
            return _forbidden()
        if len(query) < 2:
            return _response({"people": []})
        registry = DomainPortContainer.from_config(registry_session=session).registry
        result = await registry.search_people(query, actor=_registry_actor(request), limit=20)
        if not isinstance(result, DirectorySearchProjection):
            return _error("REGISTRY_UNAVAILABLE", "Не удалось получить данные справочника.", 503)
        return _response({"people": [
            {
                "person_id": person.requester.external_id,
                "display_name": person.display_name,
                "department": person.department_label,
                "organization": None,
            }
            for person in result.items if len(person.requester.external_id) <= 36 and person.status not in _INACTIVE_PERSON_STATES
        ]})
