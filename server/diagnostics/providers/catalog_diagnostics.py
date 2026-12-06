"""Queue scenario-specific checks after the ticket is committed."""

import asyncio
import json
import logging
import os
import re
from datetime import datetime, timezone
from functools import partial
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path

from app.db.engine import get_session_maker
from app.db.models import Ticket
from app.repos.endpoint_tool_runs_repo import EndpointToolRunsRepo
from app.services.endpoint_device_reference_service import EndpointDeviceSnapshotV1
from diagnostics.capability_models import DiagnosticEvidencePreview
from diagnostics.providers.ui_vpn_monitor import read_ui_vpn_monitor
from domain_ports.container import DomainPortContainer
from domain_ports.endpoint import EndpointDevicePresenceProjection, EndpointDeviceRef
from domain_ports.endpoint_context import EndpointDeviceContext
from domain_ports.endpoint_context_sections import BaselineSectionsV1, InventorySectionsV1
from domain_ports.endpoint_module_contracts_generated import ModuleVersionViewV1
from domain_ports.endpoint_tools import ToolRunRequestV1
from domain_ports.registry_contracts import ActiveBindingProjection, DeviceContextProjection, DeviceRef, RegistryNotFound
from playbooks.catalog_diagnostics import (
    ACTOR_ID, CAPABILITY, CATALOG_FIXED_SERVICE_HOSTS, CATALOG_INTERNAL_SERVICE_TCP,
    CATALOG_PERIPHERAL_CHECKS, CATALOG_ROUTE_PROBES, CATALOG_SOFTWARE_CHECKS,
    HTTPS_RECIPE_PROFILES, VIPNET_RESOURCE_INPUT, VIPNET_RESOURCE_ROUTE_PARAMS, recipe_digest, scenario_check_plan,
)
from tickets.diagnostic_target import resolve_ticket_diagnostic_target


_LOG = logging.getLogger(__name__)
_UNAVAILABLE = ("unavailable", "Источник диагностики недоступен.")
_BINDING_SOURCES = {"creator_primary_agent", "affected_user_primary_agent", "requester_selected_device"}
_MISSING = ("skipped", "Для обращения нет действующей подтверждённой привязки агента.")
_NETWORK_STEPS = {"dns.resolve", "tcp.connect", "route.get"}
_PRINTER_STEPS = {"service.status", "printer.list", "printer.status", "printer.queue.summary"}
_LOCAL_PROFILES = {"printer", *CATALOG_SOFTWARE_CHECKS, *CATALOG_PERIPHERAL_CHECKS}
_PROFILE_HINTS = {
    "scan_share": "Для проверки рабочей папки сканирования нужен её настроенный профиль.",
    "budget": "Для адресной проверки нужен адрес подпортала Электронного бюджета.",
    "esed": "Для адресной проверки ЕСЭД74 нужен подтверждённый адрес системы.",
    "office_resource": "Для адресной проверки нужен профиль папки или источника данных.",
}


async def _run_source(check):
    try:
        return await asyncio.wait_for(check(), timeout=12)
    except Exception:
        _LOG.warning("catalog_diagnostic_source_unavailable")
        return _UNAVAILABLE


async def run_sources(endpoint, vpn):
    return tuple(await asyncio.gather(_run_source(endpoint), _run_source(vpn)))


async def _registry_device(ticket, registry):
    target = resolve_ticket_diagnostic_target(ticket)
    if target.source not in _BINDING_SOURCES or not target.dispatch_device_id or not target.affected_person_id:
        return None
    device = DeviceRef(external_id=target.dispatch_device_id)
    binding = await registry.active_binding(device)
    if isinstance(binding, RegistryNotFound):
        return None
    if not isinstance(binding, ActiveBindingProjection):
        raise ValueError("registry binding unavailable")
    context = ticket.custom_fields["ticket_context"]
    original = context["target_device"].get("binding_id")
    if (binding.device != device or binding.requester.external_id != target.affected_person_id
            or not original or binding.binding.external_id != original):
        return None
    mapping = await registry.device_context(device)
    if isinstance(mapping, RegistryNotFound):
        return None
    if not isinstance(mapping, DeviceContextProjection):
        raise ValueError("registry mapping unavailable")
    if mapping.device != device or not mapping.endpoint_device_ref:
        return None
    return EndpointDeviceRef(external_id=mapping.endpoint_device_ref)


async def _agent_platform_allowed(endpoint, device: EndpointDeviceRef) -> bool:
    scope = os.getenv("HELPDESK_CATALOG_DIAGNOSTIC_AGENT_PLATFORM", "").strip().lower()
    if not scope:
        return True
    allowed_platforms = {platform.strip() for platform in scope.split(",")}
    if not allowed_platforms <= {"windows", "linux"}:
        return False
    context = await endpoint.read_device_context(device)
    if (not isinstance(context, EndpointDeviceContext) or str(context.device.id) != device.external_id
            or context.device.retired_at is not None):
        return False
    platforms = {
        snapshot.sections.system.platform
        for snapshot in context.snapshots
        if isinstance(snapshot.sections, (BaselineSectionsV1, InventorySectionsV1))
        and snapshot.sections.system.platform is not None
    }
    return len(platforms) == 1 and platforms <= allowed_platforms


def _approved_vipnet_ipv4(value):
    if not isinstance(value, str):
        return None
    raw_prefixes = os.getenv("HELPDESK_CATALOG_VIPNET_ROUTE_CIDRS", "").strip()
    if not raw_prefixes or len(raw_prefixes) > 4096:
        return None
    try:
        address = IPv4Address(value)
        networks = [IPv4Network(item.strip()) for item in raw_prefixes.split(",")]
    except ValueError:
        return None
    if any(network.prefixlen == 0 for network in networks):
        return None
    if address.is_unspecified or address.is_loopback or address.is_link_local or address.is_multicast or address.is_reserved:
        return None
    return str(address) if any(address in network for network in networks) else None


async def _recipe(modules, profile, *, target_ipv4=None):
    inputs = {}
    expected_inputs = []
    if profile == "vipnet_resource":
        approved_ip = _approved_vipnet_ipv4(target_ipv4)
        if approved_ip is None:
            return None
        inputs = {VIPNET_RESOURCE_INPUT: approved_ip}
        expected_inputs = [(VIPNET_RESOURCE_INPUT, "string")]
    path = os.getenv("HELPDESK_CATALOG_DIAGNOSTIC_RECIPES_FILE", "").strip()
    if not profile or not path:
        return None
    with Path(path).open(encoding="utf-8") as file:
        raw = file.read(32769)
    if len(raw) > 32768:
        raise ValueError("catalog recipes too large")
    bindings = json.loads(raw)
    if not isinstance(bindings, dict):
        raise ValueError("invalid catalog recipe bindings")
    config = bindings.get(profile)
    if config is None:
        return None
    module_key, version, expected_digest = config["module_key"], config["version"], config["recipe_sha256"]
    if not re.fullmatch(r"helpdesk\.[a-z][a-z0-9.]{0,80}", module_key) or not re.fullmatch(r"[0-9]{1,6}(\.[0-9]{1,6}){2}", version):
        raise ValueError("invalid catalog recipe identity")
    manifest = await modules.read_module_version(module_key, version)
    if not isinstance(manifest, ModuleVersionViewV1):
        raise ValueError("catalog recipe unavailable")
    base_profile = profile.removesuffix("_https")
    if profile != base_profile and base_profile in HTTPS_RECIPE_PROFILES:
        allowed = {"https.head"}
    elif profile in CATALOG_SOFTWARE_CHECKS:
        allowed = {"software.find"}
    elif profile in CATALOG_PERIPHERAL_CHECKS:
        allowed = {"peripheral.summary"}
    elif profile in CATALOG_INTERNAL_SERVICE_TCP:
        allowed = {"tcp.connect"}
    elif profile in CATALOG_ROUTE_PROBES or profile == "vipnet_resource":
        allowed = {"route.get"}
    elif profile in CATALOG_FIXED_SERVICE_HOSTS:
        allowed = {"dns.resolve", "tcp.connect"}
    else:
        allowed = _PRINTER_STEPS if profile == "printer" else _NETWORK_STEPS
    if (manifest.state != "published" or manifest.module_key != module_key or manifest.version != version
            or recipe_digest(manifest.recipe) != expected_digest
            or [(item.name, item.value_type) for item in manifest.recipe.inputs] != expected_inputs
            or any(step.capability not in allowed for step in manifest.recipe.steps)):
        raise ValueError("unexpected catalog recipe")
    if profile in CATALOG_SOFTWARE_CHECKS:
        expected = tuple((key, {"name": {"kind": "literal", "value": name}}) for key, name in CATALOG_SOFTWARE_CHECKS[profile])
        actual = tuple((step.step_id, step.model_dump(mode="json")["parameters"]) for step in manifest.recipe.steps)
        if actual != expected:
            raise ValueError("unexpected catalog software probe")
    if profile in CATALOG_PERIPHERAL_CHECKS:
        kind = CATALOG_PERIPHERAL_CHECKS[profile]
        expected = [(kind, {"kind": {"kind": "literal", "value": kind}})]
        actual = [(step.step_id, step.model_dump(mode="json")["parameters"]) for step in manifest.recipe.steps]
        if actual != expected:
            raise ValueError("unexpected catalog peripheral probe")
    if profile in CATALOG_INTERNAL_SERVICE_TCP:
        target, port = CATALOG_INTERNAL_SERVICE_TCP[profile]
        expected = [("connect", {
            "target": {"kind": "literal", "value": target},
            "port": {"kind": "literal", "value": port},
            "timeout_ms": {"kind": "literal", "value": 3000},
        })]
        actual = [(step.step_id, step.model_dump(mode="json")["parameters"]) for step in manifest.recipe.steps]
        if actual != expected:
            raise ValueError("unexpected catalog internal service probe")
    if profile in CATALOG_ROUTE_PROBES:
        expected = [("route", {
            key: {"kind": "literal", "value": value} for key, value in CATALOG_ROUTE_PROBES[profile].items()
        })]
        actual = [(step.step_id, step.model_dump(mode="json")["parameters"]) for step in manifest.recipe.steps]
        if actual != expected:
            raise ValueError("unexpected catalog route probe")
    if profile == "vipnet_resource":
        actual = [(step.step_id, step.model_dump(mode="json")["parameters"]) for step in manifest.recipe.steps]
        if actual != [("route", VIPNET_RESOURCE_ROUTE_PARAMS)]:
            raise ValueError("unexpected catalog ViPNet resource probe")
    service = CATALOG_FIXED_SERVICE_HOSTS.get(base_profile)
    if service is not None:
        service_host, service_port = service
        expected_capabilities = ("https.head",) if profile != base_profile else ("dns.resolve", "tcp.connect")
        if tuple(step.capability for step in manifest.recipe.steps) != expected_capabilities:
            raise ValueError("unexpected catalog internal service probe")
        for step in manifest.recipe.steps:
            target = step.parameters.get("target")
            if target is None or target.kind != "literal" or target.value != service_host:
                raise ValueError("unexpected catalog internal service probe")
            if step.capability == "tcp.connect":
                port = step.parameters.get("port")
                if port is None or port.kind != "literal" or port.value != service_port:
                    raise ValueError("unexpected catalog internal service probe")
    for step in manifest.recipe.steps:
        if step.capability == "service.status":
            service = step.parameters.get("service_key")
            if service is None or service.kind != "literal" or service.value != "print_service":
                raise ValueError("unexpected catalog print service")
    return ToolRunRequestV1(kind="module", module_key=module_key, version=version, inputs=inputs, recipe=manifest.recipe)


async def _optional_recipe(modules, profile, **options):
    try:
        return await asyncio.wait_for(_recipe(modules, profile, **options), timeout=4)
    except (OSError, KeyError, ValueError, TypeError, TimeoutError):
        return None


async def _recipe_intents(modules, plan):
    profiles = plan.recipe_profiles
    use_control_fallback = plan.network and "network_control" not in profiles
    lookups = (*profiles, "network_control") if use_control_fallback else profiles
    lookups += tuple(f"{profile}_https" for profile in lookups if profile in HTTPS_RECIPE_PROFILES)
    requests = await asyncio.gather(*(
        _optional_recipe(modules, profile, target_ipv4=plan.vipnet_resource_ipv4)
        if profile == "vipnet_resource" else _optional_recipe(modules, profile)
        for profile in lookups
    ))
    by_profile = dict(zip(lookups, requests, strict=True))
    incomplete = any(by_profile[profile] is None for profile in profiles)
    if use_control_fallback and any(by_profile[profile] is not None for profile in profiles if profile not in _LOCAL_PROFILES):
        del by_profile["network_control"]
        by_profile.pop("network_control_https", None)
    return {f"recipe:{profile}": request for profile, request in by_profile.items() if request is not None}, incomplete


async def automatic_tool_target_error(run, session_factory):
    async with session_factory() as session:
        ticket = await session.get(Ticket, run.ticket_id)
        if ticket is None or ticket.endpoint_device_ref != run.device_ref:
            return "endpoint_device_changed"
        plan = scenario_check_plan(ticket)
        if plan is None:
            return "endpoint_device_changed"
        if getattr(run, "caller_key", None) == "scenario:recipe:vipnet_resource":
            target_ipv4 = _approved_vipnet_ipv4(plan.vipnet_resource_ipv4)
            if target_ipv4 is None or run.request.inputs != {VIPNET_RESOURCE_INPUT: target_ipv4}:
                return "endpoint_vipnet_target_changed"
        ports = DomainPortContainer.from_config(registry_session=session)
        device = await _registry_device(ticket, ports.registry)
    if device is None or device.external_id != run.device_ref:
        return "endpoint_device_changed"
    if not await _agent_platform_allowed(ports.endpoint, device):
        return "endpoint_catalog_platform_scope"
    return None


async def _queue_endpoint(ticket_id, plan, sessions):
    if plan.signals == ("NONE",):
        return ("skipped", "Для этого входа предусмотрена проверка оператором.")
    async with sessions() as session:
        ticket = await session.get(Ticket, ticket_id)
        ports = DomainPortContainer.from_config(registry_session=session)
        device = await _registry_device(ticket, ports.registry)
    if device is None:
        return _MISSING

    presence = await ports.endpoint.read_device_presence(device)
    if not isinstance(presence, EndpointDevicePresenceProjection) or presence.device != device:
        return _UNAVAILABLE
    if presence.retired or not presence.online:
        return ("offline", "Привязанный Endpoint Agent сейчас вне сети.")
    if not await _agent_platform_allowed(ports.endpoint, device):
        return ("skipped", "Платформа устройства не подтверждена для автоматических проверок агента.")

    intents = {p: ToolRunRequestV1(kind="context_collection", profile=p) for p in plan.context_profiles}
    recipes, incomplete = await _recipe_intents(ports.endpoint_modules, plan)
    intents.update(recipes)
    if not intents:
        if plan.signals == ("PRESENCE",):
            return ("ok", "Привязанный Endpoint Agent в сети.")
        return ("not_configured", "Агент в сети. Для выбранного входа пока нет настроенной операции.")

    snapshot = EndpointDeviceSnapshotV1(device_ref=device.external_id, display_name=presence.display_name,
        retired=False, last_seen_at=presence.last_seen_at, captured_at=datetime.now(timezone.utc))
    async with sessions() as session:
        async with session.begin():
            ticket = await session.get(Ticket, ticket_id, with_for_update=True)
            if ticket.endpoint_device_ref and ticket.endpoint_device_ref != device.external_id:
                return ("skipped", "Устройство обращения изменилось до постановки проверки.")
            ticket.endpoint_device_ref = device.external_id
            ticket.endpoint_device_snapshot_json = snapshot.model_dump(mode="json")
            await session.flush()
            repo = EndpointToolRunsRepo(session)
            for key, request in intents.items():
                await repo.create_pending(request, actor_id=ACTOR_ID, actor_role="system", ticket_id=ticket_id,
                                          device_ref=device.external_id, caller_key=f"scenario:{key}")
    message = "Проверки агента поставлены в очередь. Результаты появятся в истории инструментов Endpoint."
    if incomplete:
        hints = [_PROFILE_HINTS[profile] for profile in plan.recipe_profiles
                 if profile in _PROFILE_HINTS and f"recipe:{profile}" not in recipes]
        if "vipnet_resource" in plan.recipe_profiles and "recipe:vipnet_resource" not in recipes:
            if _approved_vipnet_ipv4(plan.vipnet_resource_ipv4) is None:
                hints.append("Для проверки ресурса ViPNet укажите один IP из разрешённых маршрутов.")
            else:
                hints.append("Адресная проверка ViPNet временно недоступна.")
        message += " " + (" ".join(hints) or "Часть активных проверок цели недоступна или пока без профиля.")
    return ("queued", message)


async def run_catalog_diagnostics(**kwargs):
    import config

    actor = kwargs.get("actor")
    if (not config.REQUEST_SCENARIO_DIAGNOSTICS_ENABLED or kwargs.get("params")
            or getattr(actor, "actor_id", None) != ACTOR_ID or getattr(actor, "actor_role", None) != "system"):
        return {"status": "error", "error_code": "SCENARIO_DIAGNOSTIC_NOT_AUTHORIZED"}
    ticket_id = kwargs.get("ticket_id")
    sessions = get_session_maker()
    async with sessions() as session:
        ticket = await session.get(Ticket, ticket_id)
        plan = scenario_check_plan(ticket)
    if plan is None:
        return {"status": "error", "error_code": "SCENARIO_DIAGNOSTIC_NOT_APPLICABLE"}
    target_ipv4 = _approved_vipnet_ipv4(plan.vipnet_resource_ipv4)
    monitor = ("vipnet_route", target_ipv4) if target_ipv4 else plan.monitor
    endpoint, vpn = await run_sources(partial(_queue_endpoint, ticket_id, plan, sessions),
                                      partial(read_ui_vpn_monitor, monitor))
    details = {"endpoint": {"status": endpoint[0], "summary": endpoint[1]},
               "ui_vpn": {"status": vpn[0], "summary": vpn[1]}}
    summary = f"Endpoint Agent — {endpoint[1]} {vpn[1]}"
    source_id = f"{CAPABILITY.id}:{ticket_id}"
    attention = {"warning", "failed", "unavailable", "stale", "offline"}
    diagnostic_status = "warning" if endpoint[0] in attention or vpn[0] in attention else "info"
    return {
        "status": "success",
        "diagnostic_status": diagnostic_status,
        "summary": summary,
        "source_id": source_id,
        "output": details,
        "evidence_preview": DiagnosticEvidencePreview(
            kind="catalog.diagnostics", domain="support", perspective="ticket",
            title=CAPABILITY.title, summary=summary, status=diagnostic_status, source_type="server_connector",
            source_id=source_id, artifact_refs=[],
        ).to_dict(),
    }
