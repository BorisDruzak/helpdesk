from copy import deepcopy
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock
from datetime import datetime, timezone

import pytest

from diagnostics.providers.endpoint_platform import list_endpoint_platform_capabilities
from diagnostics.readiness import CapabilityReadinessService, ReadinessContext
from domain_ports.endpoint import EndpointAvailability, EndpointDevicePresenceProjection, EndpointDeviceRef
from playbooks import form_triggers
from tickets.diagnostic_policy import collect_diagnostic_policy_auto_run_triggers


pytestmark = pytest.mark.no_db
OFFERING = "network.map_ffd1970874d5741c19061d2dea08c023"
PLAYBOOK = "vpn_route_diagnostic"


def vpn_ticket(*, entrance="vpn", offering=OFFERING, agent="offline"):
    fields = {
        "request_scenario": {
            "session_id": "pinned-session",
            "version_id": "pinned-version",
            "reported_context": {"key": entrance},
        },
        "request_template": {
            "diagnostic_policy": {
                "id": PLAYBOOK,
                "version": "1.0.0",
                "auto_run": {"enabled": True},
                "suggested_playbooks": [PLAYBOOK],
            },
        },
        "ticket_context": {"diagnostic_target": {"agent_status": agent}},
    }
    return SimpleNamespace(ticket_id="vpn-ticket", device_id=None, offering_code=offering, custom_fields=fields)


@pytest.mark.parametrize(("entrance", "offering"), [("internet", OFFERING), ("vpn", "network.vpn_issue"), (None, OFFERING)])
def test_vpn_autorun_is_scoped_to_the_published_named_entrance(entrance, offering):
    ticket = vpn_ticket(entrance=entrance, offering=offering)
    ticket.custom_fields["request_template"]["diagnostic_policy"]["suggested_playbooks"].append("different_playbook")
    runs, skips = collect_diagnostic_policy_auto_run_triggers(ticket=ticket, custom_fields=ticket.custom_fields, state=None)
    assert runs == skips == []


@pytest.mark.parametrize("agent", [None, "offline"])
def test_vpn_server_step_is_eligible_without_online_agent(agent):
    ticket = vpn_ticket(agent=agent)
    runs, skips = collect_diagnostic_policy_auto_run_triggers(ticket=ticket, custom_fields=ticket.custom_fields, state=None)
    assert skips == []
    assert [run["playbook_key"] for run in runs] == [PLAYBOOK]


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", ["ui_vpn.linux_route", "endpoint.context.diagnostic.collect"])
async def test_vpn_only_schedules_pinned_server_step_after_ticket_commit(monkeypatch, tool):
    ticket = vpn_ticket()
    repo = SimpleNamespace(add_event=AsyncMock(), update_ticket=AsyncMock())
    step = SimpleNamespace(
        step_key="ui_vpn_route", order_no=1, type="collect", tool=tool, params_template_json={},
        if_expr=None, timeout_sec=7, retry_policy_json={}, continue_on_error=False, parallel_group=None,
    )
    version = SimpleNamespace(id=1, version="1.0.0", manifest_json={})
    session = SimpleNamespace(execute=AsyncMock(return_value=SimpleNamespace(scalar_one_or_none=lambda: version)))
    get_steps = AsyncMock(return_value=(version, [step]))
    start = AsyncMock(return_value=(7, None))
    monkeypatch.setattr(form_triggers, "TicketEventsRepo", lambda _session: repo)
    monkeypatch.setattr(form_triggers, "PlaybookRepo", lambda _session: SimpleNamespace(get_version_with_steps=get_steps))
    monkeypatch.setattr(form_triggers, "start_run", start)
    started = await form_triggers.start_ticket_created_playbooks(
        session=session, state=object(), ticket=ticket, custom_fields=deepcopy(ticket.custom_fields),
    )
    if tool != "ui_vpn.linux_route":
        assert started == []
        start.assert_not_awaited()
        assert repo.add_event.await_args.kwargs["payload"]["reason"] == "vpn_playbook_invalid"
        return
    assert started == [7]
    assert start.await_args.kwargs["device_id"] == ""
    assert start.await_args.kwargs["defer"] is True
    assert start.await_args.kwargs["context_json"]["ticket_id"] == ticket.ticket_id
    assert start.await_args.kwargs["context_json"]["actor_role"] == "system"
    assert repo.add_event.await_args.kwargs["event_type"] == "playbook_started"


@pytest.mark.asyncio
async def test_operator_endpoint_step_reports_authoritative_offline_presence():
    device = EndpointDeviceRef(external_id="verified-device")
    port = SimpleNamespace(
        availability=AsyncMock(return_value=EndpointAvailability(status="available")),
        read_device_presence=AsyncMock(return_value=EndpointDevicePresenceProjection(
            device=device, display_name="Test computer", retired=False, online=False,
            last_seen_at=datetime.now(timezone.utc),
        )),
        read_device=AsyncMock(),
        list_capabilities=AsyncMock(),
    )
    [capability] = list_endpoint_platform_capabilities(execution_mode="endpoint")
    context = ReadinessContext(
        endpoint_port=port, endpoint_device_ref=device.external_id, endpoint_requires_online=True,
    )
    result = await CapabilityReadinessService().get_readiness(capability, context)
    assert result.readiness == "agent_offline"
    assert result.actions == []
    port.read_device_presence.assert_awaited_once_with(device)
    port.list_capabilities.assert_not_awaited()


@pytest.mark.asyncio
async def test_real_playbook_capability_route_records_server_result_and_ticket_evidence(monkeypatch):
    from app.services import playbook_engine
    from diagnostics import readiness
    from diagnostics.providers import server_connector
    from diagnostics.providers.ui_vpn import ROUTE_CAPABILITY

    ticket = vpn_ticket()
    run = SimpleNamespace(id=1, device_id="")
    step = SimpleNamespace(id=2, step_key="ui_vpn_route", timeout_sec=7)
    persisted_step = AsyncMock(return_value=object())
    repo = SimpleNamespace(create_step_run=persisted_step)
    capture = AsyncMock(return_value=SimpleNamespace(id="evidence-1"))
    check = AsyncMock(return_value={
        "status": "success", "route_status": "no_route", "summary": "Safe outcome",
        "evidence_preview": {"summary": "Safe outcome"},
    })

    @asynccontextmanager
    async def savepoint():
        yield

    session = SimpleNamespace(get=AsyncMock(return_value=ticket), begin_nested=savepoint)
    monkeypatch.setattr(readiness, "route_configuration", lambda: (object(), None))
    monkeypatch.setattr(server_connector, "run_route_check", check)
    monkeypatch.setattr(playbook_engine, "DiagnosticProjectionService", lambda _session: SimpleNamespace(
        project_capability_result=capture,
    ))
    await playbook_engine._execute_capability_step(
        session, None, repo, run, step, ROUTE_CAPABILITY,
        {"ticket_id": ticket.ticket_id}, {},
    )
    check.assert_awaited_once_with({})
    assert persisted_step.await_args.kwargs["output_json"]["route_status"] == "no_route"
    assert capture.await_args.kwargs["ticket_id"] == ticket.ticket_id
