from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import Artifact, HelpdeskServiceOffering, Ticket, TicketEvent, TicketQueue, TicketQueueMember, UiUser
from app.services.artifact_service import ArtifactService
from auth.context import AuthContext, AuthType
from auth.middleware import WEB_SESSION_COOKIE_NAME, auth_middleware
from auth.password_service import hash_password
from routes import setup_routes
from tests.test_management_workspace import management_client
from tests.test_request_scenario_submit_api import setup


pytestmark = pytest.mark.db_cleanup("full")


async def test_manager_creates_one_canonical_draft_and_can_see_it(management_client, test_engine):
    source = await setup(test_engine)
    payload = {
        "request_id": str(uuid4()), "service_code": source["service_code"],
        "title": "Восстановить разрешение", "description": "Укажите нужный доступ.",
    }

    created = await management_client.post("/api/web/management/services", json=payload)
    assert created.status == 200, await created.text()
    draft = (await created.json())["data"]
    repeated = await management_client.post("/api/web/management/services", json=payload)
    assert repeated.status == 200, await repeated.text()
    assert (await repeated.json())["data"] == draft

    catalog = await management_client.get("/api/web/management/services")
    assert catalog.status == 200, await catalog.text()
    listed = (await catalog.json())["data"]["services"]
    assert [row["status"] for row in listed if row["code"] == draft["code"]] == ["draft"]

    async with async_sessionmaker(test_engine)() as session:
        stored = (await session.scalars(
            select(HelpdeskServiceOffering).where(HelpdeskServiceOffering.full_code == draft["code"])
        )).one()
        assert stored.lifecycle_status == "draft"
        assert stored.created_by == "team-lead"


async def test_manager_role_persists_and_operational_queue_hides_test_noise(management_client, test_engine):
    visible_id, hidden_id = str(uuid4()), str(uuid4())
    async with async_sessionmaker(test_engine)() as session:
        session.add(UiUser(user_login="team-lead", actor_role="manager", password_hash="test", is_active=True))
        for ticket_id, title, custom_fields in [
            (visible_id, "Контроль SLA 100%", {}),
            (hidden_id, "Контроль SLA 100%", {"support_workspace_visibility": {"hidden": True}}),
        ]:
            session.add(Ticket(ticket_id=ticket_id, title=title, description="", requester_id="employee",
                               status="new", custom_fields=custom_fields))
        await session.commit()

    queue = await management_client.get("/api/web/management/tickets", params={"q": "100%"})
    assert queue.status == 200, await queue.text()
    tickets = (await queue.json())["data"]["tickets"]
    assert [ticket["id"] for ticket in tickets] == [visible_id]
    assert (await management_client.get(f"/api/web/management/tickets/{visible_id}")).status == 200
    assert (await management_client.get(f"/api/web/management/tickets/{hidden_id}")).status == 404


async def test_manager_password_sign_in_opens_only_management_workspace(test_engine):
    async with async_sessionmaker(test_engine)() as session:
        session.add(UiUser(
            user_login="test-lead", actor_role="manager", password_hash=hash_password("Example-Test-Phrase-231!"),
            is_active=True,
        ))
        await session.commit()

    app = web.Application(middlewares=[auth_middleware])
    app["state"] = SimpleNamespace(users={})
    setup_routes(app)
    async with TestClient(TestServer(app)) as client:
        response = await client.post("/api/web/session/login", json={
            "login": "test-lead", "password": "Example-Test-Phrase-231!",
        })
        assert response.status == 200, await response.text()
        session = (await response.json())["data"]
        assert session["actor_role"] == "manager"
        assert session["default_workspace"] == "support"
        assert session["available_workspaces"] == ["support"]
        cookies = {WEB_SESSION_COOKIE_NAME: response.cookies[WEB_SESSION_COOKIE_NAME].value}
        assert (await client.get("/api/web/support/queue", cookies=cookies)).status == 200
        assert (await client.get("/api/web/admin/access/catalog", cookies=cookies)).status == 403


async def test_manager_uses_support_ticket_settings_and_assignment_routes(management_client, test_engine, monkeypatch):
    from tickets import admin_config_handlers

    monkeypatch.setattr(admin_config_handlers, "TICKET_ADMIN_CONFIG_WRITE_ENABLED", True)
    ticket_id, hidden_id = str(uuid4()), str(uuid4())
    async with async_sessionmaker(test_engine)() as session:
        queue = TicketQueue(code="manager-operations", name="Контроль назначения", is_active=True)
        session.add_all([queue, UiUser(user_login="operator-target", actor_role="support", password_hash="test", is_active=True)])
        await session.flush()
        queue_id = queue.id
        session.add(TicketQueueMember(queue_id=queue_id, actor_id="operator-target"))
        session.add_all([
            Ticket(ticket_id=ticket_id, title="Проверка прав", description="Описание заявки",
                   requester_id="employee", status="in_progress", queue_id=queue_id, device_id="private-device",
                   evidence_ref="private-evidence", custom_fields={"ticket_context": {"target": "private-target"}}),
            Ticket(ticket_id=hidden_id, title="Скрытая заявка", description="", requester_id="employee",
                   status="in_progress", queue_id=queue_id, custom_fields={"support_workspace_visibility": {"hidden": True}}),
        ])
        await session.flush()
        session.add(TicketEvent(ticket_id=ticket_id, event_type="device_changed", payload={"new_value": "private-device"}))
        await session.commit()

    queue_response = await management_client.get("/api/web/support/queue?include_hidden=1&include_archived=1")
    assert queue_response.status == 200, await queue_response.text()
    tickets = (await queue_response.json())["data"]["tickets"]
    assert ticket_id in {item["ticket_id"] for item in tickets}
    assert hidden_id not in {item["ticket_id"] for item in tickets}
    assert "private-device" not in await queue_response.text()
    detail_url = f"/api/web/support/tickets/{ticket_id}"
    detail = await management_client.get(detail_url + "/workspace")
    assert detail.status == 200, await detail.text()
    assert (await detail.json())["data"]["detail"]["ticket"]["description"] == "Описание заявки"
    assert "private-device" not in await detail.text()
    assert "private-evidence" not in await detail.text()
    assert "private-target" not in await detail.text()
    assert (await management_client.get(f"/api/web/support/tickets/{hidden_id}/workspace")).status == 404

    assigned = await management_client.post(detail_url + "/assign", json={"assignee_id": "operator-target"})
    assert assigned.status == 200, await assigned.text()
    blocked = await management_client.post(f"/api/web/support/tickets/{hidden_id}/assign", json={"assignee_id": "operator-target"})
    assert blocked.status == 404
    setting = await management_client.patch(f"/api/web/settings/queues/{queue_id}", json={"name": "Управление очередью"})
    assert setting.status == 200, await setting.text()
    assert (await setting.json())["queue"]["name"] == "Управление очередью"

    watch_path = f"/api/tickets/{ticket_id}/watchers"
    assert (await management_client.post(watch_path, json={"actor_id": "operator-target"})).status == 403
    assert (await management_client.post(watch_path, json={"actor_id": "team-lead"})).status == 200
    watching = await management_client.get(watch_path)
    assert [item["actor_id"] for item in (await watching.json())["watchers"]] == ["team-lead"]
    assert (await management_client.delete(watch_path + "/team-lead")).status == 200


async def test_manager_downloads_only_chat_attachments_for_visible_tickets(test_engine):
    ticket_id, attached_id, unlinked_id, diagnostic_id = (str(uuid4()) for _ in range(4))
    async with async_sessionmaker(test_engine)() as session:
        ticket = Ticket(ticket_id=ticket_id, title="Проверка вложений", description="", requester_id="employee", status="new")
        session.add(ticket)
        for artifact_id in (attached_id, unlinked_id, diagnostic_id):
            session.add(Artifact(
                artifact_id=artifact_id, ticket_id=ticket_id, original_name="document.txt",
                storage_path="fixture/document.txt", mime_type="text/plain", size_bytes=1, sha256="0" * 64,
                operation_id=str(uuid4()) if artifact_id == diagnostic_id else None,
            ))
        session.add(TicketEvent(ticket_id=ticket_id, event_type="chat_message", payload={"attachment_refs": [attached_id, diagnostic_id]}))
        await session.commit()

    async with async_sessionmaker(test_engine)() as session:
        actor = AuthContext("team-lead", "manager", AuthType.UI_TOKEN)
        service = ArtifactService(session)
        assert (await service.get_artifact_for_download(attached_id, actor))[1] is None
        assert (await service.get_artifact_for_download(attached_id, actor, ticket_id, require_exact_ticket=True))[1] is None
        assert (await service.get_artifact_for_download(unlinked_id, actor))[1] == "forbidden"
        assert (await service.get_artifact_for_download(diagnostic_id, actor))[1] == "forbidden"
        ticket = await session.get(Ticket, ticket_id)
        ticket.custom_fields = {"support_workspace_visibility": {"hidden": True}}
        await session.commit()
        assert (await service.get_artifact_for_download(attached_id, actor))[1] == "forbidden"


async def test_management_reports_match_visible_tickets_and_omit_requester_logins(management_client, test_engine):
    now = datetime.now(timezone.utc)
    async with async_sessionmaker(test_engine)() as session:
        queue = TicketQueue(code="management-report", name="Контроль отчётов", is_active=True)
        session.add(queue)
        await session.flush()
        queue_id = queue.id
        for title, status, hidden, archived in [
            ("Видимая заявка", "new", False, False),
            ("Закрытая скрытая заявка", "closed", True, False),
            ("Открытая скрытая заявка", "new", True, False),
            ("Архивная закрытая заявка", "closed", False, True),
        ]:
            session.add(Ticket(
                ticket_id=str(uuid4()), title=title, description="", requester_id="private-login",
                status=status, queue_id=queue_id, created_at=now - timedelta(hours=1),
                closed_at=now - timedelta(minutes=45) if status == "closed" else None,
                first_response_due_at=now, first_response_breached_at=now if hidden else None,
                archived_at=now if archived else None,
                custom_fields={"support_workspace_visibility": {"hidden": hidden}},
            ))
        await session.commit()

    url = f"/api/web/reports/summary?queue_id={queue_id}"
    report = await management_client.get(url)
    assert report.status == 200, await report.text()
    data = (await report.json())["data"]
    assert data["summary"]["open_backlog_count"] == 1
    assert data["summary"]["closed_in_period_count"] == 0
    assert data["summary"]["first_response_compliance_percent"] == 100
    assert data["summary"]["avg_resolution_minutes"] is None
    assert sum(row["created_count"] for row in data["daily_trend"]) == 1
    assert sum(row["closed_count"] for row in data["daily_trend"]) == 0
    assert sum(row["count"] for row in data["request_kinds"]) == 1
    assert sum(row["count"] for row in data["tickets_by_service"]) == 1
    assert sum(row["count"] for row in data["tickets_by_offering"]) == 1
    assert sum(row["count"] for row in data["aging_buckets"]) == 1
    assert sum(row["count"] for row in data["status_age"]) == 1
    assert [row["title"] for row in data["recent_tickets"]] == ["Видимая заявка"]
    assert data["recent_tickets"][0]["requester_id"] is None
    assert data["top_requesters"] == []

    support_report = await management_client.get(url, headers={"X-Test-Role": "support"})
    assert support_report.status == 200, await support_report.text()
    support_data = (await support_report.json())["data"]
    assert support_data["summary"]["open_backlog_count"] == 2
    assert support_data["summary"]["closed_in_period_count"] == 2
    assert support_data["top_requesters"] == [{"requester_id": "private-login", "count": 4}]
