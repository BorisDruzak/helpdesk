from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest


@pytest.mark.asyncio
async def test_runtime_snapshot_absent_returns_partial_not_crash() -> None:
    from observer.debug_facade import runtime_snapshot

    payload = await runtime_snapshot(object())

    assert payload["status"] == "partial"
    assert payload["runtime_snapshot_available"] is False


@pytest.mark.asyncio
async def test_presence_snapshot_without_mapping_omits_local_device_data() -> None:
    from observer.debug_facade import agent_presence_snapshot

    class UnmappedSession:
        async def execute(self, stmt):
            return SimpleNamespace(scalar_one_or_none=lambda: None)

    payload = await agent_presence_snapshot(UnmappedSession(), device_id="device-1", limit=5)

    assert payload == {
        "status": "unknown",
        "source": "endpoint",
        "error_code": "ENDPOINT_DEVICE_MAPPING_MISSING",
    }


@pytest.mark.asyncio
async def test_presence_snapshot_reads_mapped_safe_endpoint_context(monkeypatch) -> None:
    from domain_ports import DomainPortContainer
    from domain_ports.endpoint import EndpointDeviceRef
    from domain_ports.endpoint_context import EndpointContextDevice, EndpointDeviceContext
    from observer.debug_facade import agent_presence_snapshot

    context = EndpointDeviceContext(
        device=EndpointContextDevice(
            id=uuid4(), device_identifier="endpoint-1", display_name="Test workstation",
            last_seen_at=None, retired_at=None, online=False,
        ),
        profiles=(),
        snapshots=(),
    )
    read_context = AsyncMock(return_value=context)
    monkeypatch.setattr(
        DomainPortContainer,
        "from_config",
        lambda: SimpleNamespace(endpoint=SimpleNamespace(read_device_context=read_context)),
    )

    class MappedSession:
        async def execute(self, stmt):
            return SimpleNamespace(scalar_one_or_none=lambda: SimpleNamespace(endpoint_device_ref="endpoint-1"))

    payload = await agent_presence_snapshot(MappedSession(), device_id="device-1", limit=5)

    read_context.assert_awaited_once_with(EndpointDeviceRef(external_id="endpoint-1"))
    assert payload == {"status": "ok", "source": "endpoint", "context": context.model_dump(mode="json")}
