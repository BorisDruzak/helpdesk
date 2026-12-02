"""Published VPN workflow and its fixed server-side action."""

from typing import Any

from diagnostics.providers.ui_vpn import CAPABILITY_ID, ROUTE_CAPABILITY


VPN_OFFERING_CODE = "network.map_ffd1970874d5741c19061d2dea08c023"
VPN_ENTRY_POINT_KEY = "vpn"
VPN_PLAYBOOK_KEY = "vpn_route_diagnostic"
VPN_WORKFLOW_VERSION = "1.0.0"
VPN_ROUTE_STEP = "ui_vpn_route"
VPN_TITLE = "Диагностика подключения к VPN"


def vpn_diagnostic_policy() -> dict:
    return {
        "id": VPN_PLAYBOOK_KEY,
        "version": VPN_WORKFLOW_VERSION,
        "suggested_playbooks": [VPN_PLAYBOOK_KEY],
        "auto_run": {"enabled": True},
    }


def vpn_route_playbook() -> dict:
    from playbooks.catalog import normalize_playbook_draft

    return normalize_playbook_draft({
        "key": VPN_PLAYBOOK_KEY,
        "version": VPN_WORKFLOW_VERSION,
        "name": VPN_TITLE,
        "domain": "network",
        "owner": "helpdesk",
        "blocks": [{
            "id": VPN_ROUTE_STEP,
            "label": ROUTE_CAPABILITY.title,
            "tool": CAPABILITY_ID,
            "tool_manifest": ROUTE_CAPABILITY.to_dict(),
            "params": {},
            "timeout_sec": 7,
        }],
    })


def matches_vpn_diagnostic_workflow(ticket: Any, policy: dict, fields: dict) -> bool:
    if (
        policy.get("id") != VPN_PLAYBOOK_KEY
        or policy.get("version") != VPN_WORKFLOW_VERSION
        or getattr(ticket, "offering_code", None) != VPN_OFFERING_CODE
    ):
        return False
    scenario = fields.get("request_scenario")
    if not isinstance(scenario, dict) or not scenario.get("session_id") or not scenario.get("version_id"):
        return False
    entrance = scenario.get("reported_context")
    return isinstance(entrance, dict) and entrance.get("key") == VPN_ENTRY_POINT_KEY


def matches_vpn_playbook_steps(steps) -> bool:
    if len(steps) != 1:
        return False
    expected, = vpn_route_playbook()["steps"]
    return all(getattr(steps[0], field, None) == value for field, value in expected.items())


def vpn_autorun_key(ticket_id: str) -> str:
    return f"ticket:{ticket_id}:playbook:{VPN_PLAYBOOK_KEY}:diagnostic_policy_auto_run"
