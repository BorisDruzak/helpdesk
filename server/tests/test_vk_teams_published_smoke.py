"""Isolated acceptance of published v3 maps and their v4 upgrades through chat."""
from itertools import count

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import Ticket, TicketApproval, UiUser
from app.db.request_scenario_models import RequestStudioSession, RequestStudioScenarioVersion
from tests.test_request_scenario_admin_api import ADMIN, BASE
from tests.test_request_scenario_v3_processing_api import configured
from vk_teams.accounts import VkTeamsAccounts
from vk_teams.api import VkTeamsEvent
from vk_teams.config import VkTeamsSettings
from vk_teams.conversation import conversation_reply
from vk_teams.identity import PrivateChat


pytestmark = [pytest.mark.db_cleanup("full"), pytest.mark.light_app]


@pytest.mark.parametrize(("version", "scope", "minutes"), [(3, "team", 120), (4, "single", 300)])
async def test_published_map_creates_ticket_with_studio_processing(test_client_light, test_engine, monkeypatch, version, scope, minutes):
    monkeypatch.setenv("HELPDESK_VK_TEAMS_ENABLED", "1")
    identifier, definition, queue_id, _ = await configured(test_engine, draft_offering=True)
    url = BASE + "/scenarios/" + identifier
    saved = await test_client_light.put(url + "/draft", headers=ADMIN, json={"revision": 1, "definition": definition})
    assert saved.status == 200, await saved.text()
    revision = 2
    if version == 4:
        upgraded = await test_client_light.post(url + "/upgrade-v4", headers=ADMIN, json={"revision": revision})
        assert upgraded.status == 200, await upgraded.text()
        revision += 1
    response = await test_client_light.post(url + "/publish-preview", headers=ADMIN, json={"revision": revision})
    assert response.status == 200, await response.text()
    preview = (await response.json())["data"]
    assert preview["readiness"]["can_publish"], preview["readiness"]
    published = await test_client_light.post(url + "/publish", headers=ADMIN, json={
        "revision": revision, "confirm": True, "confirmation_token": preview["confirmation_token"],
    })
    assert published.status == 200, await published.text()

    actor = PrivateChat("vk-accept", "dm-accept")
    settings = VkTeamsSettings("123", "https://helpdesk.example.test", "test-value")
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    async with sessions.begin() as session:
        session.add(UiUser(user_login="vk-accept", actor_role="user", password_hash="unused"))
        await session.flush()
        assert await VkTeamsAccounts(session, settings.bot_id).link_account(actor, "vk-accept")

    events = count(1)

    async def chat(text=None, *, callback=None):
        async with sessions.begin() as session:
            event = VkTeamsEvent(next(events), actor, text=text, callback_data=callback)
            return await conversation_reply(event, session, settings, None, [])

    assert "Введите тему" in (await chat("/new")).text
    result = await chat("Printer")
    topic = next(button["callbackData"] for row in result.keyboard for button in row if button["text"] == "Printer")
    assert "Summary" in (await chat(callback=topic)).text
    assert "Affected" in (await chat("Printer cannot print")).text
    assert "Continuity" in (await chat("1" if scope == "team" else "2")).text
    await chat("1")
    assert "Printer cannot print" in (await chat("/next")).text
    confirmation = await chat("/next")
    assert "отправлено" in (await chat(callback=confirmation.keyboard[0][0]["callbackData"])).text

    async with sessions() as session:
        ticket = await session.scalar(select(Ticket).where(Ticket.requester_id == "vk-accept"))
        assert ticket.queue_id == queue_id
        assert ticket.resolution_due_at is not None
        assert ticket.custom_fields["request_template"]["sla_policy"]["targets"]["resolution"]["P2"] == minutes
        approval = await session.scalar(select(TicketApproval).where(TicketApproval.ticket_id == ticket.ticket_id))
        assert (approval is not None) is (scope == "team")
        workflow = await session.scalar(select(RequestStudioSession).where(RequestStudioSession.linked_ticket_id == ticket.ticket_id))
        saved_version = await session.get(RequestStudioScenarioVersion, workflow.version_id)
        assert saved_version.schema_version == version
