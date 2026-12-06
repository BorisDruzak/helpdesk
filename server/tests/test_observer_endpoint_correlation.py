"""Persisted Endpoint delivery links in the local Observer MCP bundle."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import EndpointOperationLink, EndpointToolRun, ObserverTrace, Operation, Ticket
from mcp_helpdesk_server.tools.observer_tools import observer_debug_bundle


pytestmark = pytest.mark.db_cleanup("full")


@pytest.mark.asyncio
async def test_mcp_debug_bundle_correlates_exact_ticket_or_trace_without_exposing_payloads(test_engine, monkeypatch):
    session_factory = async_sessionmaker(test_engine)
    monkeypatch.setattr("app.db.get_session", session_factory)

    async def reuse_database():
        return None

    monkeypatch.setattr("mcp_helpdesk_server.bootstrap.ensure_db_started", reuse_database)
    now = datetime.now(UTC).replace(microsecond=0)
    transition = now - timedelta(minutes=2)
    transition_utc = transition.isoformat().replace("+00:00", "Z")
    ticket_id, other_ticket_id, run_id, trace_id, alias_trace, remote_id, endpoint_device_id, command_id = (
        str(uuid4()) for _ in range(8)
    )
    module_recipe = {
        "schema_version": "endpoint_recipe_module_v1",
        "module_key": "helpdesk.presence",
        "supported_platforms": ["windows_amd64"],
        "inputs": [],
        "steps": [{"step_id": "dns", "capability": "dns.resolve", "parameters": {
            "target": {"kind": "literal", "value": "withheld-recipe-destination.example"},
        }}],
    }
    async with session_factory() as session:
        for ticket, code in ((ticket_id, "T-920778"), (other_ticket_id, "T-920779")):
            session.add(Ticket(ticket_id=ticket, ticket_code=code, title="Observer correlation",
                               description="fixture", status="in_progress", requester_id="fixture"))
        await session.flush()
        session.add(Operation(operation_id=run_id, trace_id=trace_id, ticket_id=ticket_id, kind="endpoint_operation",
                              actor_role="support", status="failed", phase="endpoint_failed", queued_at=transition,
                              finished_at=now, error_message="withheld-operation-message"))
        await session.flush()
        session.add_all([
            ObserverTrace(trace_id=alias_trace, ticket_id=ticket_id, operation_id=run_id, root_kind="tool_call"),
            EndpointToolRun(
                run_id=run_id, ticket_id=ticket_id, actor_id="fixture", caller_key="withheld-caller-key",
                execution_kind="module", request_snapshot_json={"inputs": {"target": "withheld-request"}},
                request_sha256="f" * 64, created_at=transition,
                delivery_snapshot_json={
                    "operation_id": remote_id, "device_id": endpoint_device_id, "observed_at": now.isoformat(),
                    "state": "failed", "last_transition_at": transition.isoformat(), "reason": "dns_failed",
                    "steps": [{"sequence": 0, "step_id": "dns", "capability": "dns.resolve",
                               "command_id": command_id, "state": "failed", "execution": "finished",
                               "last_transition_at": transition.isoformat(), "reason": "dns_failed",
                               "gateway_elapsed_ms": 840, "evidence_state": "available",
                               "observation": {"source": "endpoint_agent", "collected_at": transition.isoformat(),
                                               "outcome": "negative", "completeness": "complete"}}],
                },
            ),
            EndpointOperationLink(
                link_id=str(uuid4()), operation_id=run_id, endpoint_device_ref=endpoint_device_id,
                endpoint_operation_ref=remote_id, capability_code="endpoint.module.recipe",
                module_key="helpdesk.presence", module_version="1.0.0", safe_module_snapshot_json=module_recipe,
                create_idempotency_key="withheld-idempotency-key", correlation_ref=f"helpdesk-tool:{run_id}",
                remote_status="failed", last_error_code="endpoint_result_expired", last_synced_at=now, next_attempt_at=now,
                safe_result_snapshot_json={"test": "withheld-result"},
            ),
        ])
        await session.commit()

    options = {"include_runtime_snapshot": False, "include_presence_snapshot": False}
    for locator in ({"ticket_id": ticket_id}, {"trace_id": trace_id}, {"trace_id": alias_trace}):
        response = await observer_debug_bundle({**options, **locator})
        assert response["status"] in {"ok", "partial"}
        items = response["endpoint_deliveries"]["items"]
        assert len(items) == 1
        item = items[0]
        assert item["ticket_id"] == ticket_id
        assert item["run_id"] == run_id
        assert item["trace_id"] == trace_id
        assert item["correlation_id"] == f"helpdesk-tool:{run_id}"
        assert item["endpoint_operation_id"] == remote_id
        assert item["link_state"] == "failed"
        assert item["helpdesk_error_code"] == "endpoint_result_expired"
        assert item["delivery"]["state"] == "failed"
        assert item["delivery"]["last_transition_at"] == transition_utc
        assert item["delivery"]["steps"] == [{
            "sequence": 0, "step_id": "dns", "capability": "dns.resolve", "command_id": command_id,
            "state": "failed", "execution": "finished", "last_transition_at": transition_utc,
            "reason": "dns_failed", "evidence_state": "available",
        }]
        assert "withheld-" not in str(item)

    for locator in ({"ticket_id": other_ticket_id, "trace_id": alias_trace},
                    {"ticket_id": ticket_id, "operation_id": str(uuid4())},
                    {"trace_id": str(uuid4())}):
        response = await observer_debug_bundle({**options, **locator})
        assert response["endpoint_deliveries"]["items"] == []

    async with session_factory() as session:
        marker = await session.get(EndpointToolRun, run_id)
        marker.delivery_snapshot_json = {
            **marker.delivery_snapshot_json,
            "operation_id": str(uuid4()),
        }
        await session.commit()

    response = await observer_debug_bundle({**options, "ticket_id": ticket_id})
    item = response["endpoint_deliveries"]["items"][0]
    assert item["delivery"] is None
    assert item["delivery_status"] == "invalid"
    assert command_id not in str(item)
