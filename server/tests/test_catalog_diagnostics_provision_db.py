from uuid import uuid4

import pytest
from sqlalchemy import select, text

import config
from app.db.models import HelpdeskService
from playbooks.catalog_diagnostics import NEW_SERVICE_ENTRIES
from scripts import helpdesk_monitored_services as monitored
from scripts.helpdesk_phase1_catalog import publish_phase1
from scripts.provision_catalog_diagnostics import provision_playbook
from tests.test_helpdesk_phase1_catalog_db import AUTH, counts, seed_catalog


pytestmark = pytest.mark.db_cleanup("full")


@pytest.mark.asyncio
async def test_selected_catalog_target_plans_and_publishes_atomically(test_engine, monkeypatch):
    factory = await seed_catalog(test_engine)
    phase_one = await publish_phase1(factory, AUTH, isolated_test=True)
    await publish_phase1(factory, AUTH, apply=True, expected_fingerprint=phase_one["fingerprint"], isolated_test=True)
    async with factory() as session, session.begin():
        database = await session.scalar(text("SELECT current_database()"))
        assert database.startswith("pc_support_test_") and "template" not in database
        general = await session.scalar(select(HelpdeskService).where(HelpdeskService.code == "other"))
        defaults = {"studio_default_template": general.metadata_json["studio_default_template"]}
        for code in sorted({spec[1] for spec in NEW_SERVICE_ENTRIES}):
            service = await session.scalar(select(HelpdeskService).where(HelpdeskService.code == code))
            if service is None:
                service = HelpdeskService(service_id=str(uuid4()), code=code, name=code, public_title=code,
                                          lifecycle_status="published", visibility="public")
                session.add(service)
            service.metadata_json = {**(service.metadata_json or {}), **defaults}
    monkeypatch.setattr(monitored, "PRODUCTION_DATABASES", frozenset({database}))
    monkeypatch.setattr(config, "APP_ENV", "prod")
    before = await counts(factory)

    plan = await monitored.publish_monitored_services(factory, AUTH, expected_database=database)
    assert plan["applied"] is False
    assert len(plan["services"]) == 5
    assert sum(len(service["entries"]) for service in plan["services"]) == 11
    assert await counts(factory) == before
    with pytest.raises(ValueError, match="Catalogue changed"):
        await monitored.publish_monitored_services(
            factory, AUTH, apply=True, expected_fingerprint="stale", expected_database=database,
        )
    assert await counts(factory) == before

    outcome = await monitored.publish_monitored_services(
        factory, AUTH, apply=True, expected_fingerprint=plan["fingerprint"], expected_database=database,
    )
    assert outcome["applied"] is True and len(outcome["scenarios"]) == 5
    after = await counts(factory)
    assert after[:2] == [value + 5 for value in before[:2]]
    assert after[-1] == before[-1]
    fresh_plan = await monitored.publish_monitored_services(factory, AUTH, expected_database=database)
    await monitored.publish_monitored_services(
        factory, AUTH, apply=True, expected_fingerprint=fresh_plan["fingerprint"], expected_database=database,
    )
    assert await counts(factory) == after

    async with factory() as session, session.begin():
        assert (await provision_playbook(session, apply=True, expected_database=database))["changed"] is True
    async with factory() as session, session.begin():
        assert (await provision_playbook(session, apply=True, expected_database=database))["changed"] is False
