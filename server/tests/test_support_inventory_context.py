from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID
from datetime import datetime, timezone
import pytest
from sqlalchemy.exc import SQLAlchemyError
from domain_ports.endpoint import EndpointUnavailable, EndpointNotFound
from domain_ports.endpoint_context import EndpointDeviceContext
from registry.endpoint_device_overlay import RegistryDeviceOverlay
from web_api import support_handlers

pytestmark = pytest.mark.no_db
DEVICE = "00000000-0000-0000-0000-000000000001"


@pytest.mark.asyncio
@pytest.mark.parametrize("confirmed", [True, False])
async def test_live_diagnostics_requires_confirmed_device_and_survives_context_failure(confirmed):
    from app.services.endpoint_device_reference_service import EndpointDeviceSnapshotV1
    from domain_ports.endpoint_module_contracts_generated import EndpointDiagnosticSessionV1

    now = datetime.now(timezone.utc)
    ticket = SimpleNamespace(
        endpoint_device_ref=DEVICE,
        endpoint_device_snapshot_json=EndpointDeviceSnapshotV1(
            device_ref=DEVICE, display_name="PC", retired=False, last_seen_at=now, captured_at=now,
        ).model_dump(mode="json") if confirmed else None,
    )
    diagnostic = EndpointDiagnosticSessionV1.model_validate({
        "device_id": DEVICE, "observed_at": now,
        "service_presence": {"device_id": DEVICE, "observed_at": now, "last_seen_at": now, "state": "current",
                             "agent_version": "3.2.298", "effective_capabilities": ["network.service_path"]},
        "interactive": {"state": "unknown", "observed_at": None, "reason": "unobserved"},
        "browsers": [{"browser_family": family, "state": "unknown", "observed_at": None, "extension_seen_at": None}
                     for family in ("chrome", "yandex")],
    })
    port = SimpleNamespace(read_device_context=AsyncMock(return_value=EndpointUnavailable()),
                           read_diagnostic_session=AsyncMock(return_value=diagnostic))
    result = await support_handlers._build_support_inventory_context(None, ticket, None, endpoint_port=port)
    assert result.status == "unavailable"
    assert result.diagnostic_session == (diagnostic if confirmed else None)
    assert port.read_diagnostic_session.await_count == int(confirmed)

@pytest.mark.asyncio
async def test_unmapped_ticket_never_reads_endpoint_or_legacy_telemetry():
    port = SimpleNamespace(read_device_context=AsyncMock())
    result = await support_handlers._build_support_inventory_context(None, SimpleNamespace(endpoint_device_ref=None, device_id=DEVICE), None, endpoint_port=port)
    assert result.status == "unmapped"
    assert result.context is None
    port.read_device_context.assert_not_awaited()

@pytest.mark.asyncio
@pytest.mark.parametrize("outcome", [EndpointUnavailable(), EndpointNotFound(), RuntimeError("provider failed")])
async def test_provider_failure_is_unknown_without_local_fallback(outcome):
    method = AsyncMock(side_effect=outcome) if isinstance(outcome, Exception) else AsyncMock(return_value=outcome)
    result = await support_handlers._build_support_inventory_context(None, SimpleNamespace(endpoint_device_ref=DEVICE, device_id="local-other"), None, endpoint_port=SimpleNamespace(read_device_context=method))
    assert result.status == "unavailable"
    assert result.context is None and result.registry is None
    assert method.await_args.args[0].external_id == DEVICE

@pytest.mark.asyncio
async def test_safe_context_uses_exact_endpoint_id_and_canonical_registry(monkeypatch):
    context = EndpointDeviceContext.model_validate({"device": {"id": DEVICE, "device_identifier": "pc", "display_name": "PC", "retired_at": None, "last_seen_at": None, "online": True}, "profiles": [], "snapshots": []})
    overlay = AsyncMock(return_value={UUID(DEVICE): RegistryDeviceOverlay(status="unmapped")})
    monkeypatch.setattr("registry.endpoint_device_overlay.read_registry_device_overlays", overlay)
    result = await support_handlers._build_support_inventory_context(None, SimpleNamespace(endpoint_device_ref=DEVICE, device_id="local-other"), None, endpoint_port=SimpleNamespace(read_device_context=AsyncMock(return_value=context)))
    assert result.status == "available"
    assert result.context == context and result.registry.status == "unmapped"
    overlay.assert_awaited_once_with(None, (UUID(DEVICE),))


@pytest.mark.asyncio
@pytest.mark.parametrize("with_diagnostic_method", [True, False])
async def test_registry_failure_preserves_available_endpoint_context(monkeypatch, with_diagnostic_method):
    from app.services.endpoint_device_reference_service import EndpointDeviceSnapshotV1

    context = EndpointDeviceContext.model_validate({"device": {"id": DEVICE, "device_identifier": "pc", "display_name": "PC", "retired_at": None, "last_seen_at": None, "online": True}, "profiles": [], "snapshots": []})
    overlay = AsyncMock(side_effect=SQLAlchemyError("registry unavailable"))
    monkeypatch.setattr("registry.endpoint_device_overlay.read_registry_device_overlays", overlay)
    ticket = SimpleNamespace(
        endpoint_device_ref=DEVICE,
        endpoint_device_snapshot_json=EndpointDeviceSnapshotV1(
            device_ref=DEVICE, display_name="PC", retired=False, last_seen_at=None,
            captured_at=datetime.now(timezone.utc),
        ).model_dump(mode="json"),
    )
    read_diagnostic = AsyncMock(side_effect=RuntimeError("diagnostic provider unavailable"))
    port = SimpleNamespace(read_device_context=AsyncMock(return_value=context))
    if with_diagnostic_method:
        port.read_diagnostic_session = read_diagnostic

    result = await support_handlers._build_support_inventory_context(
        None, ticket, None, endpoint_port=port,
    )

    assert result.status == "available"
    assert result.context == context
    assert result.registry.status == "unavailable"
    assert result.diagnostic_session is None
    assert read_diagnostic.await_count == int(with_diagnostic_method)
