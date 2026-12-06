"""Operational summaries and service drafts for Helpdesk leadership."""

from hashlib import sha256
from typing import Annotated
from uuid import UUID

from aiohttp import web
from loguru import logger
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import or_, select

from app.db import get_session
from app.db.models import HelpdeskService, HelpdeskServiceOffering, Ticket, TicketEvent, TicketQueue
from app.repos.request_scenario_repo import RequestScenarioRepo, ScenarioAdminError
from auth.middleware import require_auth
from tickets.management_visibility import MANAGEMENT_VISIBLE_TICKET
from tickets.statuses import CANONICAL_STATUSES, status_label_ru
from web_api.dto.request_scenario import CatalogCode


_PROGRESS_EVENT_TYPES = ("status_changed", "assignee_changed", "queue_changed", "priority_changed")


class ServiceDraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    service_code: CatalogCode
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""


def _success(data):
    return web.json_response({"status": "success", "data": data}, headers={"Cache-Control": "no-store"})


def _error(code: str, message: str, *, status: int):
    return web.json_response(
        {"status": "error", "error_code": code, "error": message},
        status=status,
        headers={"Cache-Control": "no-store"},
    )


def _unavailable(exc: Exception):
    logger.warning("[management] data unavailable ({})", type(exc).__name__)
    return _error("MANAGEMENT_UNAVAILABLE", "Данные временно недоступны.", status=503)


def _ticket_summary(ticket: Ticket, queue_title: str | None) -> dict:
    resolution_due_at = ticket.resolution_due_at
    return {
        "id": ticket.ticket_id,
        "code": ticket.ticket_code,
        "title": ticket.title,
        "status": ticket.status,
        "status_label": status_label_ru(ticket.status),
        "priority": ticket.priority,
        "assignee": ticket.assignee_id,
        "queue": queue_title,
        "created_at": ticket.created_at.isoformat(),
        "updated_at": ticket.updated_at.isoformat(),
        "resolution_due_at": resolution_due_at.isoformat() if resolution_due_at else None,
        "sla_breached": ticket.first_response_breached_at is not None or ticket.resolution_breached_at is not None,
    }


@require_auth("admin", "manager")
async def handle_management_tickets(request: web.Request) -> web.Response:
    query = request.query.get("q", "").strip()
    status = request.query.get("status", "")
    if len(query) > 120 or (status and status not in CANONICAL_STATUSES):
        return _error("VALIDATION_ERROR", "Проверьте параметры поиска.", status=400)
    stmt = (
        select(Ticket, TicketQueue.name)
        .outerjoin(TicketQueue, Ticket.queue_id == TicketQueue.id)
        .where(MANAGEMENT_VISIBLE_TICKET)
        .order_by(Ticket.updated_at.desc(), Ticket.ticket_id.desc())
        .limit(100)
    )
    if query:
        stmt = stmt.where(or_(Ticket.ticket_code.icontains(query, autoescape=True), Ticket.title.icontains(query, autoescape=True)))
    if status:
        stmt = stmt.where(Ticket.status == status)
    try:
        async with get_session() as session:
            result = await session.execute(stmt)
            tickets = [_ticket_summary(ticket, queue_title) for ticket, queue_title in result.all()]
    except Exception as exc:
        return _unavailable(exc)
    return _success({
        "tickets": tickets,
        "statuses": [{"value": value, "label": status_label_ru(value)} for value in CANONICAL_STATUSES],
    })


async def _read_ticket_progress(identifier: str):
    async with get_session() as session:
        row = (await session.execute(
            select(Ticket, TicketQueue.name)
            .outerjoin(TicketQueue, Ticket.queue_id == TicketQueue.id)
            .where(Ticket.ticket_id == identifier, MANAGEMENT_VISIBLE_TICKET)
        )).one_or_none()
        if row is None:
            return None
        ticket, queue_title = row
        events = (await session.scalars(
            select(TicketEvent)
            .where(TicketEvent.ticket_id == ticket.ticket_id, TicketEvent.event_type.in_(_PROGRESS_EVENT_TYPES))
            .order_by(TicketEvent.created_at.desc(), TicketEvent.id.desc())
            .limit(50)
        )).all()
        return ticket, queue_title, events


def _progress_event(event: TicketEvent) -> dict:
    payload = event.payload if isinstance(event.payload, dict) else {}
    from_status, to_status = payload.get("from_status"), payload.get("to_status")
    from_status = from_status if isinstance(from_status, str) and from_status in CANONICAL_STATUSES else None
    to_status = to_status if isinstance(to_status, str) and to_status in CANONICAL_STATUSES else None
    return {
        "id": event.id,
        "type": event.event_type,
        "at": event.created_at.isoformat(),
        "from_status": from_status,
        "to_status": to_status,
        "from_status_label": status_label_ru(from_status) if from_status else None,
        "to_status_label": status_label_ru(to_status) if to_status else None,
    }


@require_auth("admin", "manager")
async def handle_management_ticket(request: web.Request) -> web.Response:
    try:
        progress = await _read_ticket_progress(request.match_info["ticket_id"])
    except Exception as exc:
        return _unavailable(exc)
    if progress is None:
        return _error("NOT_FOUND", "Заявка недоступна.", status=404)
    ticket, queue_title, events = progress
    return _success({"ticket": _ticket_summary(ticket, queue_title), "timeline": [_progress_event(event) for event in events]})


@require_auth("admin", "manager")
async def handle_management_services(request: web.Request) -> web.Response:
    actor = request["auth_context"]
    try:
        async with get_session() as session:
            sections = (await session.execute(
                select(HelpdeskService.code, HelpdeskService.public_title)
                .where(HelpdeskService.lifecycle_status == "published", HelpdeskService.visibility == "public")
                .order_by(HelpdeskService.sort_order, HelpdeskService.code)
            )).all()
            offerings = (await session.execute(
                select(HelpdeskServiceOffering.full_code, HelpdeskServiceOffering.public_title,
                       HelpdeskServiceOffering.lifecycle_status, HelpdeskService.public_title.label("section"))
                .join(HelpdeskService, HelpdeskServiceOffering.service_id == HelpdeskService.service_id)
                .where(
                    HelpdeskServiceOffering.visibility == "public",
                    HelpdeskService.lifecycle_status == "published",
                    HelpdeskService.visibility == "public",
                    or_(
                        HelpdeskServiceOffering.lifecycle_status == "published",
                        (HelpdeskServiceOffering.lifecycle_status == "draft")
                        & (HelpdeskServiceOffering.created_by == actor.actor_id),
                    ),
                )
                .order_by(HelpdeskServiceOffering.updated_at.desc(), HelpdeskServiceOffering.full_code)
                .limit(100)
            )).all()
    except Exception as exc:
        return _unavailable(exc)
    return _success({
        "sections": [{"code": code, "title": title} for code, title in sections],
        "services": [
            {"code": code, "title": title, "status": status, "section": section}
            for code, title, status, section in offerings
        ],
    })


@require_auth("admin", "manager")
async def handle_management_service_create(request: web.Request) -> web.Response:
    try:
        payload = ServiceDraftRequest.model_validate(await request.json())
    except (ValueError, TypeError):
        return _error("VALIDATION_ERROR", "Проверьте название, раздел и описание услуги.", status=400)

    actor = request["auth_context"]
    # Stable per actor/request, so resubmitting after an interrupted response cannot duplicate the draft.
    draft_key = sha256(f"{actor.actor_id}:{payload.request_id}".encode()).hexdigest()
    definition = {
        "schema_version": 4,
        "scenario_key": f"management_{draft_key}",
        "service_code": payload.service_code,
        "title": payload.title,
        "description": payload.description,
        "process_binding": {},
        "processing": {"defaults": {"route": "", "sla_profile": ""}},
    }
    try:
        async with get_session() as session:
            result = await RequestScenarioRepo(session, actor).create_service(definition, require_public_section=True)
    except ScenarioAdminError as exc:
        messages = {
            "SERVICE_PROCESSING_DEFAULT_REQUIRED": "В этом разделе требуется настроить шаблон обработки. Выберите другой раздел или обратитесь к администратору.",
            "COMMON_QUEUE_UNAVAILABLE": "Общая очередь поддержки недоступна. Повторите попытку позже.",
            "REVISION_CONFLICT": "Запрос конфликтует с существующим черновиком. Обновите каталог.",
        }
        return _error(exc.code, messages.get(exc.code, "Раздел недоступен для создания черновика."), status=exc.status)
    except Exception as exc:
        return _unavailable(exc)
    scenario = result["scenario"]
    return _success({"code": scenario["offering_full_code"], "title": scenario["title"], "status": "draft"})
