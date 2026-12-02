"""Question edits move the active version in the canonical publication transaction."""
from copy import deepcopy

import pytest
from sqlalchemy import func, select, text

from app.db.models import HelpdeskServiceCatalogAudit, RequestStudioPublishToken, Ticket
from app.db.request_scenario_models import RequestStudioDraft, RequestStudioScenario, RequestStudioScenarioVersion
from scripts.helpdesk_catalog_questions import EDITS, FieldEdit, update_catalog_questions
from scripts.helpdesk_phase1_catalog import OTHER_KEY
from tests.test_helpdesk_phase1_catalog_db import AUTH, seed_catalog
from tickets.request_scenario_publication import ScenarioPublicationService

pytestmark = pytest.mark.db_cleanup("full")


async def test_question_publication_preserves_history_and_rolls_back_a_failed_transaction(test_engine, monkeypatch):
    factory = await seed_catalog(test_engine)
    monkeypatch.setitem(EDITS, OTHER_KEY, (
        FieldEdit("general", "free_description", label="Опишите, что произошло"),
        FieldEdit("general", "location", remove=True),
    ))
    async with factory() as session:
        database = await session.scalar(text("SELECT current_database()"))
        assert database.startswith("pc_support_test_") and not database.startswith("pc_support_test_template")
        scenario = await session.scalar(select(RequestStudioScenario).where(RequestStudioScenario.scenario_key == OTHER_KEY))
        identifier, original_id = scenario.id, scenario.published_version_id
        original = deepcopy((await session.get(RequestStudioScenarioVersion, original_id)).definition)

    async def current():
        async with factory() as session:
            row = await session.get(RequestStudioScenario, identifier)
            draft = await session.get(RequestStudioDraft, identifier)
            counts = tuple([
                await session.scalar(select(func.count()).select_from(model))
                for model in (RequestStudioScenarioVersion, RequestStudioPublishToken, HelpdeskServiceCatalogAudit, Ticket)
            ])
            return row.published_version_id, draft.revision, counts

    async def run(**kwargs):
        return (await update_catalog_questions(factory, AUTH, expected_database=database, scenario_key=OTHER_KEY, **kwargs))[0]

    initial = await current()
    plan = await run()
    assert not plan["applied"] and plan["diff"]
    assert await current() == initial

    with pytest.raises(ValueError, match="inputs changed"):
        await run(apply=True, expected_fingerprint="stale")
    assert await current() == initial

    publish = ScenarioPublicationService.publish

    async def fail_after_publish(service, identifier, payload):
        await publish(service, identifier, payload)
        raise RuntimeError("Injected failure after all publication writes")

    with monkeypatch.context() as scoped:
        scoped.setattr(ScenarioPublicationService, "publish", fail_after_publish)
        with pytest.raises(RuntimeError, match="Injected failure"):
            await run(apply=True, expected_fingerprint=plan["fingerprint"])
    assert await current() == initial

    applied = await run(apply=True, expected_fingerprint=plan["fingerprint"])
    assert applied["applied"] and applied["changed"]
    active_id, revision, counts = await current()
    assert active_id == applied["published_version_id"] != original_id
    assert revision == initial[1] + 1
    versions, tokens, audits, tickets = initial[2]
    assert counts == (versions + 1, tokens + 1, audits + 2, tickets)
    async with factory() as session:
        old = await session.get(RequestStudioScenarioVersion, original_id)
        assert old.definition == original and old.state == "retired"
        active = await session.get(RequestStudioScenarioVersion, active_id)
        assert active.definition["entry_points"] == original["entry_points"]
        general = next(block for block in active.definition["blocks"] if block["id"] == "general")
        assert [field["key"] for field in general["fields"]] == [
            "free_description", "contact_phone", "device_name",
        ]

    fresh_plan = await run()
    assert not fresh_plan["diff"]
    assert not (await run(apply=True, expected_fingerprint=fresh_plan["fingerprint"]))["changed"]
    assert await current() == (active_id, revision, counts)
