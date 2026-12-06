"""Report or provision the published VPN entrance's diagnostic workflow."""

import argparse
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

from sqlalchemy import select, text


REPO_ROOT = Path(__file__).resolve().parents[1]
SERVER_ROOT = REPO_ROOT / "server"
for path in (str(REPO_ROOT), str(SERVER_ROOT)):
    if path not in sys.path:
        sys.path.insert(0, path)

from app.db import get_session, init_db, shutdown_db
from app.db.models import DiagnosticPolicy, HelpdeskServiceOffering, Playbook, PlaybookStep, PlaybookVersion
from app.db.request_scenario_models import RequestStudioScenario, RequestStudioScenarioVersion
from app.repos.helpdesk_policy_repo import HelpdeskPolicyRepo
from app.repos.playbook_repo import PlaybookRepo
from app.repos.service_catalog_repo import ServiceCatalogRepo, serialize_offering
from playbooks.vpn_diagnostics import (
    VPN_ENTRY_POINT_KEY,
    VPN_OFFERING_CODE,
    VPN_PLAYBOOK_KEY,
    VPN_TITLE,
    VPN_WORKFLOW_VERSION,
    matches_vpn_playbook_steps,
    vpn_diagnostic_policy,
    vpn_route_playbook,
)
from tickets.request_scenario_catalog import published_catalog_entries
from tickets.service_catalog_runtime import ServiceCatalogResolutionError, ServiceCatalogRuntimeResolver


ACTOR = "provision_vpn_diagnostics"


def _validate_published_version(scenario, version, expected_scenario_version: int | None):
    if not version or version.state != "published" or version.scenario_id != scenario.id:
        raise ValueError("VPN scenario has no current published version")
    if expected_scenario_version is not None and version.version != expected_scenario_version:
        raise ValueError(f"VPN scenario version is {version.version}, expected {expected_scenario_version}")
    pinned_policy = (version.definition.get("process_binding", {}).get("policy_refs") or {}).get("diagnostic")
    if pinned_policy not in (None, VPN_PLAYBOOK_KEY):
        raise ValueError("Published VPN scenario already pins another diagnostic policy")


async def provision(session, *, apply: bool, expected_scenario_version: int | None = None):
    if apply and (type(expected_scenario_version) is not int or expected_scenario_version < 1):
        raise ValueError("Applying VPN diagnostics requires a positive expected scenario version")
    # Match the scenario lifecycle lock order. Apply and audit in one transaction.
    scenario_query = select(RequestStudioScenario).where(
        RequestStudioScenario.offering_full_code == VPN_OFFERING_CODE,
        RequestStudioScenario.enabled.is_(True),
        RequestStudioScenario.archived.is_(False),
    )
    scenario = await session.scalar(scenario_query.with_for_update() if apply else scenario_query)
    if not scenario:
        raise ValueError("Active VPN scenario was not found")
    version = await session.get(RequestStudioScenarioVersion, scenario.published_version_id)
    _validate_published_version(scenario, version, expected_scenario_version)

    offering_query = select(HelpdeskServiceOffering).where(HelpdeskServiceOffering.full_code == VPN_OFFERING_CODE)
    offering = await session.scalar(offering_query.with_for_update() if apply else offering_query)
    if not offering:
        raise ValueError("Published VPN catalog offering was not found")
    try:
        await ServiceCatalogRuntimeResolver(session).resolve_selection(
            offering_full_code=VPN_OFFERING_CODE, actor_role="requester",
        )
    except ServiceCatalogResolutionError as exc:
        raise ValueError("VPN catalog service or offering is not public") from exc
    entries = (await published_catalog_entries(session)).get(VPN_OFFERING_CODE, [])
    matches = [
        entry for entry in entries
        if entry["entry_point_key"] == VPN_ENTRY_POINT_KEY and entry["version_id"] == version.id
    ]
    if len(matches) != 1:
        raise ValueError("Published VPN scenario has no enabled public 'vpn' entrance")
    if offering.diagnostic_policy_code not in (None, VPN_PLAYBOOK_KEY):
        raise ValueError("VPN catalog offering already has a different diagnostic policy")

    normalized = vpn_route_playbook()
    playbook = await session.scalar(select(Playbook).where(Playbook.key == VPN_PLAYBOOK_KEY))
    if playbook and (playbook.archived or playbook.owner != normalized["playbook"]["owner"]):
        raise ValueError("The prepared VPN playbook key is already in use")
    playbook_version = None
    if playbook:
        playbook_version = await session.scalar(select(PlaybookVersion).where(
            PlaybookVersion.playbook_id == playbook.id, PlaybookVersion.version == VPN_WORKFLOW_VERSION,
        ))
    if playbook_version:
        persisted = await PlaybookRepo(session).get_version_with_steps(playbook_version.id)
        if (
            playbook_version.status != "published"
            or playbook_version.manifest_json != normalized["manifest"]
            or persisted is None
            or not matches_vpn_playbook_steps(persisted[1])
        ):
            raise ValueError("Published VPN playbook version differs from the prepared definition")

    policy_config = vpn_diagnostic_policy()
    policies = list((await session.scalars(select(DiagnosticPolicy).where(
        DiagnosticPolicy.code == VPN_PLAYBOOK_KEY,
    ))).all())
    if policies and (len(policies) != 1 or any(
        not policy.is_active or not policy.published_at or policy.version != VPN_WORKFLOW_VERSION
        or policy.scope_level != "offering" or policy.scope_ref != VPN_OFFERING_CODE
        or policy.config_json != policy_config
        for policy in policies
    )):
        raise ValueError("The prepared VPN diagnostic policy key is already in use")

    actions = []
    if playbook_version is None:
        actions.append("publish_playbook")
    if not policies:
        actions.append("publish_diagnostic_policy")
    if offering.diagnostic_policy_code is None:
        actions.append("attach_diagnostic_policy")
    if apply:
        now = datetime.now(timezone.utc)
        if "publish_playbook" in actions:
            if playbook is None:
                playbook = Playbook(**normalized["playbook"])
                session.add(playbook)
                await session.flush()
            playbook_version = PlaybookVersion(
                playbook_id=playbook.id, version=VPN_WORKFLOW_VERSION, manifest_json=normalized["manifest"],
                status="published", published_at=now,
            )
            session.add(playbook_version)
            await session.flush()
            session.add_all(PlaybookStep(playbook_version_id=playbook_version.id, **step) for step in normalized["steps"])
        if "publish_diagnostic_policy" in actions:
            await HelpdeskPolicyRepo(session).publish_policy(
                kind="diagnostic", code=VPN_PLAYBOOK_KEY, title=VPN_TITLE, config=policy_config,
                scope_level="offering", scope_ref=VPN_OFFERING_CODE, requested_version=VPN_WORKFLOW_VERSION,
                actor_id=ACTOR, actor_role="admin",
            )
        if "attach_diagnostic_policy" in actions:
            before = serialize_offering(offering, service_code=scenario.service_code)
            offering.diagnostic_policy_code = VPN_PLAYBOOK_KEY
            offering.updated_at = now
            offering.updated_by = ACTOR
            await ServiceCatalogRepo(session).append_audit(
                object_type="offering", object_code=VPN_OFFERING_CODE, action="diagnostic_policy_attached",
                actor_id=ACTOR, actor_role="admin", before=before,
                after=serialize_offering(offering, service_code=scenario.service_code),
            )
        await session.flush()
    return {
        "applied": apply, "offering": VPN_OFFERING_CODE, "entrance": VPN_ENTRY_POINT_KEY,
        "scenario_version": version.version, "version": VPN_WORKFLOW_VERSION,
        "policy": VPN_PLAYBOOK_KEY, "actions": actions,
    }


async def _provision_cli_session(session, args):
    if not args.apply:
        await session.execute(text("SET TRANSACTION READ ONLY"))
    database = await session.scalar(text("SELECT current_database()"))
    if args.expected_database is not None and database != args.expected_database:
        raise ValueError(f"Connected database is {database!r}, expected {args.expected_database!r}")
    report = await provision(session, apply=args.apply, expected_scenario_version=args.expected_scenario_version)
    if args.apply:
        await session.commit()
    return {**report, "database": database}


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Commit the reported provisioning changes")
    parser.add_argument("--expected-scenario-version", type=int)
    parser.add_argument("--expected-database", help="Exact current database name to verify before provisioning")
    args = parser.parse_args()
    if args.apply and (not args.expected_database or args.expected_scenario_version is None):
        parser.error("--apply requires --expected-database and --expected-scenario-version")
    await init_db()
    try:
        async with get_session() as session:
            report = await _provision_cli_session(session, args)
    finally:
        await shutdown_db()
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
