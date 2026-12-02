from types import SimpleNamespace
from unittest.mock import AsyncMock
from datetime import datetime, timedelta, timezone

import pytest

from playbooks.catalog_diagnostics import NEW_SERVICE_ENTRIES, _PROFILES, catalog_diagnostic_playbook, scenario_check_plan
from diagnostics.providers.catalog_diagnostics import run_sources
from diagnostics.providers.ui_vpn_monitor import _website


pytestmark = pytest.mark.no_db
NETWORK = "network.map_ffd1970874d5741c19061d2dea08c023"


def ticket(offering=NETWORK, entrance="no_internet"):
    return SimpleNamespace(
        offering_code=offering,
        custom_fields={"request_scenario": {
            "session_id": "confirmed",
            "version_id": 1,
            "reported_context": {"key": entrance, "url": "https://untrusted.invalid"},
        }},
    )


def test_only_a_published_scenario_pair_can_supply_a_profile():
    plan = scenario_check_plan(ticket())
    assert plan.network
    assert "network_v1" in plan.context_profiles
    assert scenario_check_plan(ticket(entrance="new_key")) is None
    assert scenario_check_plan(ticket(offering="other")) is None
    unverified = ticket()
    del unverified.custom_fields["request_scenario"]["session_id"]
    assert scenario_check_plan(unverified) is None


def test_original_catalog_and_new_services_have_unique_plans():
    planned_new = sum(len(spec[3]) for spec in NEW_SERVICE_ENTRIES)
    assert len(_PROFILES) == 35 + len(NEW_SERVICE_ENTRIES)
    assert sum(map(len, _PROFILES.values())) == 202 + planned_new
    expected = catalog_diagnostic_playbook()["steps"]
    assert len(expected) == 1
    assert expected[0]["params_template_json"] == {}


@pytest.mark.parametrize(("http_status", "status", "expected"), [
    (200, "challenge", "warning"), (302, "login_redirect", "ok"),
    (401, "http_error", "warning"), (403, "http_error", "warning"),
    (None, "tls_error", "failed"), (None, "dns_error", "failed"),
])
def test_ui_vpn_website_reports_http_and_failure_stage(http_status, status, expected):
    observed = datetime.now(timezone.utc)
    row = {"url": "https://example.test/", "http_status": http_status, "status": status}
    report = {"origin": "vpn-server", "stale": False, "checked_at": observed.isoformat(), "sites": [row]}
    assert _website(report, "example.test")[0] == expected
    assert _website(report, "unknown.test")[0] == "not_configured"
    report["checked_at"] = (observed - timedelta(hours=1)).isoformat()
    assert _website(report, "example.test")[0] == "stale"


@pytest.mark.asyncio
async def test_provider_failures_are_independent():
    endpoint = AsyncMock(side_effect=TimeoutError)
    vpn = AsyncMock(return_value=("ok", "UI_VPN доступен"))
    results = await run_sources(endpoint, vpn)
    assert results == (("unavailable", "Источник диагностики недоступен."), ("ok", "UI_VPN доступен"))
    vpn.assert_awaited_once()


@pytest.mark.asyncio
async def test_both_providers_can_fail_without_losing_diagnostic_result():
    endpoint = AsyncMock(side_effect=TimeoutError)
    vpn = AsyncMock(side_effect=RuntimeError("provider raw error"))
    results = await run_sources(endpoint, vpn)
    assert [status for status, _ in results] == ["unavailable", "unavailable"]
    assert "provider raw error" not in repr(results)
