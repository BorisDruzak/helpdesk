import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

import config
from app.db.models import HelpdeskService, HelpdeskServiceOffering, Ticket, TicketEvent, TicketQueue, UiUser
from tests.conftest import TEST_UI_ADMIN_TOKEN, TEST_UI_SUPPORT_TOKEN


pytestmark = pytest.mark.db_cleanup("full")
ADMIN_HEADERS = {"Authorization": f"Bearer {TEST_UI_ADMIN_TOKEN}"}
SUPPORT_HEADERS = {"Authorization": f"Bearer {TEST_UI_SUPPORT_TOKEN}"}


@pytest.fixture
def test_client(test_client_light):
    return test_client_light


def _ticket(title, custom_fields, **fields):
    return Ticket(
        ticket_id=str(uuid.uuid4()), title=title, description="Check mail intake",
        requester_id="email-requester", status="new", custom_fields=custom_fields, **fields,
    )


@pytest.mark.asyncio
async def test_mail_queue_filter_runs_before_limit_and_projects_detail(test_client, test_engine):
    now = datetime.now(timezone.utc)
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    async with sessions.begin() as session:
        pending = _ticket("Pending email", {"intake_source": "email", "requires_manual_triage": True},
                          updated_at=now - timedelta(hours=2))
        reviewed = _ticket("Reviewed email", {"intake_source": "email", "requires_manual_triage": False},
                           updated_at=now - timedelta(hours=1))
        legacy = _ticket("Legacy intake", {"request_template": {"service_catalog": {
            "service_title": "Printing", "offering_title": "Printer offline",
        }}}, updated_at=now)
        session.add_all([pending, reviewed, legacy])

    queue = await test_client.get("/api/web/support/queue?source=email&requires_triage=true&limit=1",
                                  headers=ADMIN_HEADERS)
    assert queue.status == 200, await queue.text()
    rows = (await queue.json())["data"]["tickets"]
    assert [(row["ticket_id"], row["source"], row["requires_triage"]) for row in rows] == [
        (pending.ticket_id, "email", True),
    ]

    mail_queue = await test_client.get("/api/web/support/queue?source=email", headers=ADMIN_HEADERS)
    assert mail_queue.status == 200, await mail_queue.text()
    rows = (await mail_queue.json())["data"]["tickets"]
    assert [(row["ticket_id"], row["requires_triage"]) for row in rows] == [
        (reviewed.ticket_id, False), (pending.ticket_id, True),
    ]

    for ticket_id, source, requires_triage in [(pending.ticket_id, "email", True), (legacy.ticket_id, None, False)]:
        detail = await test_client.get(f"/api/web/support/tickets/{ticket_id}", headers=ADMIN_HEADERS)
        assert detail.status == 200, await detail.text()
        ticket = (await detail.json())["data"]["ticket"]
        assert (ticket["source"], ticket["requires_triage"]) == (source, requires_triage)
        assert ticket.get("mail_classification") is None


@pytest.mark.asyncio
async def test_mail_classification_uses_published_catalog_and_preserves_ticket_clocks(test_client, test_engine):
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    started = datetime.now(timezone.utc) - timedelta(hours=1)
    responded = started + timedelta(minutes=5)
    deadline = started + timedelta(minutes=15)
    suffix = uuid.uuid4().hex[:8]
    active_service = HelpdeskService(service_id=str(uuid.uuid4()), code=f"print_{suffix}",
                                     name="Printing", public_title="Printing and scanning",
                                     lifecycle_status="published", visibility="internal")
    retired_service = HelpdeskService(service_id=str(uuid.uuid4()), code=f"legacy_{suffix}",
                                      name="Old printing", public_title="Old printing",
                                      lifecycle_status="retired", visibility="internal")

    def offering(service, code, lifecycle):
        return HelpdeskServiceOffering(
            offering_id=str(uuid.uuid4()), service_id=service.service_id, code=code,
            full_code=f"{service.code}.{code}", name="Troubleshooting", public_title="Printer offline",
            lifecycle_status=lifecycle, visibility="internal", ticket_type_code="incident",
            reporting_category="printing",
        )

    selected = offering(active_service, "offline", "published")
    draft = offering(active_service, "draft", "draft")
    inactive_parent = offering(retired_service, "offline", "published")
    pending = _ticket(
        "Mail to classify", {"intake_source": "email", "requires_manual_triage": True},
        created_at=started, first_response_at=responded, first_response_due_at=deadline, assignee_id="operator-a",
    )
    legacy = _ticket("Portal ticket", {})
    async with sessions.begin() as session:
        session.add_all([active_service, retired_service, pending, legacy])
        await session.flush()
        session.add_all([selected, draft, inactive_parent])

    path = f"/api/web/support/tickets/{pending.ticket_id}/mail-classification"
    response = await test_client.get(path, headers=ADMIN_HEADERS)
    assert response.status == 200, await response.text()
    options = await response.json()
    assert options["status"] == "ok"
    assert options["data"]["offering_id"] is None
    assert {"offering_id": selected.offering_id, "label": "Printer offline", "service_label": "Printing and scanning"} in options["data"]["offerings"]
    assert {draft.offering_id, inactive_parent.offering_id}.isdisjoint(
        entry["offering_id"] for entry in options["data"]["offerings"]
    )

    for unavailable in [draft, inactive_parent]:
        rejected = await test_client.put(path, headers=ADMIN_HEADERS, json={"offering_id": unavailable.offering_id})
        assert rejected.status == 400, await rejected.text()
    async with sessions() as session:
        ticket = await session.get(Ticket, pending.ticket_id)
        assert ticket.custom_fields["requires_manual_triage"] is True

    portal_path = f"/api/web/support/tickets/{legacy.ticket_id}/mail-classification"
    rejected = await test_client.put(portal_path, headers=ADMIN_HEADERS, json={"offering_id": selected.offering_id})
    assert rejected.status == 404, await rejected.text()

    response = await test_client.put(path, headers=ADMIN_HEADERS, json={"offering_id": selected.offering_id})
    assert response.status == 200, await response.text()
    assert (await response.json())["data"]["offering_id"] == selected.offering_id
    replay = await test_client.put(path, headers=ADMIN_HEADERS, json={"offering_id": selected.offering_id})
    assert replay.status == 200, await replay.text()
    detail = await test_client.get(f"/api/web/support/tickets/{pending.ticket_id}", headers=ADMIN_HEADERS)
    assert detail.status == 200, await detail.text()
    assert (await detail.json())["data"]["ticket"]["mail_classification"] == {
        "service_label": "Printing and scanning", "offering_label": "Printer offline",
    }

    async with sessions() as session:
        ticket = await session.get(Ticket, pending.ticket_id)
        assert ticket.custom_fields["requires_manual_triage"] is False
        assert ticket.custom_fields["request_template"]["service_catalog"]["offering_id"] == selected.offering_id
        assert ticket.catalog_service_id == active_service.service_id
        assert ticket.catalog_offering_id == selected.offering_id
        assert ticket.service_code == active_service.code
        assert ticket.offering_code == selected.full_code
        assert ticket.reporting_category == "printing"
        assert ticket.ticket_type == "incident"
        assert ticket.assignee_id == "operator-a"
        assert (ticket.created_at, ticket.first_response_at, ticket.first_response_due_at) == (started, responded, deadline)
        audit = (await session.scalars(select(TicketEvent).where(
            TicketEvent.ticket_id == pending.ticket_id, TicketEvent.event_type == "classification_changed",
        ))).all()
        assert [(entry.payload["actor_id"], entry.payload["offering_id"]) for entry in audit] == [
            ("admin-test", selected.offering_id),
        ]


@pytest.mark.asyncio
async def test_mail_classification_respects_ticket_scope_and_queue_mode(test_client, test_engine, monkeypatch):
    monkeypatch.setattr(config, "TICKET_QUEUE_MODE", "partitioned")
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    async with sessions.begin() as session:
        inbox = TicketQueue(code="mail-classify-inbox", name="Incoming mail", is_active=True)
        printing = TicketQueue(code="mail-classify-printing", name="Printing", is_active=True)
        session.add_all([inbox, printing, UiUser(
            user_login="support-test", password_hash="test", actor_role="support", is_active=True,
        )])
        await session.flush()
        service = HelpdeskService(
            service_id=str(uuid.uuid4()), code="mail-classify-route", name="Printing", public_title="Printing",
            lifecycle_status="published", visibility="internal", default_queue_id=printing.id,
        )
        session.add(service)
        await session.flush()
        offering = HelpdeskServiceOffering(
            offering_id=str(uuid.uuid4()), service_id=service.service_id, code="offline",
            full_code="mail-classify-route.offline", name="Printer offline", public_title="Printer offline",
            lifecycle_status="published", visibility="internal",
        )
        triage = {"intake_source": "email", "requires_manual_triage": True}
        partitioned = _ticket("Partitioned mail", triage, queue_id=inbox.id)
        unified = _ticket("Unified mail", triage, queue_id=inbox.id)
        locked = _ticket("Manually routed mail", {**triage, "routing_lock": True}, queue_id=inbox.id)
        session.add_all([offering, partitioned, unified, locked])

    def path(ticket):
        return f"/api/web/support/tickets/{ticket.ticket_id}/mail-classification"

    selection = {"offering_id": offering.offering_id}
    forbidden_read = await test_client.get(path(partitioned), headers=SUPPORT_HEADERS)
    forbidden_write = await test_client.put(path(partitioned), headers=SUPPORT_HEADERS, json=selection)
    assert (forbidden_read.status, forbidden_write.status) == (403, 403)

    for ticket in (partitioned, locked):
        response = await test_client.put(path(ticket), headers=ADMIN_HEADERS, json=selection)
        assert response.status == 200, await response.text()
    monkeypatch.setattr(config, "TICKET_QUEUE_MODE", "unified")
    response = await test_client.put(path(unified), headers=ADMIN_HEADERS, json=selection)
    assert response.status == 200, await response.text()

    async with sessions() as session:
        for ticket_id, queue_id in [(partitioned.ticket_id, printing.id), (unified.ticket_id, inbox.id), (locked.ticket_id, inbox.id)]:
            ticket = await session.get(Ticket, ticket_id)
            assert ticket.queue_id == queue_id
            assert ticket.assignee_id is None
            assert ticket.custom_fields["requires_manual_triage"] is False
        routed = await session.get(Ticket, partitioned.ticket_id)
        assert routed.custom_fields["routing_decision"]["to_queue_id"] == printing.id
