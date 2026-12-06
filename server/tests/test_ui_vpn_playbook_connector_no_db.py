import json
import ssl
from types import SimpleNamespace

import pytest

from diagnostics.capability_registry import CapabilityRegistry
from diagnostics.execution_router import CapabilityExecutionRouter
from diagnostics.readiness import CapabilityReadinessService, ReadinessContext


pytestmark = pytest.mark.no_db

CAPABILITY = "ui_vpn.linux_route"


@pytest.fixture
def connector(monkeypatch, tmp_path):
    token = tmp_path / "ui-vpn-token"
    token.write_text("t" * 32, encoding="ascii")
    monkeypatch.setenv("HELPDESK_UI_VPN_BASE_URL", "https://ui-vpn.example.test")
    monkeypatch.setenv("HELPDESK_UI_VPN_TOKEN_FILE", str(token))
    monkeypatch.setenv("HELPDESK_UI_VPN_ROUTE_DESTINATION", "192.0.2.10")
    monkeypatch.delenv("HELPDESK_UI_VPN_CA_FILE", raising=False)


@pytest.mark.asyncio
async def test_only_playbook_catalog_exposes_ui_vpn():
    assert await CapabilityRegistry().resolve_capability(CAPABILITY) is None
    assert await CapabilityRegistry(include_playbook_connectors=True).resolve_capability(CAPABILITY)


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome", ["route_found", "no_route"])
async def test_route_check_uses_configured_destination_and_projects_only_safe_result(connector, monkeypatch, outcome):
    from diagnostics.providers import ui_vpn

    registry = CapabilityRegistry(include_playbook_connectors=True)
    capability = await registry.resolve_capability(CAPABILITY)
    readiness = await CapabilityReadinessService().get_readiness(capability, ReadinessContext())
    assert readiness.readiness == "available"
    requests = []

    class Exchange:
        def __init__(self, value):
            self.value = value

        async def __aenter__(self):
            return self.value

        async def __aexit__(self, *args):
            return None

    async def chunks(_size):
        yield json.dumps({"status": "ok", "data": {
            "check": "linux_route", "target": "192.0.2.10", "status": outcome,
            "checked_at": "2026-11-27T12:00:00+00:00",
            "result": {"gateway": "198.51.100.11", "untrusted": "raw result"},
        }}).encode()

    def post(url, **kwargs):
        requests.append((url, kwargs))
        response = SimpleNamespace(status=200, content_type="application/json",
                                   content=SimpleNamespace(iter_chunked=chunks))
        return Exchange(response)

    monkeypatch.setattr(ui_vpn.aiohttp, "ClientSession", lambda **_: Exchange(SimpleNamespace(post=post)))
    router = CapabilityExecutionRouter(capability_registry=registry)
    common = {"ticket_id": "fixture", "device_id": None, "capability_id": CAPABILITY,
              "actor": SimpleNamespace(actor_role="support"), "readiness": readiness}
    blocked = await router.run_capability(params={"destination": "198.51.100.11"}, **common)
    assert blocked["error_code"] == "UI_VPN_PARAMS_INVALID"
    result = await router.run_capability(params={}, **common)
    assert result["status"] == "success"
    assert result["route_status"] == outcome
    assert result["evidence_preview"]["perspective"] == "ui_vpn"
    assert "raw result" not in str(result)
    assert "198.51.100.11" not in str(result)
    assert len(requests) == 1
    url, request = requests[0]
    assert url == "https://ui-vpn.example.test/api/v1/network/diagnostics/checks"
    assert request["json"] == {"check": "linux_route", "destination": "192.0.2.10"}
    assert request["ssl"].verify_mode == ssl.CERT_REQUIRED
    assert request["allow_redirects"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize(("setting", "value"), [
    ("HELPDESK_UI_VPN_BASE_URL", "http://ui-vpn.example.test"),
    ("HELPDESK_UI_VPN_ROUTE_DESTINATION", "2001:db8::10"),
])
async def test_invalid_listener_configuration_blocks_playbook(connector, monkeypatch, setting, value):
    monkeypatch.setenv(setting, value)
    capability = await CapabilityRegistry(include_playbook_connectors=True).resolve_capability(CAPABILITY)
    readiness = await CapabilityReadinessService().get_readiness(capability, ReadinessContext())
    assert readiness.readiness == "integration_not_configured"
