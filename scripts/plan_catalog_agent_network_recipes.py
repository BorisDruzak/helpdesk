"""Prepare fixed Endpoint recipes for catalog checks, without publishing them."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

from domain_ports.endpoint_module_contracts_generated import EndpointRecipeModuleSpecV1
from playbooks.catalog_diagnostics import (
    CATALOG_FIXED_SERVICE_HOSTS, CATALOG_INTERNAL_SERVICE_TCP, CATALOG_PERIPHERAL_CHECKS, CATALOG_RECIPE_TITLES,
    CATALOG_ROUTE_PROBES, CATALOG_SOFTWARE_CHECKS, CATALOG_WEBSITE_HOSTS, HTTPS_RECIPE_PROFILES,
    VIPNET_RESOURCE_INPUT, VIPNET_RESOURCE_ROUTE_PARAMS, recipe_digest,
)


_PLATFORMS = ("windows_amd64", "linux_amd64")
_PUBLIC_TARGETS = {
    "network_no_internet": CATALOG_WEBSITE_HOSTS["gos"],
    "network_slow": CATALOG_WEBSITE_HOSTS["gos"],
    **CATALOG_WEBSITE_HOSTS,
}
_INTERNAL_CHECKS = ("network_control", "network_local", "network_name_resolution", "network_vpn", "helpdesk")


def _step(step_id, capability, **parameters):
    return {"step_id": step_id, "capability": capability,
            "parameters": {key: {"kind": "literal", "value": value} for key, value in parameters.items()}}


def build_plan(environment, *, include_https_head=False, include_printer=False, include_software=False,
               include_peripheral=False):
    if environment not in {"staging", "production"}:
        raise ValueError("unknown deployment environment")
    staging = environment == "staging"
    host = "helpdesk-staging.sosnadmin.local" if staging else "helpdesk.sosnadmin.local"
    specs = {profile: host for profile in _INTERNAL_CHECKS}
    if not staging:
        specs.update(_PUBLIC_TARGETS)
        for targets in (CATALOG_INTERNAL_SERVICE_TCP, CATALOG_FIXED_SERVICE_HOSTS):
            specs.update({profile: target for profile, (target, _) in targets.items()})
        specs.update({profile: params["target"] for profile, params in CATALOG_ROUTE_PROBES.items()})
        specs["vipnet_resource"] = None
    if include_https_head:
        specs.update({f"{profile}_https": target for profile, target in specs.items()
                      if profile in HTTPS_RECIPE_PROFILES})
    if include_printer:
        specs["printer"] = None
    if include_software:
        specs.update(dict.fromkeys(CATALOG_SOFTWARE_CHECKS))
    if include_peripheral:
        specs.update(dict.fromkeys(CATALOG_PERIPHERAL_CHECKS))
    modules, bindings = [], {}
    for profile, target in specs.items():
        key = f"helpdesk.{environment}.{profile.replace('_', '.')}"
        inputs = []
        if profile == "printer":
            steps = [
                _step("spooler", "service.status", service_key="print_service"),
                _step("printers", "printer.list"),
                _step("queue", "printer.queue.summary"),
            ]
        elif profile in CATALOG_SOFTWARE_CHECKS:
            steps = [_step(key, "software.find", name=name) for key, name in CATALOG_SOFTWARE_CHECKS[profile]]
        elif profile in CATALOG_PERIPHERAL_CHECKS:
            kind = CATALOG_PERIPHERAL_CHECKS[profile]
            steps = [_step(kind, "peripheral.summary", kind=kind)]
        elif profile in CATALOG_INTERNAL_SERVICE_TCP:
            _, port = CATALOG_INTERNAL_SERVICE_TCP[profile]
            steps = [_step("connect", "tcp.connect", target=target, port=port, timeout_ms=3000)]
        elif profile in CATALOG_ROUTE_PROBES:
            steps = [_step("route", "route.get", **CATALOG_ROUTE_PROBES[profile])]
        elif profile == "vipnet_resource":
            inputs = [{"name": VIPNET_RESOURCE_INPUT, "value_type": "string"}]
            steps = [{"step_id": "route", "capability": "route.get", "parameters": VIPNET_RESOURCE_ROUTE_PARAMS}]
        elif profile.endswith("_https"):
            steps = [_step("head", "https.head", target=target, timeout_ms=5000)]
        else:
            steps = [_step("resolve", "dns.resolve", target=target, family="any")]
            if profile != "network_name_resolution":
                _, port = CATALOG_FIXED_SERVICE_HOSTS.get(profile, (target, 443))
                steps.append(_step("connect", "tcp.connect", target=target, port=port, timeout_ms=3000))
        recipe = EndpointRecipeModuleSpecV1(
            schema_version="endpoint_recipe_module_v1", module_key=key,
            supported_platforms=list(_PLATFORMS), inputs=inputs, steps=steps,
        )
        modules.append({"display_name": CATALOG_RECIPE_TITLES[profile], "version": "1.0.0",
                        "recipe": recipe.model_dump(mode="json")})
        bindings[profile] = {"module_key": key, "version": "1.0.0", "recipe_sha256": recipe_digest(recipe)}
    ipv4_profiles = CATALOG_INTERNAL_SERVICE_TCP.keys() | CATALOG_ROUTE_PROBES.keys()
    return {
        "environment": environment,
        "modules": modules,
        "helpdesk_profiles": bindings,
        "target_hostnames": sorted({
            target for profile, target in specs.items()
            if target is not None and profile not in ipv4_profiles
        }),
        "target_ipv4_addresses": sorted(target for profile, target in specs.items() if profile in ipv4_profiles),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("environment", choices=("staging", "production"))
    parser.add_argument("--include-https-head", action="store_true")
    parser.add_argument("--include-printer", action="store_true")
    parser.add_argument("--include-software", action="store_true")
    parser.add_argument("--include-peripheral", action="store_true")
    args = parser.parse_args()
    plan = build_plan(args.environment, include_https_head=args.include_https_head, include_printer=args.include_printer,
                      include_software=args.include_software, include_peripheral=args.include_peripheral)
    print(json.dumps(plan, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
