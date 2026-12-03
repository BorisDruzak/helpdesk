"""Ticket lifecycle persists across diagnostic source failures."""

from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

import config
from app.db.models import DiagnosticEvidence, Playbook, PlaybookRun, PlaybookStep, PlaybookVersion, Ticket, TicketQueueMember, UiUser
from app.db.request_scenario_models import RequestStudioScenario, RequestStudioScenarioVersion
from app.services.playbook_engine import start_first_step_for_run
from diagnostics.providers import catalog_diagnostics
from playbooks.catalog_diagnostics import _PROFILES, catalog_diagnostic_playbook
from tests.test_request_scenario_submit_api import BASE, OWNER, setup


pytestmark = [pytest.mark.db_cleanup("full"), pytest.mark.light_app]
OPERATOR = {"Authorization": "Bearer test-ui-admin-token"}


@pytest.mark.asyncio
@pytest.mark.parametrize(("endpoint_fails", "vpn_fails"), [(True, False), (False, True), (True, True), (False, False)])
async def test_source_failure_keeps_create_message_and_status_usable(
    test_client_light, test_engine, monkeypatch, endpoint_fails, vpn_fails,
):
    definition = await setup(test_engine)
    offering = definition["offering_full_code"]
    monkeypatch.setitem(_PROFILES, offering, {"web": [["WEB"], "gos"]})
    monkeypatch.setattr(config, "REQUEST_SCENARIO_DIAGNOSTICS_ENABLED", True)
    monkeypatch.setattr(config, "PLAYBOOK_SCHEDULER_ENABLED", True)
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    monkeypatch.setattr(catalog_diagnostics, "get_session_maker", lambda: sessions)
    endpoint = AsyncMock(side_effect=TimeoutError) if endpoint_fails else AsyncMock(return_value=("queued", "Wait for agent"))
    vpn = AsyncMock(side_effect=PermissionError) if vpn_fails else AsyncMock(return_value=("warning", "Registered monitor requires attention"))
    monkeypatch.setattr(catalog_diagnostics, "_queue_endpoint", endpoint)
    monkeypatch.setattr(catalog_diagnostics, "read_ui_vpn_monitor", vpn)
    async with sessions() as session, session.begin():
        stored = await session.scalar(select(RequestStudioScenarioVersion).where(
            RequestStudioScenarioVersion.offering_full_code == offering,
        ))
        definition_v2 = {**stored.definition, "entry_points": [{
            "key": "web", "title": "Website unavailable", "target_block_id": "questions",
        }]}
        stored.state = "retired"
        replacement = RequestStudioScenarioVersion(
            scenario_id=stored.scenario_id, offering_full_code=offering, version=2, schema_version=1,
            definition=definition_v2, content_hash="b" * 64, source_snapshot={}, published_by="test",
        )
        session.add(replacement)
        await session.flush()
        (await session.get(RequestStudioScenario, stored.scenario_id)).published_version_id = replacement.id
        expected = catalog_diagnostic_playbook()
        book = Playbook(**expected["playbook"])
        session.add(book)
        await session.flush()
        version = PlaybookVersion(playbook_id=book.id, version="1.0.0", status="published", manifest_json=expected["manifest"])
        session.add(version)
        await session.flush()
        session.add_all(PlaybookStep(playbook_version_id=version.id, **step) for step in expected["steps"])

    response = await test_client_light.post(BASE, headers=OWNER, json={"offering_full_code": offering, "entry_point_key": "web"})
    assert response.status == 200, await response.text()
    identifier = (await response.json())["data"]["id"]
    url = f"{BASE}/{identifier}"
    response = await test_client_light.post(url + "/answer", headers=OWNER, json={
        "expected_block_id": "questions", "revision": 1, "answers": {"summary": "Website unavailable"},
    })
    assert response.status == 200, await response.text()
    response = await test_client_light.post(url + "/advance", headers=OWNER, json={"expected_block_id": "review", "revision": 2})
    assert response.status == 200, await response.text()
    response = await test_client_light.post(url + "/submit", headers=OWNER, json={"revision": 3, "confirm": True})
    assert response.status == 200, await response.text()
    data = (await response.json())["data"]
    ticket_id = data["linked_ticket_id"]
    endpoint.assert_not_awaited()
    vpn.assert_not_awaited()
    again = await test_client_light.post(url + "/submit", headers=OWNER, json={"revision": 3, "confirm": True})
    assert again.status == 200
    assert (await again.json())["data"]["linked_ticket_id"] == ticket_id

    async with sessions() as session, session.begin():
        ticket = await session.get(Ticket, ticket_id)
        assert ticket.custom_fields["request_scenario"]["reported_context"]["key"] == "web"
        if await session.get(UiUser, "admin-test") is None:
            session.add(UiUser(user_login="admin-test", password_hash="test-only-unusable",
                               actor_role="admin", is_active=True))
        session.add(TicketQueueMember(queue_id=ticket.queue_id, actor_id="admin-test", role_in_queue="operator"))
        runs = list((await session.scalars(select(PlaybookRun).where(
            PlaybookRun.idempotency_key == f"ticket:{ticket_id}:scenario-diagnostics",
        ))).all())
        assert len(runs) == 1 and runs[0].status == "pending"
        await start_first_step_for_run(session, test_client_light.server.app["state"], runs[0].id)
    endpoint.assert_awaited_once()
    vpn.assert_awaited_once()
    async with sessions() as session:
        evidence = await session.scalar(select(DiagnosticEvidence).where(
            DiagnosticEvidence.ticket_id == ticket_id, DiagnosticEvidence.kind == "catalog.diagnostics",
        ))
        assert evidence is not None
        checks = evidence.normalized_payload["result"]["output"]
        assert checks["endpoint"]["status"] == ("unavailable" if endpoint_fails else "queued")
        assert checks["ui_vpn"]["status"] == ("unavailable" if vpn_fails else "warning")

    support_url = f"/api/web/support/tickets/{ticket_id}"
    assert (await test_client_light.get(support_url, headers=OPERATOR)).status == 200
    response = await test_client_light.get(support_url + "/diagnostics/evidence", headers=OPERATOR)
    assert response.status == 200, await response.text()
    item, = [row for row in (await response.json())["evidence"] if row["kind"] == "catalog.diagnostics"]
    assert item["status"] == "warning"
    if not vpn_fails:
        assert "Registered monitor requires attention" in item["summary"]
    response = await test_client_light.post(f"/api/web/requester/tickets/{ticket_id}/message", headers=OWNER,
                                            json={"text": "The issue persists"})
    assert response.status in {200, 201}, await response.text()
    response = await test_client_light.post(f"/api/web/support/tickets/{ticket_id}/status", headers=OPERATOR,
                                            json={"to_status": "in_progress"})
    assert response.status == 200, await response.text()
