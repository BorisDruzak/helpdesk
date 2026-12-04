from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from auth.context import AuthContext, AuthType
from routes import setup_routes
from web_api.session_handlers import _build_session_payload


pytestmark = pytest.mark.no_db


@pytest.fixture
async def management_client():
    @web.middleware
    async def set_actor(request, handler):
        role = request.headers.get("X-Test-Role", "manager")
        request["auth_context"] = AuthContext("team-lead", role, AuthType.UI_TOKEN)
        return await handler(request)

    app = web.Application(middlewares=[set_actor])
    setup_routes(app)
    async with TestClient(TestServer(app)) as client:
        yield client


def test_manager_role_uses_support_workspace_without_technical_permissions():
    from app.repos.ui_users_repo import VALID_ROLES
    from web_api.dto.user_account import UserAccountUpdate

    assert "manager" in VALID_ROLES
    assert UserAccountUpdate(
        user_login="team-lead", actor_role="manager", is_active=True,
        queue_ids=[], group_ids=[], reason="lead role",
    ).actor_role == "manager"
    payload = _build_session_payload(user_login="team-lead", actor_role="manager", auth_type="ui_token")
    assert payload.default_workspace == "support"
    assert payload.available_workspaces == ["support"]
    assert {"service.catalog.author", "reports.view", "ticket.queue.view", "ticket.detail.view",
            "ticket.assign", "ticket.queue.change", "ticket.watch", "settings.manage_queues",
            "settings.manage_routing"} <= set(payload.permissions)
    assert {"workspace.admin.view", "workspace.management.view", "control.server.view", "control.server.action",
            "observer.trace.view", "admin.observer.view", "ticket.tool.run", "admin.access.view"}.isdisjoint(payload.permissions)


def test_group_permissions_cannot_grant_manager_technical_access():
    from access_control.service import resolve_effective_access

    manager = resolve_effective_access(
        actor_id="team-lead", actor_role="manager", group_permissions=["workspace.admin.view", "ticket.tool.run"],
    )
    assert manager.workspaces == ["support"]
    assert "ticket.tool.run" not in manager.permissions
    support = resolve_effective_access(
        actor_id="operator", actor_role="support", group_permissions=["workspace.management.view", "service.catalog.author"],
    )
    assert support.workspaces == ["support"]
    assert "service.catalog.author" not in support.permissions


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", "/api/web/support/tickets/T-000012/hide"),
        ("get", "/api/web/support/tickets/T-000012/endpoint-tools"),
        ("get", "/api/web/support/command-center"),
        ("get", "/api/tickets/T-000012/events"),
        ("get", "/api/tickets/T-000012/messages"),
        ("get", "/api/admin/tickets/queues"),
        ("put", "/api/web/settings/queues/1/members/operator"),
        ("delete", "/api/web/settings/queues/1/members/operator"),
        ("post", "/api/web/settings/sla_policies"),
        ("put", "/api/web/settings/workflow_profiles"),
        ("post", "/api/web/settings/calendars"),
        ("post", "/api/web/settings/resolution_codes"),
        ("get", "/api/web/admin/access/catalog"),
        ("get", "/api/web/admin/observer/traces"),
        ("get", "/api/tickets/metrics/top"),
    ],
)
async def test_manager_cannot_open_privileged_routes(management_client, method, path):
    response = await management_client.request(method, path)
    assert response.status == 403


async def test_manager_can_open_the_shared_support_bootstrap(management_client):
    response = await management_client.get("/api/web/support/bootstrap")
    assert response.status == 200
    payload = (await response.json())["data"]
    assert payload["workspace"] == "support"
    assert "observer_trace" not in payload["features"]
    assert "tool_actions" not in payload["features"]


async def test_manager_can_access_reports(management_client, monkeypatch):
    from web_api import reports_handlers

    # A store outage reaches the reports handler for an authorized manager.
    def offline():
        raise RuntimeError("test database unavailable")

    monkeypatch.setattr(reports_handlers, "get_session", offline)
    response = await management_client.get("/api/web/reports/summary")
    assert response.status == 503


async def test_manager_ticket_progress_uses_an_allowlisted_projection(management_client, monkeypatch):
    from web_api import management_handlers

    now = datetime.now(timezone.utc)
    ticket = SimpleNamespace(
        ticket_id="safe-id", ticket_code="T-000012", title="Example", status="in_progress",
        priority="P2", assignee_id="operator", created_at=now, updated_at=now,
        first_response_due_at=None, resolution_due_at=now, first_response_breached_at=None,
        resolution_breached_at=None, observer_root_trace_id="private-trace",
        custom_fields={"authorization": "sensitive"}, description="private-notes",
    )
    event = SimpleNamespace(
        id=1, event_type="status_changed", created_at=now,
        payload={"from_status": "new", "to_status": "in_progress", "observer_trace_id": "private-trace"},
    )
    monkeypatch.setattr(management_handlers, "_read_ticket_progress", AsyncMock(return_value=(ticket, "Service Desk", [event])))
    response = await management_client.get("/api/web/management/tickets/safe-id")
    assert response.status == 200
    payload = (await response.json())["data"]
    assert payload["ticket"]["status"] == "in_progress"
    assert payload["timeline"][0]["to_status"] == "in_progress"
    assert "private-trace" not in await response.text()
    assert "private-notes" not in await response.text()
    assert "sensitive" not in await response.text()


async def test_manager_create_service_rejects_graph_payload(management_client):
    response = await management_client.post("/api/web/management/services", json={
        "title": "New Service", "service_code": "general", "description": "Description",
        "request_id": "477863cd-7b35-4299-957c-1555f00a0764",
        "blocks": [{"kind": "diagnostic_block"}],
    })
    assert response.status == 400
    assert (await response.json())["error_code"] == "VALIDATION_ERROR"


async def test_support_cannot_use_management_services(management_client):
    response = await management_client.get("/api/web/management/services", headers={"X-Test-Role": "support"})
    assert response.status == 403
