"""Isolated acceptance of published Studio schema versions through chat."""
from hashlib import sha256
from itertools import count
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import Artifact, Ticket, TicketApproval, UiUser
from app.db.request_scenario_models import RequestStudioAsset, RequestStudioScenario, RequestStudioSession, RequestStudioScenarioVersion
from tests.test_request_scenario_admin_api import ADMIN, BASE
from tests.test_request_scenario_submit_api import setup
from tests.test_request_scenario_v3_processing_api import configured
from tickets.request_scenario_assets import asset_metadata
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

    assert "Введите название нужной категории" in (await chat("/new")).text
    result = await chat("Printer")
    topic = next(button["callbackData"] for row in result.keyboard for button in row if button["text"] == "Printer")
    assert "Summary" in (await chat(callback=topic)).text
    affected = await chat("Printer cannot print")
    assert "Summary → Printer cannot print" in affected.text
    assert "Affected" in affected.text
    choice = affected.keyboard[0 if scope == "team" else 1][0]
    next_step = await chat(callback=choice["callbackData"])
    assert f"Affected → {choice['text']}" in next_step.text
    assert "Continuity" in next_step.text
    await chat("1")
    assert "Printer cannot print" in (await chat("/next")).text
    confirmation = await chat("/next")
    sent = await chat(callback=confirmation.keyboard[0][0]["callbackData"])
    assert "отправлено" in sent.text
    assert "Summary → Printer cannot print" in sent.text and f"Affected → {choice['text']}" in sent.text
    opened = await chat(callback=sent.keyboard[0][0]["callbackData"])
    assert "Summary: Printer cannot print\nAffected: " in opened.text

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


@pytest.mark.parametrize("schema_version", [1, 2])
async def test_legacy_studio_materials_and_submission(test_engine, tmp_path, monkeypatch, schema_version):
    monkeypatch.setenv("HELPDESK_VK_TEAMS_ENABLED", "1")
    monkeypatch.setattr("vk_teams.scenario_files.UPLOAD_DIR", tmp_path)
    definition = await setup(test_engine)
    definition["schema_version"] = schema_version
    if schema_version == 2:
        definition["entry_points"] = [{"key": "printer", "title": "Printer", "target_block_id": "questions"}]
    form = definition["blocks"][0]
    form["fields"].append({"key": "details", "type": "text", "label": "Details",
                           "visible_when": {"op": "eq", "source": "answer", "field": "summary", "value": "other"}})
    form["transitions"] = [{"to": "instruction"}]
    instruction = {"id": "instruction", "kind": "instruction", "title": "Check power",
                   "content": {"format": "plain", "body": "Check the power cable"}, "transitions": [{"to": "review"}]}
    definition["blocks"].append(instruction)
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    actor = PrivateChat("vk-materials", "dm-materials")
    other = PrivateChat("vk-other-materials", "dm-other-materials")
    settings = VkTeamsSettings("123", "https://helpdesk.example.test", "test-value")
    async with sessions.begin() as session:
        version = await session.scalar(select(RequestStudioScenarioVersion).where(
            RequestStudioScenarioVersion.offering_full_code == definition["offering_full_code"],
        ))
        refs = []
        for name in ("summary.txt", "hidden.txt", "instruction.txt"):
            data = name.encode()
            (tmp_path / name).write_bytes(data)
            asset = RequestStudioAsset(scenario_id=version.scenario_id, owner_actor_id="author",
                                       name=name, storage_path=name, mime_type="text/plain",
                                       size_bytes=len(data), sha256=sha256(data).hexdigest())
            session.add(asset)
            await session.flush()
            refs.append(asset_metadata(asset))
        form["fields"][0]["help_attachments"] = [refs[0]]
        form["fields"][1]["help_attachments"] = [refs[1]]
        instruction["content"]["attachments"] = [refs[2]]
        version.state = "retired"
        await session.flush()
        replacement = RequestStudioScenarioVersion(
            scenario_id=version.scenario_id, offering_full_code=definition["offering_full_code"], version=2,
            schema_version=schema_version, definition=definition, content_hash="b" * 64, source_snapshot={}, published_by="test",
        )
        session.add(replacement)
        await session.flush()
        scenario = await session.get(RequestStudioScenario, version.scenario_id)
        scenario.published_version_id = replacement.id
        for chat_actor in (actor, other):
            session.add(UiUser(user_login=chat_actor.vk_user_id, actor_role="user", password_hash="unused"))
            await session.flush()
            assert await VkTeamsAccounts(session, settings.bot_id).link_account(chat_actor, chat_actor.vk_user_id)

    events = count(1)

    screenshot = bytes.fromhex("89504e470d0a1a0a")
    api = AsyncMock()

    async def download(file_id, path, *, limit):
        assert file_id == "context-screenshot" and limit >= len(screenshot)
        path.write_bytes(screenshot)
        return "request-screenshot.png", len(screenshot), sha256(screenshot).hexdigest()

    api.download_file.side_effect = download

    async def chat(text=None, *, callback=None, from_actor=actor, files=()):
        async with sessions.begin() as session:
            event = VkTeamsEvent(next(events), from_actor, text=text, callback_data=callback, files=files)
            return await conversation_reply(event, session, settings, None, [], api)

    def button(prompt, label):
        return next(item["callbackData"] for row in prompt.keyboard or [] for item in row if item["text"] == label)

    await chat("/new")
    question = await chat(callback=button(await chat("Printer"), "Printer"))
    materials = button(question, "Получить материалы")
    assert not question.files and "https://" not in question.text
    assert not (await chat(callback=materials, from_actor=other)).files
    delivery = await chat(callback=materials)
    assert [(item.name, item.path.read_bytes()) for item in delivery.files] == [("summary.txt", b"summary.txt")]
    assert not (await chat(callback=materials)).files
    with_file = await chat(files=("context-screenshot",))
    assert "Прикреплён файл request-screenshot.png" in with_file.text
    assert button(with_file, "Отменить создание")

    await chat("Printer lost power")
    instruction = await chat("/next")
    assert "Check the power cable" in instruction.text
    delivery = await chat(callback=button(instruction, "Получить материалы"))
    assert [item.name for item in delivery.files] == ["instruction.txt"]
    (tmp_path / "instruction.txt").write_bytes(b"invalid length")
    failed = await chat(callback=button(delivery, "Получить материалы"))
    assert "недоступны" in failed.text and not failed.files
    assert "Printer lost power" in (await chat("/next")).text
    confirmation = await chat("/next")
    assert "отправлено" in (await chat(callback=button(confirmation, "Отправить обращение"))).text
    async with sessions() as session:
        ticket = await session.scalar(select(Ticket).where(Ticket.requester_id == actor.vk_user_id))
        assert ticket and "Printer lost power" in ticket.description
        saved = await session.scalar(select(Artifact).where(Artifact.ticket_id == ticket.ticket_id,
                                                           Artifact.original_name == "request-screenshot.png"))
        assert saved.kind == "screenshot" and (tmp_path / saved.storage_path).read_bytes() == screenshot
