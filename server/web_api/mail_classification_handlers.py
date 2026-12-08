"""Catalog classification of tickets received by email."""

from __future__ import annotations

from datetime import datetime, timezone

from aiohttp import web
from loguru import logger
from sqlalchemy import select

from app.db import get_session
from app.db.models import HelpdeskService, HelpdeskServiceOffering
from app.repos import DevicesRepo
from app.repos.service_catalog_repo import serialize_offering, serialize_service
from auth.middleware import require_auth
from tickets.form_catalog import attach_request_template_computed_snapshot
from tickets.handlers import _push_ticket_event
from tickets.helpdesk_policy_runtime import apply_effective_registry_policies
from tickets.ola_service import close_ola_processing, start_ola_for_ticket
from tickets.queue_mode import unified_queue_enabled
from tickets.routing_service import ROUTING_DECISION_KEY, TicketRoutingService, has_routing_lock
from tickets.service_catalog_runtime import (
    ServiceCatalogRuntimeResolver,
    ServiceCatalogSelection,
    build_catalog_snapshot,
)
from web_api.dto.common import SuccessResponse, json_model_response
from web_api.dto.support import SupportMailClassificationOffering, SupportMailClassificationPayload
from web_api.support_handlers import (
    _get_support_ticket_or_response,
    _read_support_json,
    _require_permission,
    _support_json_error,
    _ticket_custom_fields,
)


def _published_catalog_query():
    return (
        select(HelpdeskService, HelpdeskServiceOffering)
        .join(HelpdeskServiceOffering, HelpdeskServiceOffering.service_id == HelpdeskService.service_id)
        .where(
            HelpdeskService.lifecycle_status == "published",
            HelpdeskServiceOffering.lifecycle_status == "published",
        )
    )


async def _catalog_response(session, offering_id: str | None) -> web.Response:
    statement = _published_catalog_query().order_by(
        HelpdeskService.sort_order, HelpdeskService.code,
        HelpdeskServiceOffering.sort_order, HelpdeskServiceOffering.code,
    )
    rows = (await session.execute(statement)).all()
    payload = SupportMailClassificationPayload(
        offering_id=offering_id,
        offerings=[
            SupportMailClassificationOffering(
                offering_id=offering.offering_id,
                label=offering.public_title or offering.name,
                service_label=service.public_title or service.name,
            )
            for service, offering in rows
        ],
    )
    return json_model_response(SuccessResponse[SupportMailClassificationPayload](status="ok", data=payload))


async def _get_mail_ticket(request: web.Request, session, *, write: bool = False):
    ticket, error, repo, actor = await _get_support_ticket_or_response(request, session)
    if error is None:
        error = await _require_permission(session, actor, "ticket.detail.view")
    if error is None and write:
        error = await _require_permission(session, actor, "ticket.queue.change")
    if error is None and write:
        if await repo.get_ticket(ticket.ticket_id, for_update=True) is None:
            error = _support_json_error("Обращение не найдено", status=404)
        else:
            # Recheck queue scope after acquiring the ticket lock.
            ticket, error, _, actor = await _get_support_ticket_or_response(request, session)
    if error is None and _ticket_custom_fields(ticket).get("intake_source") != "email":
        error = _support_json_error("Почтовое обращение не найдено", status=404, error_code="MAIL_TICKET_NOT_FOUND")
    return ticket, error, repo, actor


async def _apply_classification(session, repo, ticket, actor, selection):
    resolver = ServiceCatalogRuntimeResolver(session)
    submission = await resolver.apply_to_validated_submission({
        "ticket_type": ticket.ticket_type,
        "template_context": {"category_id": ticket.category_id},
    }, selection)
    submission = await apply_effective_registry_policies(session, submission)
    template = submission["template_context"]
    template["service_catalog"] = build_catalog_snapshot(
        selection,
        request_template_key=template.get("key"),
        request_template_version=template.get("request_template_version"),
        effective_policy_refs=template.get("policy_refs"),
        effective_policy_sources=template.get("effective_policy_sources"),
    )
    fields = _ticket_custom_fields(ticket)
    first_classification = ticket.catalog_offering_id is None and fields.get("requires_manual_triage") is True
    previous_offering_id = ticket.catalog_offering_id
    previous_queue_id = ticket.queue_id
    fields["request_template"] = template
    fields["requires_manual_triage"] = False
    await repo.update_ticket(
        ticket.ticket_id, **submission["catalog_fields"], ticket_type=submission["ticket_type"],
        custom_fields=attach_request_template_computed_snapshot(fields),
    )

    events = []

    async def record(event_type, payload):
        payload = {**payload, "actor_id": actor.actor_id, "actor_role": actor.actor_role}
        event = await repo.add_event(
            ticket_id=ticket.ticket_id, device_id=ticket.device_id,
            agent_seq=None, event_type=event_type, payload=payload,
        )
        events.append((event_type, payload, event))

    if (
        first_classification
        and not unified_queue_enabled()
        and not ticket.assignee_id
        and ticket.status in {"new", "queued"}
        and ticket.archived_at is None
        and not has_routing_lock(fields)
    ):
        routing = TicketRoutingService(session, repo, DevicesRepo(session))
        decision = await routing.resolve_routing_decision(ticket)
        queue_id = decision.get("queue_id") if decision else None
        queue = await repo.get_queue(queue_id) if queue_id is not None and queue_id != previous_queue_id else None
        if queue is not None and queue.is_active:
            await close_ola_processing(session, ticket.ticket_id, trigger="queue_changed")
            fields = _ticket_custom_fields(ticket)
            previous_routing = fields.get(ROUTING_DECISION_KEY)
            reroute_count = previous_routing.get("auto_reroute_count", 0) if isinstance(previous_routing, dict) else 0
            fields[ROUTING_DECISION_KEY] = {
                "source": decision["source"],
                "matched_rule": decision.get("matched_rule"),
                "actions": {"queue_id": queue_id},
                "applied_at": datetime.now(timezone.utc).isoformat(),
                "from_queue_id": previous_queue_id,
                "to_queue_id": queue_id,
                "auto_reroute_count": reroute_count,
            }
            await repo.update_ticket(
                ticket.ticket_id, queue_id=queue_id, manual_rank=None, manual_rank_updated_at=None,
                manual_rank_updated_by=None, custom_fields=attach_request_template_computed_snapshot(fields, queue=queue),
            )
            await start_ola_for_ticket(session, ticket, trigger="queue_changed")
            await record("queue_changed", {
                "queue_id": queue_id,
                "previous_queue_id": previous_queue_id,
                "reason": "mail_classification",
                "routing_source": decision["source"],
            })

    await record("classification_changed", {
        "offering_id": ticket.catalog_offering_id,
        "previous_offering_id": previous_offering_id,
        "offering_code": ticket.offering_code,
        "service_code": ticket.service_code,
        "source": "email",
    })
    return events


@require_auth("admin", "support")
async def handle_web_support_mail_classification_get(request: web.Request) -> web.Response:
    try:
        async with get_session() as session:
            ticket, error, _, _ = await _get_mail_ticket(request, session)
            if error is not None:
                return error
            return await _catalog_response(session, ticket.catalog_offering_id)
    except Exception:
        logger.warning("[mail_classification] Catalog read failed for ticket {}", request.match_info.get("ticket_id"))
        return _support_json_error("Не удалось загрузить каталог услуг", status=503, error_code="DB_UNAVAILABLE")


@require_auth("admin", "support")
async def handle_web_support_mail_classification_put(request: web.Request) -> web.Response:
    data = await _read_support_json(request)
    if isinstance(data, web.Response):
        return data
    offering_id = data.get("offering_id")
    if not isinstance(offering_id, str) or not offering_id.strip() or len(offering_id.strip()) > 36:
        return _support_json_error("Укажите идентификатор позиции каталога", error_code="VALIDATION_ERROR")
    offering_id = offering_id.strip()
    try:
        async with get_session() as session:
            ticket, error, repo, actor = await _get_mail_ticket(request, session, write=True)
            if error is not None:
                return error
            selected = (
                await session.execute(_published_catalog_query().where(
                    HelpdeskServiceOffering.offering_id == offering_id,
                ).with_for_update(read=True))
            ).one_or_none()
            if selected is None:
                return _support_json_error("Услуга или позиция каталога недоступна", error_code="CATALOG_OFFERING_UNAVAILABLE")
            service, offering = selected
            events = []
            if ticket.catalog_offering_id != offering_id or _ticket_custom_fields(ticket).get("requires_manual_triage") is True:
                selection = ServiceCatalogSelection(
                    service=serialize_service(service), offering=serialize_offering(offering, service_code=service.code),
                    selected_by=actor.actor_role,
                )
                events = await _apply_classification(session, repo, ticket, actor, selection)
            response = await _catalog_response(session, offering_id)
            await session.commit()
            for event_type, payload, event in events:
                await _push_ticket_event(request, ticket.ticket_id, event, event_type, payload)
            return response
    except Exception as exc:
        logger.warning("[mail_classification] Save failed for ticket {} ({})", request.match_info.get("ticket_id"), type(exc).__name__)
        return _support_json_error("Не удалось сохранить классификацию", status=503, error_code="MAIL_CLASSIFICATION_FAILED")
