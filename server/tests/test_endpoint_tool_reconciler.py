from datetime import datetime, timezone
import importlib.util
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4
import pytest

pytestmark = pytest.mark.no_db


@pytest.mark.asyncio
async def test_pending_manual_module_cannot_dispatch_after_ticket_device_changes(monkeypatch):
    from app.services.endpoint_device_reference_service import EndpointDeviceReferenceService
    from app.services.endpoint_tool_reconciler import EndpointToolReconciler

    device = str(uuid4())
    newer_device = str(uuid4())
    ticket = str(uuid4())
    resolve = AsyncMock(return_value=SimpleNamespace(status="resolved", device_ref=newer_device))
    monkeypatch.setattr(EndpointDeviceReferenceService, "resolve_ticket", resolve)
    modules = SimpleNamespace(create_module_operation=AsyncMock())
    worker = EndpointToolReconciler(endpoint_port=None, modules_port=modules, session_factory=None)
    run = SimpleNamespace(run_id=str(uuid4()), ticket_id=ticket, device_ref=device, actor_id="support",
        request=SimpleNamespace(kind="module", module_key="test.dns", version="1.0.0", inputs={}), remote_ref=None)

    projection = await worker.project(run)

    resolve.assert_awaited_once_with(ticket)
    modules.create_module_operation.assert_not_awaited()
    assert projection.status == "failed" and projection.error_code == "endpoint_device_changed"


@pytest.mark.asyncio
async def test_reconcile_resume_does_not_resubmit_module():
    assert importlib.util.find_spec("app.services.endpoint_tool_reconciler") is not None
    from app.services.endpoint_tool_reconciler import EndpointToolReconciler
    from domain_ports.endpoint import EndpointNotFound
    modules = SimpleNamespace(create_module_operation=AsyncMock(), read_module_operation=AsyncMock(return_value=EndpointNotFound()))
    worker = EndpointToolReconciler(endpoint_port=None, modules_port=modules, session_factory=None)
    run = SimpleNamespace(run_id=str(uuid4()), ticket_id=str(uuid4()), device_ref=str(uuid4()),
        request=SimpleNamespace(kind="module"), remote_ref=str(uuid4()), status="running", attempt_count=0)
    projection = await worker.project(run)
    modules.create_module_operation.assert_not_awaited()
    assert projection.status == "failed" and projection.error_code == "endpoint_result_expired"


@pytest.mark.asyncio
async def test_context_identity_mismatch_is_not_committed_as_success():
    from app.services.endpoint_tool_reconciler import EndpointToolReconciler
    from domain_ports.endpoint_context import EndpointCollectionDetails, EndpointContextCollection
    from domain_ports.endpoint_tools import ToolRunRequestV1
    collection = EndpointContextCollection(id=uuid4(), device_id=uuid4(), profile="network_v1", status="completed",
        requested_at=datetime.now(timezone.utc), result_received_at=None, completed_at=None, failure_code=None)
    endpoint = SimpleNamespace(read_context_collection=AsyncMock(return_value=EndpointCollectionDetails(collection=collection, snapshot=None)))
    worker = EndpointToolReconciler(endpoint_port=endpoint, modules_port=None, session_factory=None)
    run = SimpleNamespace(run_id=str(uuid4()), device_ref=str(uuid4()), request=ToolRunRequestV1(kind="context_collection", profile="inventory_v1"), remote_ref=str(collection.id))
    result = await worker.project(run)
    assert result.status == "failed" and result.safe_result is None


def test_legacy_claim_predicate_excludes_new_ownership_and_module_residue():
    from app.services.endpoint_operation_reconciler import legacy_endpoint_claim_predicates
    predicates = " ".join(str(p) for p in legacy_endpoint_claim_predicates())
    assert "endpoint_tool_runs" in predicates and "NOT" in predicates
    assert "capability_code" in predicates


@pytest.mark.asyncio
async def test_module_result_for_another_target_is_rejected():
    from app.services.endpoint_tool_reconciler import EndpointToolReconciler
    from domain_ports.endpoint_module_contracts_generated import ModuleOperationDetailV1,EndpointRecipeModuleSpecV1
    from domain_ports.endpoint_tools import ToolRunRequestV1
    from tests.test_endpoint_modules_adapter import operation_payload,DEVICE
    payload=operation_payload()
    recipe=EndpointRecipeModuleSpecV1(schema_version="endpoint_recipe_module_v1",module_key="network.dns",supported_platforms=["windows_amd64"],
        inputs=[{"name":"host","value_type":"string"}],steps=[{"step_id":"dns","capability":"dns.resolve","parameters":{"target":{"kind":"input","name":"host"},"family":{"kind":"literal","value":"ipv4"}}}])
    request=ToolRunRequestV1(kind="module",module_key="network.dns",version="1.0.0",recipe=recipe,inputs={"host":"expected.example.test"})
    modules=SimpleNamespace(read_module_operation=AsyncMock(return_value=ModuleOperationDetailV1.model_validate(payload)))
    worker=EndpointToolReconciler(endpoint_port=None,modules_port=modules,session_factory=None)
    run=SimpleNamespace(run_id=str(uuid4()),device_ref=DEVICE,remote_ref=DEVICE,request=request)
    result=await worker.project(run)
    assert result.status=="failed" and result.safe_result is None


@pytest.mark.asyncio
async def test_terminal_context_without_snapshot_remains_incomplete(monkeypatch):
    from app.services.endpoint_device_reference_service import EndpointDeviceReferenceService
    from app.services.endpoint_tool_reconciler import EndpointToolReconciler
    from domain_ports.endpoint_context import EndpointContextCollection
    from domain_ports.endpoint_tools import ToolRunRequestV1
    device = uuid4()
    monkeypatch.setattr(EndpointDeviceReferenceService, "resolve_ticket",
        AsyncMock(return_value=SimpleNamespace(status="resolved", device_ref=str(device))))
    collection = EndpointContextCollection(id=uuid4(), device_id=device, profile="inventory_v1", status="completed",
        requested_at=datetime.now(timezone.utc), result_received_at=None, completed_at=None, failure_code=None)
    endpoint = SimpleNamespace(request_context_collection=AsyncMock(return_value=collection))
    worker = EndpointToolReconciler(endpoint_port=endpoint, modules_port=None, session_factory=None)
    run = SimpleNamespace(run_id=str(uuid4()), ticket_id=str(uuid4()), device_ref=str(device),
        request=ToolRunRequestV1(kind="context_collection", profile="inventory_v1"), remote_ref=None)
    result = await worker.project(run)
    assert result.status == "running" and result.remote_ref == str(collection.id) and result.safe_result is None


@pytest.mark.asyncio
async def test_creation_acceptance_is_not_module_completion(monkeypatch):
    from app.services.endpoint_device_reference_service import EndpointDeviceReferenceService
    from app.services.endpoint_tool_reconciler import EndpointToolReconciler
    from domain_ports.endpoint_module_contracts_generated import ModuleOperationV1
    device = uuid4()
    monkeypatch.setattr(EndpointDeviceReferenceService, "resolve_ticket",
        AsyncMock(return_value=SimpleNamespace(status="resolved", device_ref=str(device))))
    now = datetime.now(timezone.utc)
    result = ModuleOperationV1(schema_version="endpoint_module_operation_v1", operation_id=uuid4(), device_id=device,
        module_key="test.dns", version="1.0.0", status="succeeded", created_at=now, deadline_at=now)
    modules = SimpleNamespace(create_module_operation=AsyncMock(return_value=result))
    worker = EndpointToolReconciler(endpoint_port=None, modules_port=modules, session_factory=None)
    run = SimpleNamespace(run_id=str(uuid4()), ticket_id=str(uuid4()), device_ref=str(device),
        request=SimpleNamespace(kind="module", module_key="test.dns", version="1.0.0", inputs={}), remote_ref=None)
    projection = await worker.project(run)
    assert projection.status == "running" and projection.safe_result is None


@pytest.mark.asyncio
@pytest.mark.parametrize("observed_same_collection", [True, False])
async def test_completed_context_reuses_only_a_current_snapshot_reobserved_at_completion(observed_same_collection):
    from datetime import timedelta
    from app.services.endpoint_tool_reconciler import EndpointToolReconciler
    from domain_ports.endpoint_context import EndpointCollectionDetails, EndpointContextCollection, EndpointDeviceContext
    from domain_ports.endpoint_tools import ToolRunRequestV1

    now = datetime.now(timezone.utc)
    device = uuid4()
    collection = EndpointContextCollection(
        id=uuid4(), device_id=device, profile="network_v1", status="completed",
        requested_at=now - timedelta(seconds=3), result_received_at=now, completed_at=now, failure_code=None,
    )
    live = EndpointDeviceContext.model_validate({
        "device": {"id": device, "device_identifier": "test", "display_name": "Test",
                   "retired_at": None, "last_seen_at": now, "online": True},
        "profiles": [{"profile": "network_v1", "status": "completed",
                      "last_collected_at": now if observed_same_collection else now - timedelta(seconds=5)}],
        "snapshots": [{"id": uuid4(), "profile": "network_v1", "collected_at": now - timedelta(minutes=1),
                       "semantic_hash": "a" * 64, "warnings": [],
                       "sections": {"default_route": {"interface": "Ethernet", "gateway": "192.0.2.1"},
                                    "interfaces": [{"name": "Ethernet", "addresses": ["192.0.2.2"]}]}}],
    })
    endpoint = SimpleNamespace(
        read_context_collection=AsyncMock(return_value=EndpointCollectionDetails(collection=collection, snapshot=None)),
        read_device_context=AsyncMock(return_value=live),
    )
    worker = EndpointToolReconciler(endpoint_port=endpoint, modules_port=None, session_factory=None)
    run = SimpleNamespace(run_id=str(uuid4()), device_ref=str(device), remote_ref=str(collection.id),
                          request=ToolRunRequestV1(kind="context_collection", profile="network_v1"))
    result = await worker.project(run)
    assert result.status == ("succeeded" if observed_same_collection else "failed")
    assert (result.safe_result is not None) == observed_same_collection


@pytest.mark.asyncio
@pytest.mark.parametrize("variant", ["current", "raced", "foreign", "unavailable"])
async def test_delivery_is_optional_and_bound_to_a_matching_poll(variant):
    from app.services.endpoint_tool_reconciler import EndpointToolReconciler
    from domain_ports.endpoint import EndpointNotFound
    from domain_ports.endpoint_module_contracts_generated import EndpointDiagnosticDeliveryV1, ModuleOperationDetailV1
    from domain_ports.endpoint_tools import ToolRunRequestV1
    from tests.test_endpoint_modules_adapter import DEVICE, operation_payload

    detail = ModuleOperationDetailV1.model_validate(operation_payload())
    delivery = EndpointDiagnosticDeliveryV1.model_validate({
        "operation_id": DEVICE, "device_id": uuid4() if variant == "foreign" else DEVICE,
        "observed_at": datetime.now(timezone.utc), "last_transition_at": None,
        "state": "running" if variant == "raced" else "succeeded",
        "steps": [{
            "sequence": 0, "step_id": "dns", "capability": "dns.resolve", "command_id": uuid4(),
            "state": "succeeded", "execution": "finished", "last_transition_at": None,
            "gateway_elapsed_ms": 8, "collection_elapsed_ms": 3,
            "evidence_state": "available", "observation": None,
        }],
    })
    request = ToolRunRequestV1(kind="module", module_key=detail.module_key, version=detail.version, inputs={},
        recipe={"schema_version": "endpoint_recipe_module_v1", "module_key": detail.module_key,
                "supported_platforms": ["linux_amd64"], "inputs": [],
                "steps": [{"step_id": "dns", "capability": "dns.resolve",
                           "parameters": {"target": {"kind": "literal", "value": "example.test"},
                                          "family": {"kind": "literal", "value": "any"}}}]})
    modules = SimpleNamespace(
        read_module_operation=AsyncMock(return_value=detail),
        read_module_delivery=AsyncMock(return_value=EndpointNotFound() if variant == "unavailable" else delivery),
    )
    worker = EndpointToolReconciler(endpoint_port=None, modules_port=modules, session_factory=None)
    projection = await worker.project(SimpleNamespace(
        run_id=str(uuid4()), device_ref=DEVICE, remote_ref=DEVICE, request=request,
    ))
    assert projection.status == "succeeded"
    assert projection.safe_result is not None
    assert projection.delivery_snapshot == (delivery.model_dump(mode="json") if variant == "current" else None)
