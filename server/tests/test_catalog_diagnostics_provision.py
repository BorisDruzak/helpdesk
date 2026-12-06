from unittest.mock import AsyncMock

import pytest

import config
from scripts.provision_catalog_diagnostics import provision_playbook


pytestmark = pytest.mark.no_db


@pytest.mark.asyncio
@pytest.mark.parametrize(("environment", "database", "expected"), [
    ("prod", "helpdesk", "helpdesk"),
    ("prod", "helpdesk_clean_20261113", "helpdesk_clean_20261113"),
    ("pilot", "helpdesk_staging_db", "helpdesk_staging_db"),
])
async def test_provision_plan_is_read_only_on_the_selected_database(monkeypatch, environment, database, expected):
    monkeypatch.setattr(config, "APP_ENV", environment)
    session = AsyncMock()
    session.scalar.side_effect = [database, None]
    result = await provision_playbook(session, apply=False, expected_database=expected)
    assert str(session.execute.await_args.args[0]) == "SET TRANSACTION READ ONLY"
    assert result["published"] is False
    session.add.assert_not_called()
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(("environment", "database", "expected"), [
    ("prod", "helpdesk", "helpdesk_staging_db"),
    ("prod", "helpdesk_staging_db", "helpdesk"),
    ("dev", "helpdesk", "helpdesk"),
    ("pilot", "helpdesk_clean_20261113", "helpdesk_clean_20261113"),
    ("prod", "helpdesk_clean_20261113", "helpdesk"),
    ("prod", "helpdesk", "helpdesk_clean_20261113"),
    ("prod", "other", "other"),
])
async def test_provision_rejects_an_unapproved_target_before_locks_or_writes(monkeypatch, environment, database, expected):
    monkeypatch.setattr(config, "APP_ENV", environment)
    session = AsyncMock()
    session.scalar.return_value = database
    with pytest.raises(ValueError):
        await provision_playbook(session, apply=True, expected_database=expected)
    session.execute.assert_not_awaited()
    session.add.assert_not_called()
