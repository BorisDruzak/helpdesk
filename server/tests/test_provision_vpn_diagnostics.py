from copy import deepcopy
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4
import sys

import pytest

from scripts import provision_vpn_diagnostics as provisioning


pytestmark = pytest.mark.db_cleanup("full")


@pytest.fixture
def published_entrance():
    scenario = SimpleNamespace(id="network-map", published_version_id="version-ref", service_code="network")
    version = SimpleNamespace(
        id=scenario.published_version_id, scenario_id=scenario.id, state="published", version=4,
        definition={"entry_points": [{"key": "vpn", "enabled": True, "visibility": "public"}]},
    )
    return scenario, version


@pytest.mark.no_db
def test_provisioning_fails_closed_for_wrong_version_or_conflicting_policy(published_entrance):
    scenario, version = published_entrance
    with pytest.raises(ValueError, match="expected 5"):
        provisioning._validate_published_version(scenario, version, 5)
    version.definition["process_binding"] = {"policy_refs": {"diagnostic": "different-policy"}}
    with pytest.raises(ValueError, match="another diagnostic policy"):
        provisioning._validate_published_version(scenario, version, 4)


@pytest.mark.no_db
@pytest.mark.asyncio
@pytest.mark.parametrize("flags", [[], ["--expected-database", "staging-db"], ["--expected-scenario-version", "4"]])
async def test_cli_requires_explicit_database_and_version_before_connecting_for_apply(monkeypatch, flags):
    connect = AsyncMock()
    monkeypatch.setattr(sys, "argv", ["provision_vpn_diagnostics", "--apply", *flags])
    monkeypatch.setattr(provisioning, "init_db", connect)
    with pytest.raises(SystemExit) as exc:
        await provisioning.main()
    assert exc.value.code == 2
    connect.assert_not_awaited()


@pytest.mark.no_db
@pytest.mark.asyncio
async def test_direct_apply_requires_scenario_version_before_any_query():
    session = SimpleNamespace(scalar=AsyncMock())
    with pytest.raises(ValueError, match="expected scenario version"):
        await provisioning.provision(session, apply=True)
    session.scalar.assert_not_awaited()


@pytest.mark.no_db
@pytest.mark.asyncio
async def test_cli_dry_run_uses_read_only_transaction_and_verifies_actual_database(monkeypatch):
    provision = AsyncMock()
    monkeypatch.setattr(provisioning, "provision", provision)
    session = SimpleNamespace(execute=AsyncMock(), scalar=AsyncMock(return_value="actual-db"), commit=AsyncMock())
    with pytest.raises(ValueError, match="Connected database is 'actual-db'"):
        await provisioning._provision_cli_session(session, SimpleNamespace(
            apply=False, expected_database="staging-db", expected_scenario_version=4,
        ))
    assert str(session.execute.await_args.args[0]) == "SET TRANSACTION READ ONLY"
    assert str(session.scalar.await_args.args[0]) == "SELECT current_database()"
    provision.assert_not_awaited()
    session.commit.assert_not_awaited()


@pytest.mark.no_db
@pytest.mark.asyncio
async def test_provisioning_dry_run_and_replay_leave_existing_rows_untouched(published_entrance, monkeypatch):
    scenario, version = published_entrance
    offering = SimpleNamespace(lifecycle_status="published", visibility="public", diagnostic_policy_code=None)
    no_policies = SimpleNamespace(all=lambda: [])
    session = SimpleNamespace(
        get=AsyncMock(return_value=version), scalar=AsyncMock(side_effect=[scenario, offering, None]),
        scalars=AsyncMock(return_value=no_policies), add=Mock(), add_all=Mock(), flush=AsyncMock(),
    )
    select_public_offering = AsyncMock()
    monkeypatch.setattr(provisioning, "ServiceCatalogRuntimeResolver", lambda _session: SimpleNamespace(
        resolve_selection=select_public_offering,
    ))
    monkeypatch.setattr(provisioning, "published_catalog_entries", AsyncMock(return_value={
        provisioning.VPN_OFFERING_CODE: [{"entry_point_key": "vpn", "version_id": version.id}],
    }))
    forecast = await provisioning.provision(session, apply=False, expected_scenario_version=4)
    assert forecast["actions"] == ["publish_playbook", "publish_diagnostic_policy", "attach_diagnostic_policy"]
    assert offering.diagnostic_policy_code is None
    session.add.assert_not_called()
    session.flush.assert_not_awaited()
    select_public_offering.assert_awaited_once_with(offering_full_code=provisioning.VPN_OFFERING_CODE, actor_role="requester")

    offering.diagnostic_policy_code = provisioning.VPN_PLAYBOOK_KEY
    prepared = provisioning.vpn_route_playbook()
    prepared_manifest = deepcopy(prepared["manifest"])
    playbook = SimpleNamespace(id=1, archived=False, owner="helpdesk")
    stored_version = SimpleNamespace(id=2, status="published", manifest_json=prepared_manifest)
    stored_step = SimpleNamespace(**prepared["steps"][0])
    stored_policy = SimpleNamespace(
        is_active=True, published_at=datetime.now(timezone.utc), version=provisioning.VPN_WORKFLOW_VERSION,
        scope_level="offering", scope_ref=provisioning.VPN_OFFERING_CODE,
        config_json=provisioning.vpn_diagnostic_policy(),
    )
    monkeypatch.setattr(provisioning, "PlaybookRepo", lambda _session: SimpleNamespace(
        get_version_with_steps=AsyncMock(return_value=(stored_version, [stored_step])),
    ))
    session.scalar.side_effect = [scenario, offering, playbook, stored_version]
    session.scalars.return_value = SimpleNamespace(all=lambda: [stored_policy])
    replay = await provisioning.provision(session, apply=True, expected_scenario_version=4)
    assert replay["actions"] == []
    session.add.assert_not_called()
    session.add_all.assert_not_called()


@pytest.mark.asyncio
async def test_provisioned_vpn_policy_schedules_and_persists_route_without_a_device(test_engine, monkeypatch):
    from sqlalchemy import select, text
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.db.models import DiagnosticEvidence, PlaybookRun, Ticket
    from app.db.request_scenario_models import RequestStudioCategory, RequestStudioScenario, RequestStudioScenarioVersion
    from app.repos.service_catalog_repo import ServiceCatalogRepo
    from app.services.playbook_engine import start_first_step_for_run
    from diagnostics import readiness
    from diagnostics.providers import server_connector
    from playbooks.form_triggers import start_ticket_created_playbooks
    from tests.test_request_scenario_entries import entries_graph
    from tickets.helpdesk_policy_runtime import apply_effective_registry_policies
    from tickets.service_catalog_runtime import ServiceCatalogRuntimeResolver
    from web_api.dto.request_scenario import ScenarioDefinition

    monkeypatch.setattr(readiness, "route_configuration", lambda: (object(), None))
    connector = AsyncMock(return_value={
        "status": "success", "route_status": "route_found", "summary": "Safe route outcome",
        "evidence_preview": {"summary": "Safe route outcome"},
    })
    monkeypatch.setattr(server_connector, "run_route_check", connector)
    ticket_id, scenario_id, version_id = (str(uuid4()) for _ in range(3))
    scenario_ancestor_id, scenario_category_id, entry_ancestor_id, entry_category_id = (str(uuid4()) for _ in range(4))
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)

    async with sessions() as session:
        catalog = ServiceCatalogRepo(session)
        actor = {"actor_id": "test", "actor_role": "admin"}
        service_code, offering_code = provisioning.VPN_OFFERING_CODE.split(".", 1)
        await catalog.upsert_service_draft({"code": service_code, "public_title": "Network", "visibility": "public"}, **actor)
        await catalog.publish_service(service_code, **actor)
        await catalog.upsert_offering_draft({
            "service_code": service_code, "code": offering_code, "public_title": "Network map",
            "request_template_key": "network_map_test", "visibility": "public",
        }, **actor)
        await catalog.publish_offering(provisioning.VPN_OFFERING_CODE, **actor)
        for id_, parent, slug in (
            (scenario_ancestor_id, None, "scenario-root"), (scenario_category_id, scenario_ancestor_id, "scenario-leaf"),
            (entry_ancestor_id, None, "entry-root"), (entry_category_id, entry_ancestor_id, "entry-leaf"),
        ):
            session.add(RequestStudioCategory(
                id=id_, parent_id=parent, service_code=service_code, slug=slug, title=slug,
                lifecycle_status="published", visibility="public",
            ))
        await session.flush()
        session.add(RequestStudioScenario(
            id=scenario_id, scenario_key="test_vpn_map", service_code=service_code,
            offering_full_code=provisioning.VPN_OFFERING_CODE, title="Network map", enabled=True, category_id=scenario_category_id,
        ))
        await session.flush()
        definition = entries_graph()
        definition.update(
            scenario_key="test_vpn_map", service_code=service_code, offering_full_code=provisioning.VPN_OFFERING_CODE,
            category_id=scenario_category_id, process_binding={"request_template_key": "network_map_test"},
        )
        definition["entry_points"][0].update(key="vpn", category_id=entry_category_id)
        definition = ScenarioDefinition.model_validate(definition).model_dump(mode="json")
        session.add(RequestStudioScenarioVersion(
            id=version_id, scenario_id=scenario_id, offering_full_code=provisioning.VPN_OFFERING_CODE,
            version=4, schema_version=definition["schema_version"], definition=definition,
            content_hash="a" * 64, source_snapshot={}, published_by="test",
        ))
        (await session.get(RequestStudioScenario, scenario_id)).published_version_id = version_id
        await session.flush()
        await session.commit()

    for ancestor_id, message in (
        (None, "service or offering is not public"),
        (scenario_ancestor_id, "no enabled public 'vpn' entrance"),
        (entry_ancestor_id, "no enabled public 'vpn' entrance"),
    ):
        async with sessions() as session:
            target = (
                await ServiceCatalogRepo(session).get_service_row_by_code(service_code)
                if ancestor_id is None else await session.get(RequestStudioCategory, ancestor_id)
            )
            target.visibility = "internal"
            await session.flush()
            with pytest.raises(ValueError, match=message):
                await provisioning.provision(session, apply=True, expected_scenario_version=4)
            await session.rollback()

    async with sessions() as session:
        cli = SimpleNamespace(apply=False, expected_database=test_engine.url.database, expected_scenario_version=4)
        plan = await provisioning._provision_cli_session(session, cli)
        assert await session.scalar(text("SHOW transaction_read_only")) == "on"
        assert plan["actions"] == ["publish_playbook", "publish_diagnostic_policy", "attach_diagnostic_policy"]

    async with sessions() as session:
        cli.apply = True
        applied = await provisioning._provision_cli_session(session, cli)
        assert applied["actions"] == ["publish_playbook", "publish_diagnostic_policy", "attach_diagnostic_policy"]

    async with sessions() as session:
        replay = await provisioning.provision(session, apply=True, expected_scenario_version=4)
        assert replay["actions"] == []
        resolver = ServiceCatalogRuntimeResolver(session)
        selection = await resolver.resolve_selection(offering_full_code=provisioning.VPN_OFFERING_CODE)
        validated = await resolver.apply_to_validated_submission({"template_context": {}}, selection)
        validated = await apply_effective_registry_policies(session, validated)
        assert validated["template_context"]["diagnostic_policy"]["id"] == provisioning.VPN_PLAYBOOK_KEY
        fields = {
            "request_template": validated["template_context"],
            "request_scenario": {
                "session_id": str(uuid4()), "version_id": version_id, "reported_context": {"key": "vpn"},
            },
        }
        ticket = Ticket(
            ticket_id=ticket_id, title="VPN incident", description="Could not connect", status="in_progress",
            offering_code=provisioning.VPN_OFFERING_CODE, custom_fields=fields,
        )
        session.add(ticket)
        await session.flush()
        [run_id] = await start_ticket_created_playbooks(session=session, state=object(), ticket=ticket, custom_fields=fields)
        assert (await session.get(PlaybookRun, run_id)).status == "pending"
        connector.assert_not_awaited()
        await session.commit()

    async with sessions() as session:
        await start_first_step_for_run(session, None, run_id)
        await session.commit()
        result = await session.scalar(select(DiagnosticEvidence).where(DiagnosticEvidence.ticket_id == ticket_id))
        assert result.summary == "Safe route outcome"
        assert result.capability_id == "ui_vpn.linux_route"
        assert (await session.get(PlaybookRun, run_id)).status == "success"
        connector.assert_awaited_once_with({})
