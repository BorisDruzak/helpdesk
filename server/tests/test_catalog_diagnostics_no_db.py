from types import SimpleNamespace
from unittest.mock import AsyncMock
from datetime import datetime, timedelta, timezone
import json

import pytest

from playbooks.catalog_diagnostics import (
    CATALOG_WEBSITE_HOSTS,
    NEW_SERVICE_ENTRIES,
    _PROFILES,
    catalog_diagnostic_playbook,
    recipe_digest,
    scenario_check_plan,
)
from diagnostics.providers import catalog_diagnostics
from diagnostics.providers import ui_vpn_monitor
from diagnostics.providers.catalog_diagnostics import _recipe, run_sources
from diagnostics.providers.ui_vpn_monitor import _website
from diagnostics.catalog_endpoint_evidence import _summarize
from domain_ports.endpoint import EndpointDeviceRef
from domain_ports.endpoint_context import EndpointDeviceContext
from domain_ports.endpoint_module_contracts_generated import EndpointRecipeModuleSpecV1, ModuleOperationStepV1, ModuleVersionViewV1
from scripts.plan_catalog_agent_network_recipes import build_plan


pytestmark = pytest.mark.no_db
NETWORK = "network.map_ffd1970874d5741c19061d2dea08c023"


def device_platform_context(device_id, platform):
    now = datetime.now(timezone.utc)
    return EndpointDeviceContext.model_validate({
        "device": {"id": device_id, "device_identifier": "test-agent", "display_name": "Test agent",
                   "retired_at": None, "last_seen_at": now, "online": True},
        "profiles": [{"profile": "inventory_v1", "status": "completed", "last_collected_at": now}],
        "snapshots": [{"id": "55555555-5555-4555-8555-555555555555", "profile": "inventory_v1",
                       "collected_at": now, "semantic_hash": None, "warnings": [], "sections": {
                           "system": {"platform": platform}, "hardware": {},
                           "memory": {"module_count": 0, "modules": []},
                           "storage": {"physical_devices": []}, "interfaces": [],
                       }}],
    })


@pytest.mark.asyncio
@pytest.mark.parametrize(("scope", "platform", "same_device", "allowed", "read"), [
    ("", "linux", True, True, False),
    ("Windows", "windows", True, True, True),
    ("windows", "linux", True, False, True),
    ("windows", None, True, False, True),
    ("windows", "windows", False, False, True),
    ("window", "windows", True, False, False),
    ("windows, linux", "linux", True, True, True),
    ("windows, linux", "windows", True, True, True),
    ("windows, linux", None, True, False, True),
    ("windows, linux", "linux", False, False, True),
    ("windows,invalid", "windows", True, False, False),
])
async def test_catalog_agent_platform_scope(monkeypatch, scope, platform, same_device, allowed, read):
    device = EndpointDeviceRef(external_id="22222222-2222-4222-8222-222222222222")
    device_id = device.external_id if same_device else "99999999-9999-4999-8999-999999999999"
    endpoint = SimpleNamespace(read_device_context=AsyncMock(return_value=device_platform_context(device_id, platform)))
    monkeypatch.setenv("HELPDESK_CATALOG_DIAGNOSTIC_AGENT_PLATFORM", scope)

    assert await catalog_diagnostics._agent_platform_allowed(endpoint, device) is allowed
    if read:
        endpoint.read_device_context.assert_awaited_once_with(device)
    else:
        endpoint.read_device_context.assert_not_awaited()


@pytest.mark.asyncio
async def test_combined_platform_scope_rejects_conflicting_device_snapshots(monkeypatch):
    device = EndpointDeviceRef(external_id="22222222-2222-4222-8222-222222222222")
    linux = device_platform_context(device.external_id, "linux")
    windows = device_platform_context(device.external_id, "windows")
    context = linux.model_copy(update={"snapshots": [*linux.snapshots, *windows.snapshots]})
    endpoint = SimpleNamespace(read_device_context=AsyncMock(return_value=context))
    monkeypatch.setenv("HELPDESK_CATALOG_DIAGNOSTIC_AGENT_PLATFORM", "windows,linux")

    assert not await catalog_diagnostics._agent_platform_allowed(endpoint, device)
    endpoint.read_device_context.assert_awaited_once_with(device)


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
    assert plan.recipe_profiles == ("network_no_internet", "network_control")
    assert scenario_check_plan(ticket(entrance="new_key")) is None
    assert scenario_check_plan(ticket(offering="other")) is None
    unverified = ticket()
    del unverified.custom_fields["request_scenario"]["session_id"]
    assert scenario_check_plan(unverified) is None


@pytest.mark.parametrize(("entered", "profile", "monitor"), [
    ("https://pos.gosuslugi.ru/portal?example=1 Ошибка", "pos", ("websites", "pos.gosuslugi.ru")),
    ("e.mail.ru", "mail", ("websites", "e.mail.ru")),
    ("https://pos.gosuslugi.ru@unapproved.invalid", "network_no_internet", ("wan", "central")),
    ("https://pos.gosuslugi.ru:8443", "network_no_internet", ("wan", "central")),
    ("https://pos.gosuslugi.ru.unapproved.invalid", "network_no_internet", ("wan", "central")),
    ("В описании https://pos.gosuslugi.ru", "network_no_internet", ("wan", "central")),
])
def test_browser_scenario_uses_only_registered_site_profiles(entered, profile, monitor):
    browser = ticket("workplace.map_37e149857377b49e3b0fa04d68f71463", "site")
    browser.custom_fields["request_scenario"]["answers"] = {"site_details": entered}
    plan = scenario_check_plan(browser)
    assert plan.recipe_profiles == ("network_control", profile)
    assert plan.monitor == monitor


def test_direct_website_entries_keep_independent_network_control():
    checked_profiles = set()
    for offering, entries in _PROFILES.items():
        for entry, (_, profile) in entries.items():
            if profile not in CATALOG_WEBSITE_HOSTS:
                continue
            plan = scenario_check_plan(ticket(offering, entry))
            if plan.network:
                assert plan.recipe_profiles[:2] == ("network_control", profile), (offering, entry)
                assert plan.monitor == ("websites", CATALOG_WEBSITE_HOSTS[profile])
                checked_profiles.add(profile)
    assert checked_profiles == CATALOG_WEBSITE_HOSTS.keys()


def test_reported_helpdesk_site_uses_its_own_diagnostic_profile():
    browser = ticket("workplace.map_37e149857377b49e3b0fa04d68f71463", "site")
    browser.custom_fields["request_scenario"]["answers"] = {
        "site_details": "https://helpdesk.sosnadmin.local/app/login Сайт не открывается",
    }

    plan = scenario_check_plan(browser)

    assert plan.recipe_profiles == ("helpdesk",)
    assert plan.monitor == ("services", "helpdesk-production-health")


def test_wrong_scenario_field_cannot_choose_a_site_probe():
    browser = ticket("workplace.map_37e149857377b49e3b0fa04d68f71463", "tls")
    browser.custom_fields["request_scenario"]["answers"] = {"site_details": "https://pos.gosuslugi.ru"}
    plan = scenario_check_plan(browser)
    assert plan.recipe_profiles == ("network_control", "network_no_internet")
    assert plan.monitor == ("wan", "central")


def test_general_site_report_selects_a_known_portal_from_the_request_details():
    report = ticket("other.map_ddc2f7fc64d8089319e2e41525142990", "business_system")
    report.custom_fields["request_scenario"]["answers"] = {"request_details": "frgu3.gosuslugi.ru:443"}
    plan = scenario_check_plan(report)
    assert plan.recipe_profiles == ("network_control", "frgu")
    assert plan.monitor == ("websites", "frgu3.gosuslugi.ru")


@pytest.mark.parametrize(("offering", "entry", "answers", "recipe", "monitor"), [
    ("other.map_9e162c1c7d796c67c9d64cdfe256a394", "undetermined",
     {"catalog_area": "online_service", "catalog_symptom": "cannot_open",
      "problem_details": "https://pos.gosuslugi.ru Ошибка"}, "pos", ("websites", "pos.gosuslugi.ru")),
    ("other.map_9e162c1c7d796c67c9d64cdfe256a394", "undetermined",
     {"catalog_area": "network", "catalog_symptom": "slow_unstable",
      "problem_details": "https://unknown.example.test"}, "network_no_internet", ("wan", "central")),
    ("other.map_9e162c1c7d796c67c9d64cdfe256a394", "undetermined",
     {"catalog_area": "online_service", "catalog_symptom": "sign_in",
      "problem_details": "https://pos.gosuslugi.ru Ошибка"}, None, None),
    ("other.map_9e162c1c7d796c67c9d64cdfe256a394", "undetermined",
     {"catalog_area": "unknown", "catalog_symptom": "cannot_open",
      "problem_details": "https://pos.gosuslugi.ru Ошибка"}, None, None),
    ("other.map_e5be59fac3e02af87cde815b2750e947", "not_found",
     {"problem_area": "network", "free_description": "https://frgu3.gosuslugi.ru Отказ"},
     "frgu", ("websites", "frgu3.gosuslugi.ru")),
    ("other.map_e5be59fac3e02af87cde815b2750e947", "not_found",
     {"problem_area": "equipment", "free_description": "https://frgu3.gosuslugi.ru Отказ"}, None, None),
])
def test_fallback_network_probe_requires_matching_classification(offering, entry, answers, recipe, monitor):
    report = ticket(offering, entry)
    report.custom_fields["request_scenario"]["answers"] = answers
    plan = scenario_check_plan(report)
    if recipe:
        assert plan.context_profiles == ("network_v1",)
        assert plan.recipe_profiles == ("network_control", recipe)
    else:
        assert plan.signals == ("PRESENCE",)
        assert not plan.context_profiles and not plan.recipe_profiles
    assert plan.monitor == monitor


@pytest.mark.parametrize(("capability", "fact", "text"), [
    ("dns.resolve", {"status": "failed", "error_code": "dns_not_found"}, "имя не разрешилось"),
    ("tcp.connect", {"status": "failed", "error_code": "tcp_timed_out"}, "время ожидания соединения истекло"),
    ("tcp.connect", {"status": "failed", "error_code": "tcp_unreachable"}, "соединение недоступно"),
    ("tcp.connect", None, "проверка не выполнена"),
])
def test_agent_network_evidence_distinguishes_observed_failure_from_unexecuted_step(capability, fact, text):
    run = SimpleNamespace(request=SimpleNamespace(kind="module"))
    projection = SimpleNamespace(status="failed", safe_result={"steps": [
        {"capability": capability, "status": "failed" if fact else "canceled", "safe_result": fact},
    ]})
    status, summary = _summarize(run, projection)
    assert status == "warning"
    assert text in summary


@pytest.mark.parametrize(("capability", "code", "expected"), [
    ("dns.resolve", "dns_not_found", "имя не разрешилось"),
    ("tcp.connect", "tcp_unreachable", "соединение недоступно"),
    ("tcp.connect", "network_target_disallowed", "адрес не разрешён политикой агента"),
    ("https.head", "tls_certificate_invalid", "сертификат не прошёл проверку"),
    ("https.head", "http_timed_out", "TLS проверен"),
])
def test_agent_evidence_uses_the_error_code_in_the_gateway_step(capability, code, expected):
    run = SimpleNamespace(request=SimpleNamespace(kind="module"))
    projection = SimpleNamespace(status="failed", safe_result={"steps": [
        {"capability": capability, "status": "failed", "error_code": code, "safe_result": None},
    ]})
    assert expected in _summarize(run, projection)[1]


@pytest.mark.parametrize(("http_status", "status"), [(200, "ok"), (302, "ok"), (403, "warning"), (502, "warning")])
def test_agent_reports_a_verified_https_status(http_status, status):
    run = SimpleNamespace(request=SimpleNamespace(kind="module"))
    projection = SimpleNamespace(status="succeeded", safe_result={"steps": [
        {"capability": "https.head", "status": "succeeded", "safe_result": {
            "status": "succeeded", "tls_verified": True, "http_status": http_status,
        }},
    ]})
    result, summary = _summarize(run, projection)
    assert result == status and f"HTTP {http_status}" in summary


def test_original_catalog_and_new_services_have_unique_plans():
    planned_new = sum(len(spec[3]) for spec in NEW_SERVICE_ENTRIES)
    assert len(_PROFILES) == 35 + len(NEW_SERVICE_ENTRIES)
    assert sum(map(len, _PROFILES.values())) == 202 + planned_new
    expected = catalog_diagnostic_playbook()["steps"]
    assert len(expected) == 1
    assert expected[0]["params_template_json"] == {}


def test_every_media_and_scan_entry_has_a_peripheral_check():
    cases = []
    for offering, entries in _PROFILES.items():
        for entry, (signals, _) in entries.items():
            if "MEDIA" in signals or "SCAN" in signals:
                profiles = scenario_check_plan(ticket(offering, entry)).recipe_profiles
                assert any(profile.startswith("peripheral_") for profile in profiles), (offering, entry)
                cases.append((offering, entry))
    assert len(cases) == 19


def test_peripheral_recipes_have_only_fixed_device_classes():
    plan = build_plan("production", include_peripheral=True)
    bindings = plan["helpdesk_profiles"]
    for kind in ("audio", "camera", "display", "imaging", "usb"):
        pin = bindings[f"peripheral_{kind}"]
        recipe = next(item["recipe"] for item in plan["modules"] if item["recipe"]["module_key"] == pin["module_key"])
        assert recipe["inputs"] == []
        assert recipe["steps"] == [{
            "step_id": kind, "capability": "peripheral.summary",
            "parameters": {"kind": {"kind": "literal", "value": kind}},
        }]


@pytest.mark.parametrize(("detected", "problems", "source", "expected"), [
    (3, 0, "windows_pnp", "ok"), (1, 1, "windows_pnp", "warning"),
    (0, None, "linux_sysfs", "warning"),
])
def test_operator_peripheral_evidence_distinguishes_detection_from_problems(detected, problems, source, expected):
    observed = {"kind": "camera", "detected_count": detected, "problem_count": problems,
                "status": "succeeded", "source": source}
    projection = SimpleNamespace(status="succeeded", safe_result={"steps": [
        {"capability": "peripheral.summary", "status": "succeeded", "safe_result": observed},
    ]})
    run = SimpleNamespace(request=SimpleNamespace(kind="module"))
    status, summary = _summarize(run, projection)
    assert status == expected
    assert "Видеоустройства" in summary and f"обнаружено {detected}" in summary
    if problems is not None:
        assert f"с ошибками Windows {problems}" in summary


def test_staging_recipes_have_one_fixed_target_and_no_inputs():
    plan = build_plan("staging")
    assert plan["target_hostnames"] == ["helpdesk-staging.sosnadmin.local"]
    assert {"network_vpn", "network_name_resolution"} <= plan["helpdesk_profiles"].keys()
    for module in plan["modules"]:
        recipe = module["recipe"]
        assert recipe["inputs"] == []
        assert all(step["parameters"]["target"] == {"kind": "literal", "value": plan["target_hostnames"][0]}
                   for step in recipe["steps"])
    production = build_plan("production")
    assert not set(plan["target_hostnames"]) & set(production["target_hostnames"])


@pytest.mark.parametrize(("profile", "target"), [("acti", "192.168.100.45"), ("registry", "192.168.100.12")])
def test_internal_services_use_fixed_tcp_recipes_only_in_production(profile, target):
    production = build_plan("production", include_https_head=True)
    assert target in production["target_ipv4_addresses"] and target not in production["target_hostnames"]
    pin = production["helpdesk_profiles"][profile]
    recipe = next(item["recipe"] for item in production["modules"] if item["recipe"]["module_key"] == pin["module_key"])
    assert not recipe["inputs"]
    assert recipe["steps"] == [{
        "step_id": "connect", "capability": "tcp.connect",
        "parameters": {
            "target": {"kind": "literal", "value": target},
            "port": {"kind": "literal", "value": 443},
            "timeout_ms": {"kind": "literal", "value": 3000},
        },
    }]
    assert f"{profile}_https" not in production["helpdesk_profiles"]
    assert profile not in build_plan("staging")["helpdesk_profiles"]


@pytest.mark.parametrize(("scenario_key", "entry", "profile", "monitor"), [
    ("monitored_acti", "document", "acti", "role:acti"),
    ("monitored_registry_engine", "record", "registry", "registry-engine-health"),
])
def test_diagnostics_preserves_independent_control_for_internal_service(scenario_key, entry, profile, monitor):
    from hashlib import sha256

    _, service, _, _ = next(item for item in NEW_SERVICE_ENTRIES if item[0] == scenario_key)
    offering = f"{service}.map_{sha256(scenario_key.encode()).hexdigest()[:32]}"
    plan = scenario_check_plan(ticket(offering, entry))
    assert {"network_control", profile} <= set(plan.recipe_profiles)
    assert plan.monitor == ("services", monitor)


@pytest.mark.parametrize(("environment", "count"), [("staging", 4), ("production", 16)])
def test_https_profiles_add_independent_fixed_probes(environment, count):
    baseline = build_plan(environment)
    extended = build_plan(environment, include_https_head=True)
    assert extended["modules"][:len(baseline["modules"])] == baseline["modules"]
    additional = extended["modules"][len(baseline["modules"]):]
    assert len(additional) == count
    for module in additional:
        recipe = module["recipe"]
        assert recipe["inputs"] == []
        step, = recipe["steps"]
        assert step["capability"] == "https.head"
        assert step["parameters"] == {
            "target": {"kind": "literal", "value": step["parameters"]["target"]["value"]},
            "timeout_ms": {"kind": "literal", "value": 5000},
        }
        assert step["parameters"]["target"]["value"] in extended["target_hostnames"]


@pytest.mark.parametrize("environment", ["staging", "production"])
def test_printer_profile_only_reads_the_spooler_inventory_and_queue(environment):
    baseline = build_plan(environment)
    plan = build_plan(environment, include_printer=True)
    assert plan["target_hostnames"] == baseline["target_hostnames"]
    probe, = plan["modules"][len(baseline["modules"]):]
    pin = plan["helpdesk_profiles"]["printer"]
    assert probe["recipe"]["module_key"] == pin["module_key"]
    assert probe["recipe"]["inputs"] == []
    assert [(step["capability"], step["parameters"]) for step in probe["recipe"]["steps"]] == [
        ("service.status", {"service_key": {"kind": "literal", "value": "print_service"}}),
        ("printer.list", {}),
        ("printer.queue.summary", {}),
    ]


@pytest.mark.parametrize(("offering", "entry", "profile"), [
    ("workplace.map_37e149857377b49e3b0fa04d68f71463", "start", "software_browser"),
    ("workplace.map_58cac1275515000d23146d6f2caed0b2", "certificate", "software_crypto"),
    ("workplace.map_8eff232166472b34e46aa56c244725e1", "word", "software_office"),
    ("workplace.map_8eff232166472b34e46aa56c244725e1", "format", "software_office"),
    ("workplace.map_b29cc631be0e149937d0e8e1aaf6d99a", "sync", "software_nextcloud"),
])
def test_known_software_profile_comes_from_confirmed_scenario(offering, entry, profile):
    assert profile in scenario_check_plan(ticket(offering, entry)).recipe_profiles
    unknown_program = ticket("workplace.map_16997ef09ff8c1847bf72e7b6f1501ca", "install")
    assert not any(key.startswith("software_") for key in scenario_check_plan(unknown_program).recipe_profiles)


@pytest.mark.asyncio
@pytest.mark.parametrize(("field", "substitute"), [
    ("target", "192.0.2.1"),
    ("port", 8443),
])
async def test_fixed_internal_service_rejects_other_targets_even_if_pinned(tmp_path, monkeypatch, field, substitute):
    profile = "acti"
    plan = build_plan("production")
    pin = plan["helpdesk_profiles"][profile]
    pin_file = tmp_path / "profiles.json"
    monkeypatch.setenv("HELPDESK_CATALOG_DIAGNOSTIC_RECIPES_FILE", str(pin_file))
    module = next(item for item in plan["modules"] if item["recipe"]["module_key"] == pin["module_key"])
    manifest = ModuleVersionViewV1.model_validate({**module, "module_key": pin["module_key"], "state": "published"})
    port = SimpleNamespace(read_module_version=AsyncMock(return_value=manifest))
    pin_file.write_text(json.dumps({profile: pin}), encoding="utf-8")
    assert (await _recipe(port, profile)).recipe == manifest.recipe

    module["recipe"]["steps"][0]["parameters"][field]["value"] = substitute
    manifest = ModuleVersionViewV1.model_validate({**module, "module_key": pin["module_key"], "state": "published"})
    pin["recipe_sha256"] = recipe_digest(manifest.recipe)
    pin_file.write_text(json.dumps({profile: pin}), encoding="utf-8")
    port.read_module_version.return_value = manifest
    with pytest.raises(ValueError, match="unexpected catalog internal service probe"):
        await _recipe(port, profile)


@pytest.mark.asyncio
async def test_fixed_software_recipe_rejects_another_program_even_if_its_digest_matches(tmp_path, monkeypatch):
    profile = "software_nextcloud"
    plan = build_plan("staging", include_software=True)
    pin = plan["helpdesk_profiles"][profile]
    pin_file = tmp_path / "profiles.json"
    monkeypatch.setenv("HELPDESK_CATALOG_DIAGNOSTIC_RECIPES_FILE", str(pin_file))
    module = next(item for item in plan["modules"] if item["recipe"]["module_key"] == pin["module_key"])
    manifest = ModuleVersionViewV1.model_validate({**module, "module_key": pin["module_key"], "state": "published"})
    assert manifest.recipe.inputs == []
    assert manifest.recipe.steps[0].capability == "software.find"
    pin_file.write_text(json.dumps({profile: pin}), encoding="utf-8")
    port = SimpleNamespace(read_module_version=AsyncMock(return_value=manifest))
    assert (await _recipe(port, profile)).recipe == manifest.recipe
    module["recipe"]["steps"][0]["parameters"]["name"]["value"] = "Unrelated software"
    manifest = ModuleVersionViewV1.model_validate({**module, "module_key": pin["module_key"], "state": "published"})
    pin["recipe_sha256"] = recipe_digest(manifest.recipe)
    pin_file.write_text(json.dumps({profile: pin}), encoding="utf-8")
    port.read_module_version.return_value = manifest
    with pytest.raises(ValueError, match="unexpected catalog software probe"):
        await _recipe(port, profile)


@pytest.mark.parametrize(("found", "status"), [(True, "ok"), (False, "warning")])
def test_software_evidence_reports_machine_inventory_without_exporting_its_matches(found, status):
    plan = build_plan("staging", include_software=True)
    pin = plan["helpdesk_profiles"]["software_nextcloud"]
    module = next(item for item in plan["modules"] if item["recipe"]["module_key"] == pin["module_key"])
    recipe = EndpointRecipeModuleSpecV1.model_validate(module["recipe"])
    run = SimpleNamespace(request=SimpleNamespace(kind="module", recipe=recipe))
    step = ModuleOperationStepV1.model_validate({
        "sequence": 0, "capability": "software.find", "status": "succeeded", "safe_result": {
            "schema_version": "software_find_result_v1", "status": "succeeded", "present": found,
            "collected_at": datetime.now(timezone.utc),
            "matches": [{"name": "untrusted inventory payload", "source": "windows_registry"}] if found else [],
        },
    })
    projection = SimpleNamespace(status="succeeded", safe_result={"steps": [
        step.model_dump(mode="json"),
    ]})
    actual, summary = _summarize(run, projection)
    assert actual == status
    assert "Nextcloud" in summary and "инвентаризации" in summary
    assert "untrusted inventory payload" not in summary


@pytest.mark.parametrize(("installation", "service_text"), [
    ({}, "остановлена"),
    ({"installed": True}, "остановлена"),
    ({"installed": False}, "отсутствует"),
])
def test_print_evidence_distinguishes_a_missing_or_stopped_spooler(installation, service_text):
    run = SimpleNamespace(request=SimpleNamespace(kind="module"))
    projection = SimpleNamespace(status="succeeded", safe_result={"steps": [
        {"capability": "service.status", "status": "succeeded", "safe_result": {
            "status": "succeeded", "service": {"service_key": "print_service", "state": "stopped", **installation},
        }},
        {"capability": "printer.list", "status": "succeeded", "safe_result": {
            "status": "succeeded", "printers": [],
        }},
        {"capability": "printer.queue.summary", "status": "succeeded", "safe_result": {
            "status": "succeeded", "job_count": 1, "paused_count": 1, "error_count": 0,
        }},
    ]})
    status, summary = _summarize(run, projection)
    assert status == "warning"
    assert service_text in summary and "обнаружено 0" in summary and "приостановлено 1" in summary


@pytest.mark.asyncio
async def test_selected_recipe_must_match_the_pinned_released_definition(tmp_path, monkeypatch):
    profile = "network_control"
    plan = build_plan("staging")
    bindings = plan["helpdesk_profiles"]
    pin = bindings[profile]
    pin_file = tmp_path / "profiles.json"
    pin_file.write_text(json.dumps(bindings), encoding="utf-8")
    monkeypatch.setenv("HELPDESK_CATALOG_DIAGNOSTIC_RECIPES_FILE", str(pin_file))
    module = next(item for item in plan["modules"] if item["recipe"]["module_key"] == pin["module_key"])
    manifest = ModuleVersionViewV1.model_validate({**module, "module_key": pin["module_key"], "state": "published"})
    port = SimpleNamespace(read_module_version=AsyncMock(return_value=manifest))
    request = await _recipe(port, profile)
    assert request.recipe == manifest.recipe
    assert request.inputs == {}
    pin["recipe_sha256"] = "0" * 64
    pin_file.write_text(json.dumps(bindings), encoding="utf-8")
    with pytest.raises(ValueError, match="unexpected catalog recipe"):
        await _recipe(port, profile)


@pytest.mark.asyncio
async def test_print_recipe_rejects_another_service_even_if_its_digest_matches(tmp_path, monkeypatch):
    module = build_plan("staging", include_printer=True)["modules"][-1]
    module["recipe"]["steps"][0]["parameters"]["service_key"]["value"] = "endpoint_agent"
    key = module["recipe"]["module_key"]
    manifest = ModuleVersionViewV1.model_validate({**module, "module_key": key, "state": "published"})
    pin_file = tmp_path / "profiles.json"
    pin_file.write_text(json.dumps({"printer": {
        "module_key": key, "version": manifest.version, "recipe_sha256": recipe_digest(manifest.recipe),
    }}), encoding="utf-8")
    monkeypatch.setenv("HELPDESK_CATALOG_DIAGNOSTIC_RECIPES_FILE", str(pin_file))
    with pytest.raises(ValueError, match="unexpected catalog print service"):
        await _recipe(SimpleNamespace(read_module_version=AsyncMock(return_value=manifest)), "printer")


@pytest.mark.asyncio
@pytest.mark.parametrize(("profiles", "available", "attempts", "selected", "incomplete"), [
    (("acti",), ("network_control", "network_control_https"),
     ("acti", "network_control", "network_control_https"), ("network_control", "network_control_https"), True),
    (("acti",), ("acti", "network_control", "network_control_https"),
     ("acti", "network_control", "network_control_https"), ("acti",), False),
    (("acti",), (), ("acti", "network_control", "network_control_https"), (), True),
    (("network_control", "registry"), ("network_control", "network_control_https"),
     ("network_control", "registry", "network_control_https"), ("network_control", "network_control_https"), True),
    (("network_control", "registry"), ("network_control", "registry"),
     ("network_control", "registry", "network_control_https"), ("network_control", "registry"), False),
    (("network_no_internet", "network_control"), ("network_control",),
     ("network_no_internet", "network_control", "network_no_internet_https", "network_control_https"),
     ("network_control",), True),
    (("gos",), ("gos", "gos_https", "network_control_https"),
     ("gos", "network_control", "gos_https", "network_control_https"), ("gos", "gos_https"), False),
    (("acti", "software_acti"), ("software_acti", "network_control", "network_control_https"),
     ("acti", "software_acti", "network_control", "network_control_https"),
     ("software_acti", "network_control", "network_control_https"), True),
    (("acti", "peripheral_camera"), ("peripheral_camera", "network_control", "network_control_https"),
     ("acti", "peripheral_camera", "network_control", "network_control_https"),
     ("peripheral_camera", "network_control", "network_control_https"), True),
    (("scan_share", "peripheral_imaging"), ("peripheral_imaging", "network_control", "network_control_https"),
     ("scan_share", "peripheral_imaging", "network_control", "network_control_https"),
     ("peripheral_imaging", "network_control", "network_control_https"), True),
    (("network_control", "network_no_internet", "esed", "software_crypto"),
     ("network_control", "network_no_internet", "software_crypto", "network_no_internet_https"),
     ("network_control", "network_no_internet", "esed", "software_crypto", "network_control_https", "network_no_internet_https"),
     ("network_control", "network_no_internet", "software_crypto", "network_no_internet_https"), True),
])
async def test_unavailable_site_recipe_keeps_independent_control_check(
    monkeypatch, profiles, available, attempts, selected, incomplete,
):
    results = {profile: object() for profile in available}
    optional = AsyncMock(side_effect=lambda _, profile: results.get(profile))
    monkeypatch.setattr(catalog_diagnostics, "_optional_recipe", optional)
    plan = SimpleNamespace(network=True, recipe_profiles=profiles)
    requests, missing = await catalog_diagnostics._recipe_intents(None, plan)
    assert missing == incomplete
    assert [call.args[1] for call in optional.await_args_list] == list(attempts)
    assert requests == {f"recipe:{profile}": results[profile] for profile in selected}


@pytest.mark.parametrize(("http_status", "status", "expected"), [
    (200, "challenge", "warning"), (302, "login_redirect", "ok"),
    (401, "http_error", "warning"), (403, "http_error", "warning"),
    (None, "tls_error", "failed"), (None, "dns_error", "failed"),
])
def test_ui_vpn_website_reports_http_and_failure_stage(http_status, status, expected):
    observed = datetime.now(timezone.utc)
    row = {"url": "https://example.test/", "http_status": http_status, "status": status}
    report = {"origin": "vpn-server", "stale": False, "checked_at": observed.isoformat(), "sites": [row]}
    status_result, summary = _website(report, "example.test")
    assert status_result == expected
    assert "example.test" in summary
    if http_status is not None:
        assert f"HTTP {http_status}" in summary
    assert _website(report, "unknown.test")[0] == "not_configured"
    report["checked_at"] = (observed - timedelta(hours=1)).isoformat()
    status_result, summary = _website(report, "example.test")
    assert status_result == "stale"
    assert "example.test" in summary and "HTTP " not in summary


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

@pytest.mark.asyncio
@pytest.mark.parametrize("profile", ["endpoint", "endpoint_https"])
async def test_endpoint_service_uses_its_verified_origin(tmp_path, monkeypatch, profile):
    production = build_plan("production", include_https_head=True)
    pin = production["helpdesk_profiles"][profile]
    assert profile not in build_plan("staging", include_https_head=True)["helpdesk_profiles"]
    module = next(item for item in production["modules"] if item["recipe"]["module_key"] == pin["module_key"])
    assert [step["capability"] for step in module["recipe"]["steps"]] == (
        ["https.head"] if profile.endswith("_https") else ["dns.resolve", "tcp.connect"]
    )
    for step in module["recipe"]["steps"]:
        assert step["parameters"]["target"] == {"kind": "literal", "value": "endpoint.sosnadmin.local"}
    assert not module["recipe"]["inputs"]

    profiles = tmp_path / "profiles.json"
    monkeypatch.setenv("HELPDESK_CATALOG_DIAGNOSTIC_RECIPES_FILE", str(profiles))
    profiles.write_text(json.dumps({profile: pin}), encoding="utf-8")
    module["module_key"], module["state"] = pin["module_key"], "published"
    port = SimpleNamespace(read_module_version=AsyncMock(return_value=ModuleVersionViewV1.model_validate(module)))
    assert (await _recipe(port, profile)).recipe == port.read_module_version.return_value.recipe

    module["recipe"]["steps"][0]["parameters"]["target"]["value"] = "helpdesk.sosnadmin.local"
    port.read_module_version.return_value = ModuleVersionViewV1.model_validate(module)
    pin["recipe_sha256"] = recipe_digest(port.read_module_version.return_value.recipe)
    profiles.write_text(json.dumps({profile: pin}), encoding="utf-8")
    with pytest.raises(ValueError, match="unexpected catalog internal service probe"):
        await _recipe(port, profile)


def test_endpoint_service_keeps_the_helpdesk_control_and_vpn_observation():
    entry, = [(code, entry) for code, entries in _PROFILES.items() for entry, config in entries.items()
              if entry == "cant_open" and config[1] == "endpoint"]
    plan = scenario_check_plan(ticket(*entry))
    assert plan.recipe_profiles == ("network_control", "endpoint")
    assert plan.monitor == ("services", "endpoint-platform-health")


@pytest.mark.asyncio
async def test_ui_vpn_warning_is_preserved_in_operator_evidence_without_agent(monkeypatch):
    from contextlib import asynccontextmanager
    import config

    @asynccontextmanager
    async def session():
        yield SimpleNamespace(get=AsyncMock(return_value=ticket()))

    monkeypatch.setattr(config, "REQUEST_SCENARIO_DIAGNOSTICS_ENABLED", True)
    monkeypatch.setattr(catalog_diagnostics, "get_session_maker", lambda: session)
    monkeypatch.setattr(catalog_diagnostics, "_queue_endpoint", AsyncMock(return_value=("skipped", "No agent")))
    monitor = AsyncMock(return_value=("warning", "Registered monitor requires attention"))
    monkeypatch.setattr(catalog_diagnostics, "read_ui_vpn_monitor", monitor)
    result = await catalog_diagnostics.run_catalog_diagnostics(
        actor=SimpleNamespace(actor_id=catalog_diagnostics.ACTOR_ID, actor_role="system"),
        ticket_id="test-ticket",
    )
    assert result["status"] == "success"
    assert result["diagnostic_status"] == result["evidence_preview"]["status"] == "warning"
    assert result["output"]["endpoint"]["status"] == "skipped"
    assert result["output"]["ui_vpn"]["status"] == "warning"
    monitor.assert_awaited_once_with(("wan", "central"))

@pytest.mark.parametrize(("module_key", "http_status", "expected"), [
    ("helpdesk.production.endpoint.https", 404, "info"),
    ("helpdesk.production.endpoint.https", 502, "warning"),
    ("helpdesk.production.gos.https", 404, "warning"),
])
def test_endpoint_root_response_reports_transport_without_claiming_service_health(module_key, http_status, expected):
    run = SimpleNamespace(request=SimpleNamespace(kind="module", module_key=module_key))
    projection = SimpleNamespace(status="succeeded", safe_result={"steps": [
        {"capability": "https.head", "status": "succeeded", "safe_result": {
            "status": "succeeded", "tls_verified": True, "http_status": http_status,
        }},
    ]})
    status, summary = _summarize(run, projection)
    assert status == expected
    assert f"HTTP {http_status}" in summary
    assert ("корневой адрес" in summary) == (expected == "info")


@pytest.mark.asyncio
@pytest.mark.parametrize(("profile", "target", "number", "capabilities"), [
    ("directum", "directumserver.sosnadmin.local", 80, ["dns.resolve", "tcp.connect"]),
    ("cups", "192.168.100.17", 631, ["tcp.connect"]),
    ("sip", "192.168.0.221", 5060, ["tcp.connect"]),
    ("file_antares", "192.168.100.4", 445, ["tcp.connect"]),
    ("file_department", "192.168.100.40", 445, ["tcp.connect"]),
    ("office", "office.sosnadmin.local", 443, ["dns.resolve", "tcp.connect"]),
    ("nextcloud", "cloud.sosnadmin.local", 443, ["dns.resolve", "tcp.connect"]),
    ("budget_planning", "ssl.budgetplan.minfin.ru", 80, ["dns.resolve", "tcp.connect"]),
    ("budget_registration", "reg-gp.minfin.ru", 443, ["dns.resolve", "tcp.connect"]),
    ("budget_certificate", "sobi.cert.roskazna.ru", 443, ["dns.resolve", "tcp.connect"]),
    ("eis", "www.zakupki.gov.ru", 443, ["dns.resolve", "tcp.connect"]),
    ("max", "web.max.ru", 443, ["dns.resolve", "tcp.connect"]),
    ("vkteams", "myteam.mail.ru", 443, ["dns.resolve", "tcp.connect"]),
])
async def test_registered_service_recipe_uses_its_own_host_and_port(
    tmp_path, monkeypatch, profile, target, number, capabilities,
):
    production = build_plan("production", include_https_head=True)
    pin = production["helpdesk_profiles"][profile]
    assert profile not in build_plan("staging")["helpdesk_profiles"]
    module = next(item for item in production["modules"] if item["recipe"]["module_key"] == pin["module_key"])
    steps = module["recipe"]["steps"]
    assert [step["capability"] for step in steps] == capabilities
    for step in steps:
        assert step["parameters"]["target"] == {"kind": "literal", "value": target}
    assert steps[-1]["parameters"]["port"] == {"kind": "literal", "value": number}

    pins = tmp_path / "profiles.json"
    monkeypatch.setenv("HELPDESK_CATALOG_DIAGNOSTIC_RECIPES_FILE", str(pins))
    pins.write_text(json.dumps({profile: pin}), encoding="utf-8")
    module.update(module_key=pin["module_key"], state="published")
    manifest = ModuleVersionViewV1.model_validate(module)
    port = SimpleNamespace(read_module_version=AsyncMock(return_value=manifest))
    assert (await _recipe(port, profile)).recipe == manifest.recipe

    steps[-1]["parameters"]["port"]["value"] = 8443
    manifest = ModuleVersionViewV1.model_validate(module)
    pin["recipe_sha256"] = recipe_digest(manifest.recipe)
    pins.write_text(json.dumps({profile: pin}), encoding="utf-8")
    port.read_module_version.return_value = manifest
    with pytest.raises(ValueError, match="unexpected catalog internal service probe"):
        await _recipe(port, profile)


@pytest.mark.parametrize(("entry", "signals", "profiles", "monitor"), [
    ("card", ["WEB"], ("network_control", "directum"), ("services", "role:directum")),
    ("offline", ["PRINT", "NET"], ("network_control", "cups", "printer"), ("services", "dopamine-cups-web")),
    ("scan_setup", ["SCAN", "NET"], ("network_control", "scan_share", "peripheral_imaging"), None),
])
def test_directum_printing_and_scanning_request_their_own_checks(entry, signals, profiles, monitor):
    offering, = [code for code, entries in _PROFILES.items()
                 if entry in entries and entries[entry][0] == signals
                 and entries[entry][1] in {"directum", "cups", "scan_share"}]
    plan = scenario_check_plan(ticket(offering, entry))
    assert plan.recipe_profiles == profiles
    assert plan.monitor == monitor


BUDGET = "section_0a4ff0f2b90f.map_07b32e23b30a9aafb0c0bb2d073c34d3"


@pytest.mark.parametrize(("entered", "profile", "host", "number"), [
    ("http://ssl.budgetplan.minfin.ru:80/ error", "budget_planning", "ssl.budgetplan.minfin.ru", 80),
    ("reg-gp.minfin.ru/application/", "budget_registration", "reg-gp.minfin.ru", 443),
    ("https://sobi.cert.roskazna.ru/.", "budget_certificate", "sobi.cert.roskazna.ru", 443),
])
def test_budget_uses_registered_customer_subportal(entered, profile, host, number):
    problem = ticket(BUDGET, "login")
    problem.custom_fields["request_scenario"]["answers"] = {"request_details": entered}
    scenario = scenario_check_plan(problem)
    assert scenario.recipe_profiles == ("network_control", profile, "software_crypto")
    assert scenario.monitor == ("websites", host)

    plan = build_plan("production", include_https_head=True)
    pin = plan["helpdesk_profiles"][profile]
    assert profile not in build_plan("staging")["helpdesk_profiles"]
    assert f"{profile}_https" not in plan["helpdesk_profiles"]
    recipe = next(m["recipe"] for m in plan["modules"] if m["recipe"]["module_key"] == pin["module_key"])
    assert [step["capability"] for step in recipe["steps"]] == ["dns.resolve", "tcp.connect"]
    assert all(step["parameters"]["target"] == {"kind": "literal", "value": host} for step in recipe["steps"])
    assert recipe["steps"][-1]["parameters"]["port"] == {"kind": "literal", "value": number}


@pytest.mark.parametrize("entered", [
    "description", "https://ssl.budgetplan.minfin.ru/", "https://reg-gp.minfin.ru:444/",
    "https://reg-gp.minfin.ru.invalid/", "https://u@reg-gp.minfin.ru/", "https://pos.gosuslugi.ru/",
])
def test_budget_rejects_unregistered_targets_and_keeps_control(entered):
    problem = ticket(BUDGET, "error")
    problem.custom_fields["request_scenario"]["answers"] = {"request_details": entered}
    scenario = scenario_check_plan(problem)
    assert scenario.recipe_profiles == ("network_control", "budget")
    assert scenario.monitor == ("wan", "central")


def test_budget_signature_uses_workstation_context_without_a_network_probe():
    problem = ticket(BUDGET, "signature")
    problem.custom_fields["request_scenario"]["answers"] = {"request_details": "https://sobi.cert.roskazna.ru/"}
    scenario = scenario_check_plan(problem)
    assert scenario.recipe_profiles == ("software_crypto",)
    assert scenario.monitor is None


@pytest.mark.parametrize(("source", "entry", "additional"), [
    ("eis", "login", ("software_crypto",)),
    ("eis", "signature", ("software_crypto",)),
    ("eis", "error", ()),
    ("max", "login", ()),
    ("max", "chat", ()),
    ("max", "file", ()),
    ("max", "call", ("peripheral_audio", "peripheral_camera")),
    ("max", "notify", ("software_browser",)),
    ("max", "screen", ("peripheral_display", "peripheral_audio")),
    ("max", "invite", ()),
    ("vkteams", "unreachable", ()),
    ("vkteams", "login", ()),
    ("vkteams", "call", ("peripheral_audio", "peripheral_camera")),
])
def test_public_service_scenarios_check_their_portal_and_independent_wan(source, entry, additional):
    offering, = [code for code, entries in _PROFILES.items() if entry in entries and entries[entry][1] == source]
    problem = ticket(offering, entry)
    problem.custom_fields["request_scenario"]["answers"] = {"request_details": "https://untrusted.invalid/"}
    plan = scenario_check_plan(problem)
    assert plan.recipe_profiles == ("network_control", source, *additional)
    assert plan.monitor == ("wan", "central")


def test_max_adds_https_when_eis_has_no_verified_linux_tls_profile():
    production = build_plan("production", include_https_head=True)
    assert {"eis", "max", "max_https"} <= production["helpdesk_profiles"].keys()
    assert "eis_https" not in production["helpdesk_profiles"]
    recipe = next(item["recipe"] for item in production["modules"]
                  if item["recipe"]["module_key"] == "helpdesk.production.max.https")
    step, = recipe["steps"]
    assert step["capability"] == "https.head"
    assert step["parameters"]["target"] == {"kind": "literal", "value": "web.max.ru"}


@pytest.mark.parametrize(("address", "profile"), [
    ("https://www.zakupki.gov.ru/", "eis"),
    ("https://web.max.ru/", "max"),
    ("https://myteam.mail.ru/webim/", "vkteams"),
])
def test_generic_website_scenario_uses_confirmed_public_portals(address, profile):
    problem = ticket("other.map_ddc2f7fc64d8089319e2e41525142990", "business_system")
    problem.custom_fields["request_scenario"]["answers"] = {"request_details": address}
    plan = scenario_check_plan(problem)
    assert plan.recipe_profiles == ("network_control", profile)
    assert plan.monitor == ("wan", "central")


@pytest.mark.parametrize("entry", ["group_rights", "contacts"])
def test_max_rights_and_contacts_do_not_run_external_probes(entry):
    offering, = [code for code, entries in _PROFILES.items() if entry in entries and entries[entry][1] == "max"]
    plan = scenario_check_plan(ticket(offering, entry))
    assert plan.signals == ("NONE",) and not plan.recipe_profiles and plan.monitor is None


def test_vk_teams_uses_the_messenger_origin_for_https():
    production = build_plan("production", include_https_head=True)
    pin = production["helpdesk_profiles"]["vkteams_https"]
    module = next(item for item in production["modules"] if item["recipe"]["module_key"] == pin["module_key"])
    step, = module["recipe"]["steps"]
    assert step["capability"] == "https.head"
    assert step["parameters"]["target"] == {"kind": "literal", "value": "myteam.mail.ru"}


def test_esed_keeps_independent_network_controls_until_a_portal_is_registered():
    offering, = [code for code, entries in _PROFILES.items() if entries.get("login", [None, None])[1] == "esed"]
    for entry, (signals, _) in _PROFILES[offering].items():
        problem = ticket(offering, entry)
        problem.custom_fields["request_scenario"]["answers"] = {"request_details": "https://esed.gov74.ru/"}
        plan = scenario_check_plan(problem)
        assert plan.recipe_profiles[:3] == ("network_control", "network_no_internet", "esed")
        assert ("software_crypto" in plan.recipe_profiles) == ("SIGN" in signals)
        assert plan.monitor == ("wan", "central")
    assert "esed" not in build_plan("production", include_https_head=True)["helpdesk_profiles"]


@pytest.mark.parametrize(("offering", "entry", "profile", "local", "monitor"), [
    ("workplace.map_8eff232166472b34e46aa56c244725e1", "onlyoffice", "office", (), "role:onlyoffice"),
    ("workplace.map_8eff232166472b34e46aa56c244725e1", "coedit", "office", (), "role:onlyoffice"),
    ("workplace.map_8eff232166472b34e46aa56c244725e1", "onlyoffice_export", "office", (), "role:onlyoffice"),
    ("workplace.map_b29cc631be0e149937d0e8e1aaf6d99a", "sync", "nextcloud", ("software_nextcloud",), "role:nextcloud"),
    ("access.map_7ea01aa08f6d58f379f0dc8af3adab53", "nextcloud", "nextcloud", (), "role:nextcloud"),
    ("access.map_7ea01aa08f6d58f379f0dc8af3adab53", "directum", "directum", (), "role:directum"),
    ("network.map_d1b7c07d183bf69006d2d57abe2800ec", "cant_call", "sip", ("peripheral_audio",), "ucm6302-pbx-sip"),
    ("network.map_d1b7c07d183bf69006d2d57abe2800ec", "no_ring", "sip", ("peripheral_audio",), "ucm6302-pbx-sip"),
    ("network.map_d1b7c07d183bf69006d2d57abe2800ec", "audio", "sip", ("peripheral_audio",), "ucm6302-pbx-sip"),
    ("network.map_d1b7c07d183bf69006d2d57abe2800ec", "softphone", "sip", ("peripheral_audio",), "ucm6302-pbx-sip"),
])
def test_internal_product_checks_preserve_control_and_independent_monitor(offering, entry, profile, local, monitor):
    plan = scenario_check_plan(ticket(offering, entry))
    assert plan.recipe_profiles == ("network_control", profile, *local)
    assert plan.monitor == ("services", monitor)


@pytest.mark.parametrize("entry", ["save", "word_merge", "office_readonly", "excel_refresh"])
def test_office_document_without_a_registered_resource_does_not_probe_onlyoffice(entry):
    plan = scenario_check_plan(ticket("workplace.map_8eff232166472b34e46aa56c244725e1", entry))
    assert plan.recipe_profiles[:2] == ("network_control", "office_resource")
    assert plan.monitor is None


@pytest.mark.parametrize(("entry", "additional"), [("connection", ()), ("resource", ("vipnet_resource",))])
def test_vipnet_uses_a_fixed_route_and_keeps_central_observation(entry, additional):
    offering, = [code for code, entries in _PROFILES.items() if entries.get(entry, [None, None])[1] == "vipnet"]
    problem = ticket(offering, entry)
    problem.custom_fields["request_scenario"]["answers"] = {"request_details": "https://unregistered.invalid/"}
    plan = scenario_check_plan(problem)
    assert plan.recipe_profiles == ("network_control", "vipnet", *additional)
    assert plan.monitor == ("services", "vipnet-routing")


@pytest.mark.asyncio
@pytest.mark.parametrize(("details", "approved", "expected"), [
    ("Не открывается 10.24.20.42", "10.24.20.0/24", "10.24.20.42"),
    ("Не открывается 10.24.21.42", "10.24.20.0/24", None),
    ("10.24.20.42 или 10.24.20.43", "10.24.20.0/24", None),
    ("Не открывается 10.24.20.42", "", None),
    ("Не открывается 10.24.20.42", "0.0.0.0/0", None),
])
async def test_vipnet_resource_uses_one_ipv4_inside_approved_routes(tmp_path, monkeypatch, details, approved, expected):
    profile = "vipnet_resource"
    production = build_plan("production")
    pin = production["helpdesk_profiles"][profile]
    item = next(module for module in production["modules"] if module["recipe"]["module_key"] == pin["module_key"])
    manifest = ModuleVersionViewV1.model_validate({**item, "module_key": pin["module_key"], "state": "published"})
    pins = tmp_path / "recipes.json"
    pins.write_text(json.dumps({profile: pin}), encoding="utf-8")
    monkeypatch.setenv("HELPDESK_CATALOG_DIAGNOSTIC_RECIPES_FILE", str(pins))
    monkeypatch.setenv("HELPDESK_CATALOG_VIPNET_ROUTE_CIDRS", approved)
    modules = SimpleNamespace(read_module_version=AsyncMock(return_value=manifest))
    offering, = [code for code, entries in _PROFILES.items() if entries.get("resource", [None, None])[1] == "vipnet"]
    problem = ticket(offering, "resource")
    problem.custom_fields["request_scenario"]["answers"] = {"request_details": details}

    recipe_intents, _incomplete = await catalog_diagnostics._recipe_intents(modules, scenario_check_plan(problem))
    resource = recipe_intents.get("recipe:" + profile)
    if expected is None:
        assert resource is None
        modules.read_module_version.assert_not_awaited()
    else:
        assert resource.inputs == {"target_ipv4": expected}
        assert [step.capability for step in resource.recipe.steps] == ["route.get"]


@pytest.mark.asyncio
@pytest.mark.parametrize(("observed", "prefix", "age", "expected"), [
    ("10.24.20.42", "10.24.20.0/24", 1, "ok"),
    ("10.24.20.42", "10.24.20.0/24", 16, "stale"),
    ("10.24.20.43", "10.24.20.0/24", 1, "unknown"),
    ("10.24.20.42", "10.24.21.0/24", 1, "unknown"),
])
async def test_vipnet_observation_is_specific_to_the_requested_address(monkeypatch, observed, prefix, age, expected):
    target = "10.24.20.42"
    stamp = (datetime.now(timezone.utc) - timedelta(minutes=age)).isoformat()
    fetch = AsyncMock(return_value={"data": {
        "target": observed, "prefix": prefix, "state": "via_vipnet", "checked_at": stamp,
    }})
    services = AsyncMock(return_value={"vipnet-routing": ("ok", "Общая проверка проходит.")})
    monkeypatch.setattr(ui_vpn_monitor, "_fetch", fetch)
    monkeypatch.setattr(ui_vpn_monitor, "_services", services)

    status, summary = await ui_vpn_monitor._vipnet_route(None, "https://observer.test", target)
    assert status == expected
    fetch.assert_awaited_once_with(None, "https://observer.test", "/api/v1/network/vipnet-route",
                                   params={"target": target})
    if expected == "unknown":
        assert "адресное наблюдение для 10.24.20.42 недоступно" in summary
        services.assert_awaited_once_with(None, "https://observer.test", {"vipnet-routing"})
    else:
        services.assert_not_awaited()
        if expected == "ok":
            assert "для 10.24.20.42 наблюдается маршрут через ViPNet" in summary


@pytest.mark.asyncio
async def test_vipnet_resource_dispatch_rejects_an_ip_removed_from_scope(monkeypatch):
    offering, = [code for code, entries in _PROFILES.items() if entries.get("resource", [None, None])[1] == "vipnet"]
    problem = ticket(offering, "resource")
    problem.endpoint_device_ref = "test-endpoint"
    problem.custom_fields["request_scenario"]["answers"] = {"request_details": "10.24.20.42"}
    session = AsyncMock()
    session.__aenter__.return_value = session
    session.get.return_value = problem
    run = SimpleNamespace(
        ticket_id="test-ticket", device_ref="test-endpoint", caller_key="scenario:recipe:vipnet_resource",
        request=SimpleNamespace(inputs={"target_ipv4": "10.24.20.42"}),
    )
    monkeypatch.setenv("HELPDESK_CATALOG_VIPNET_ROUTE_CIDRS", "10.24.21.0/24")
    error = await catalog_diagnostics.automatic_tool_target_error(run, lambda: session)
    assert error == "endpoint_vipnet_target_changed"


@pytest.mark.asyncio
async def test_vipnet_recipe_is_a_fixed_route_selection_without_a_service_request(tmp_path, monkeypatch):
    staging = build_plan("staging", include_https_head=True)
    production = build_plan("production", include_https_head=True)
    assert "vipnet" not in staging["helpdesk_profiles"]
    assert "vipnet_https" not in production["helpdesk_profiles"]
    assert "172.20.59.1" in production["target_ipv4_addresses"]
    pin = production["helpdesk_profiles"]["vipnet"]
    module = next(item for item in production["modules"] if item["recipe"]["module_key"] == pin["module_key"])
    assert not module["recipe"]["inputs"]
    step, = module["recipe"]["steps"]
    assert step["capability"] == "route.get"
    assert step["parameters"] == {
        "target": {"kind": "literal", "value": "172.20.59.1"},
        "port": {"kind": "literal", "value": 443},
        "family": {"kind": "literal", "value": "ipv4"},
        "timeout_ms": {"kind": "literal", "value": 3000},
    }
    file = tmp_path / "recipe-pins.json"
    monkeypatch.setenv("HELPDESK_CATALOG_DIAGNOSTIC_RECIPES_FILE", str(file))
    module.update(module_key=pin["module_key"], state="published")
    manifest = ModuleVersionViewV1.model_validate(module)
    reader = SimpleNamespace(read_module_version=AsyncMock(return_value=manifest))
    file.write_text(json.dumps({"vipnet": pin}), encoding="utf-8")
    assert (await _recipe(reader, "vipnet")).recipe == manifest.recipe

    step["parameters"]["target"]["value"] = "172.20.59.2"
    reader.read_module_version.return_value = ModuleVersionViewV1.model_validate(module)
    pin["recipe_sha256"] = recipe_digest(reader.read_module_version.return_value.recipe)
    file.write_text(json.dumps({"vipnet": pin}), encoding="utf-8")
    with pytest.raises(ValueError, match="unexpected catalog route probe"):
        await _recipe(reader, "vipnet")


@pytest.mark.parametrize(("status", "fact", "severity", "expected"), [
    ("succeeded", {"status": "succeeded", "source_ip": "192.168.100.45"}, "info", "ОС выбрала исходный адрес"),
    ("failed", {"status": "failed", "error_code": "route_unavailable"}, "warning", "не удалось определить исходный адрес"),
    ("failed", {"status": "failed", "error_code": "network_target_denied"}, "warning", "адрес не разрешён"),
])
def test_route_selection_is_not_reported_as_protected_service_availability(status, fact, severity, expected):
    run = SimpleNamespace(request=SimpleNamespace(kind="module", module_key="helpdesk.production.vipnet"))
    projection = SimpleNamespace(status=status, safe_result={"steps": [
        {"capability": "route.get", "status": status, "safe_result": fact},
    ]})
    actual, summary = _summarize(run, projection)
    assert actual == severity and expected in summary
    assert "192.168.100.45" not in summary
    if status == "succeeded":
        assert "Доступность ресурса проверяется отдельно" in summary


@pytest.mark.parametrize(("offering", "entry", "field", "extra"), [
    ("workplace.map_5516ad9bc1704104fad4c5e01abd4244", "scan_setup", "scan_setup_q1", ("peripheral_imaging",)),
    ("workplace.map_5e96bc1ac37fd8e3e23525cbdf523717", "scan_folder", "problem_details", ("peripheral_imaging",)),
    ("workplace.map_b29cc631be0e149937d0e8e1aaf6d99a", "access", "problem_details", ()),
    ("workplace.map_b29cc631be0e149937d0e8e1aaf6d99a", "save", "problem_details", ()),
    ("workplace.map_b29cc631be0e149937d0e8e1aaf6d99a", "link", "problem_details", ()),
    ("access.map_7ea01aa08f6d58f379f0dc8af3adab53", "file_share", "entry_file_share", ()),
    ("workplace.map_8eff232166472b34e46aa56c244725e1", "save", "save_facts", ()),
    ("workplace.map_8eff232166472b34e46aa56c244725e1", "word_merge", "word_merge_q2", ("software_office",)),
    ("workplace.map_8eff232166472b34e46aa56c244725e1", "office_readonly", "office_readonly_q1", ()),
    ("workplace.map_8eff232166472b34e46aa56c244725e1", "excel_refresh", "excel_refresh_q1", ("software_office",)),
])
def test_file_scenarios_select_registered_servers_from_the_published_field(offering, entry, field, extra):
    problem = ticket(offering, entry)
    problem.custom_fields["request_scenario"]["answers"] = {field: r"Источник: \\FILESERVER\test share\document.docx"}
    plan = scenario_check_plan(problem)
    assert plan.recipe_profiles == ("network_control", "file_department", *extra)
    assert plan.monitor == ("services", "centralized-file-service")


@pytest.mark.parametrize(("answer", "profile", "monitor"), [
    (r"\\ANTARES\test", "file_antares", "role:file_server"),
    ("smb://fileserver.sosnadmin.local/team", "file_department", "centralized-file-service"),
    (r"\\192.168.100.4\abc и \\antares.sosnadmin.local\def", "file_antares", "role:file_server"),
    (r"\\192.168.100.4\abc и \\192.168.100.40\def", None, None),
    (r"\\192.168.100.4\abc и \\other.invalid\def", None, None),
    (r"\\antares.sosnadmin.local.example.test\abc", None, None),
    (r"C:\Other\test", None, None),
    (r"\\?\UNC\ANTARES\test", None, None),
    ("smb://user@192.168.100.4/test", None, None),
    ("smb://192.168.100.4:446/test", None, None),
    ("https://192.168.100.4/path", None, None),
    ("smb://192.168.100.4/", None, None),
])
def test_file_selector_matches_only_explicit_unambiguous_smb_servers(answer, profile, monitor):
    problem = ticket("workplace.map_b29cc631be0e149937d0e8e1aaf6d99a", "access")
    problem.custom_fields["request_scenario"]["answers"] = {"problem_details": answer}
    plan = scenario_check_plan(problem)
    assert plan.recipe_profiles == (("network_control", profile) if profile else ("network_control",))
    assert plan.monitor == (("services", monitor) if monitor else None)


def test_file_selector_ignores_path_in_an_unrelated_field():
    problem = ticket("workplace.map_5516ad9bc1704104fad4c5e01abd4244", "scan_setup")
    problem.custom_fields["request_scenario"]["answers"] = {"device_location": r"\\ANTARES\test"}
    plan = scenario_check_plan(problem)
    assert plan.recipe_profiles == ("network_control", "scan_share", "peripheral_imaging")
    assert plan.monitor is None
