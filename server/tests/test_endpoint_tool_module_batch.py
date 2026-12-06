"""Module batches through the ticket API, PostgreSQL and the real reconciler."""
import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

import config
from app.db.models import DiagnosticSession, EndpointToolRun, Ticket
from app.services.endpoint_device_reference_service import EndpointDeviceSnapshotV1
from app.services.endpoint_tool_reconciler import EndpointToolReconciler
from domain_ports.endpoint import EndpointUnavailable
from domain_ports.endpoint_modules import EndpointDeviceModulesPageV1, ModuleCapabilityCatalogV1, ModuleVersionViewV1
from domain_ports.endpoint_module_contracts_generated import ModuleCapabilityAuthoringV1, ModuleOperationV1, ModuleOperationDetailV1
from web_api import endpoint_tool_handlers

pytestmark = pytest.mark.db_cleanup("full")


def _dns_catalog(device_id, now):
    module = ModuleVersionViewV1(
        module_key="helpdesk.dns", display_name="DNS", version="1.0.0", state="published",
        recipe={
            "schema_version": "endpoint_recipe_module_v1", "module_key": "helpdesk.dns",
            "supported_platforms": ["windows_amd64"], "inputs": [{"name": "target", "value_type": "string"}],
            "steps": [{"step_id": "dns", "capability": "dns.resolve", "parameters": {
                "target": {"kind": "input", "name": "target"},
                "family": {"kind": "literal", "value": "any"},
            }}],
        },
    )
    primitives = ModuleCapabilityCatalogV1.model_construct(
        schema_version="endpoint_module_capability_catalog_v1",
        items=[ModuleCapabilityAuthoringV1(
            capability="dns.resolve", category="network", consent_required=False, display_name_ru="DNS",
            execution_timeout_seconds=10, feature_flag="endpoint_network_primitives_enabled",
            max_result_items=1, minimum_agent_version="3.2.67", parameter_schema_version="dns_resolve_parameters_v1",
            result_schema_version="dns_resolve_result_v1", platforms=["windows_amd64"], policy="network_target_policy",
            risk="controlled_read", parameters=[
                {"name": name, "allowed_sources": ["input", "literal"], "value_type": "string",
                 "required": True, "secret": False, "enum_values": None, "default_literal": None,
                     "minimum": None, "maximum": None} for name in ("target", "family")
            ],
        )],
    )
    return SimpleNamespace(
        list_primitives=AsyncMock(return_value=primitives),
        list_device_modules=AsyncMock(return_value=EndpointDeviceModulesPageV1(
            device_id=device_id, observed_at=now, next_cursor=None,
            items=[{**module.model_dump(), "availability": "available", "reason_code": None}],
        )),
        read_module_version=AsyncMock(return_value=module),
    )


@pytest.mark.asyncio
async def test_module_batch_replay_and_partial_result(test_client_light, test_engine, monkeypatch):
    monkeypatch.setattr(config, "ENDPOINT_TOOLS_WORKSPACE_ENABLED", True)
    ticket_id, device_id = str(uuid4()), str(uuid4())
    now = datetime.now(UTC)
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    snapshot = EndpointDeviceSnapshotV1(device_ref=device_id, display_name="Fixture", retired=False,
                                        last_seen_at=now, captured_at=now).model_dump(mode="json")
    async with sessions.begin() as session:
        session.add(Ticket(ticket_id=ticket_id, title="Batch fixture", description="Tools", status="in_progress",
                           endpoint_device_ref=device_id, endpoint_device_snapshot_json=snapshot))

    modules = _dns_catalog(device_id, now)
    ports = SimpleNamespace(endpoint=None, endpoint_modules=modules)
    monkeypatch.setattr(endpoint_tool_handlers, "_runtime", lambda _: (ports, None))
    headers = {"Authorization": "Bearer test-ui-admin-token"}
    base = f"/api/web/support/tickets/{ticket_id}/endpoint-tools"
    path = f"{base}/module-batches"
    recipes = [
        {"module_key": "helpdesk.dns", "version": "1.0.0", "inputs": {"target": target}}
        for target in ("first.example.test", "second.example.test")
    ]
    body = {"schema_version": "endpoint_tool_module_batch_create_v1", "expected_device_ref": device_id,
            "caller_key": "fixture-batch-key", "recipes": recipes}

    auditor_headers = {"Authorization": "Bearer test-ui-auditor-token"}
    forbidden = await test_client_light.post(path, headers=auditor_headers, json=body)
    assert forbidden.status == 403
    for invalid, status, code in (
        ({**recipes[1], "version": "2.0.0"}, 409, "endpoint_module_not_published"),
        ({**recipes[1], "inputs": {"unknown": "value"}}, 400, "endpoint_invalid_request"),
        (recipes[0], 400, "endpoint_invalid_request"),
    ):
        rejected = await test_client_light.post(path, headers=headers, json={**body, "recipes": [recipes[0], invalid]})
        assert rejected.status == status, await rejected.text()
        assert (await rejected.json())["error_code"] == code
    async with sessions() as session:
        assert not (await session.scalars(select(EndpointToolRun).where(EndpointToolRun.ticket_id == ticket_id))).all()

    first, replay = await asyncio.gather(*(
        test_client_light.post(path, headers=headers, json=body) for _ in range(2)
    ))
    assert first.status == 202, await first.text()
    assert replay.status == 202, await replay.text()
    accepted = (await first.json())["data"]
    assert (await replay.json())["data"] == accepted
    assert accepted["status"] == "running"
    assert [run["inputs"] for run in accepted["runs"]] == [recipe["inputs"] for recipe in recipes]
    assert len({run["run_id"] for run in accepted["runs"]}) == 2

    modules.list_device_modules.reset_mock(return_value=True)
    modules.list_device_modules.return_value = EndpointUnavailable()
    after_loss = await test_client_light.post(path, headers=headers, json=body)
    assert after_loss.status == 202, await after_loss.text()
    assert (await after_loss.json())["data"] == accepted
    conflict = await test_client_light.post(path, headers=headers, json={**body, "recipes": recipes[::-1]})
    assert conflict.status == 409, await conflict.text()
    assert (await conflict.json())["error_code"] == "endpoint_idempotency_conflict"
    modules.list_device_modules.assert_not_awaited()

    attempts = {}
    remote = {}

    async def create_operation(device, request, *, idempotency_key, correlation_id):
        target = request.inputs["target"]
        attempts.setdefault(target, []).append((device, request.model_dump(mode="json"), idempotency_key, correlation_id))
        receipt = remote.setdefault(target, {
            "schema_version": "endpoint_module_operation_v1", "operation_id": str(uuid4()),
            "device_id": device_id, "module_key": "helpdesk.dns", "version": "1.0.0",
            "created_at": now, "deadline_at": now + timedelta(minutes=5),
        })
        if target == "first.example.test" and len(attempts[target]) == 1:
            return EndpointUnavailable()  # Provider accepted, but its response was lost.
        return ModuleOperationV1(**receipt, status="queued")

    async def read_operation(operation):
        target, receipt = next((target, receipt) for target, receipt in remote.items()
                               if receipt["operation_id"] == operation.external_id)
        succeeded = target == "first.example.test"
        status = "succeeded" if succeeded else "expired"
        facts = {"schema_version": "dns_resolve_result_v1", "status": "succeeded", "target": target,
                 "address_count": 1, "addresses": [{"family": "ipv4", "address": "192.0.2.10"}], "collected_at": now}
        return ModuleOperationDetailV1(
            **receipt, status=status, completed_at=now, expected_step_count=1,
            steps=[{"sequence": 0, "capability": "dns.resolve", "status": status, "safe_result": facts if succeeded else None}],
        )

    modules.create_module_operation = create_operation
    modules.read_module_operation = read_operation
    modules.read_module_delivery = AsyncMock(return_value=EndpointUnavailable())
    worker = EndpointToolReconciler(endpoint_port=None, modules_port=modules, session_factory=sessions)
    for seconds, count in ((5, 2), (10, 1), (70, 1), (75, 1)):
        assert await worker.run_once(limit=3, now=now + timedelta(seconds=seconds)) == count

    batch_id = accepted["batch_id"]
    result = await test_client_light.get(f"{path}/{batch_id}", headers=auditor_headers)
    assert result.status == 200, await result.text()
    group = (await result.json())["data"]
    assert group["status"] == "partial"
    assert [run["run_id"] for run in group["runs"]] == [run["run_id"] for run in accepted["runs"]]
    succeeded, expired = group["runs"]
    assert [succeeded["status"], expired["status"]] == ["succeeded", "expired"]
    result = await test_client_light.get(f"{base}/runs/{succeeded['run_id']}", headers=headers)
    assert result.status == 200
    facts = (await result.json())["data"]["safe_result"]["steps"][0]["safe_result"]
    assert facts["addresses"] == [{"family": "ipv4", "address": "192.0.2.10"}]
    assert facts["collected_at"] == now.isoformat().replace("+00:00", "Z")
    wrong_type = await test_client_light.get(f"{base}/collections/{batch_id}", headers=headers)
    assert wrong_type.status == 404

    first_attempt, retried = attempts["first.example.test"]
    assert retried == first_attempt
    assert first_attempt[1]["inputs"] == {"target": "first.example.test"}
    assert first_attempt[2] != attempts["second.example.test"][0][2]
    assert len(attempts["second.example.test"]) == 1
    assert succeeded["remote_ref"] == remote["first.example.test"]["operation_id"]

    replacement = str(uuid4())
    catalog_page = _dns_catalog(device_id, now).list_device_modules.return_value

    async def remap_during_catalog_read(*_args, **_kwargs):
        async with sessions.begin() as session:
            ticket = await session.get(Ticket, ticket_id)
            ticket.endpoint_device_ref = replacement
            ticket.endpoint_device_snapshot_json = {**snapshot, "device_ref": replacement}
        return catalog_page

    modules.list_device_modules.side_effect = remap_during_catalog_read
    remapped = await test_client_light.post(path, headers=headers, json={**body, "caller_key": "admission-race"})
    assert remapped.status == 409, await remapped.text()
    assert (await remapped.json())["error_code"] == "endpoint_device_changed"
    async with sessions() as session:
        assert (await session.get(DiagnosticSession, batch_id)).status == "partial"
        assert len((await session.scalars(select(EndpointToolRun).where(EndpointToolRun.ticket_id == ticket_id))).all()) == 2
