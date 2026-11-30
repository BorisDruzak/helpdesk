from hashlib import sha256
from itertools import count
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import Artifact, UiUser
from app.repos.artifacts_repo import ArtifactsRepo
from app.repos.ticket_events_repo import TicketEventsRepo
from vk_teams.accounts import VkTeamsAccounts
from vk_teams.api import VkTeamsEvent
from vk_teams.config import VkTeamsSettings
from vk_teams.conversation import conversation_reply
from vk_teams.identity import PrivateChat
from vk_teams.notifications import VkTeamsNotifications
from vk_teams import ticket_files

pytestmark = pytest.mark.db_cleanup("full")
SETTINGS = VkTeamsSettings("123", "https://helpdesk.example.test", "test-value")


async def test_public_ticket_file_is_delivered_and_requester_can_send_a_file(test_engine, tmp_path, monkeypatch):
    monkeypatch.setenv("HELPDESK_VK_TEAMS_ENABLED", "1")
    monkeypatch.setattr(ticket_files, "UPLOAD_DIR", tmp_path)
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    actor = PrivateChat("vk-files", "vk-files-dm")
    foreign = PrivateChat("vk-foreign", "vk-foreign-dm")
    operator_file = b"test support file"
    (tmp_path / "support.txt").write_bytes(operator_file)
    (tmp_path / "private.txt").write_bytes(b"internal only")
    async with sessions.begin() as session:
        session.add_all(UiUser(user_login=login, actor_role="user", password_hash="unused")
                        for login in ("vk-files", "vk-foreign"))
        await session.flush()
        accounts = VkTeamsAccounts(session, SETTINGS.bot_id)
        await accounts.link_account(actor, "vk-files")
        await accounts.link_account(foreign, "vk-foreign")
        repo = TicketEventsRepo(session)
        ticket = await repo.create_ticket(str(uuid4()), None, "My ticket", "Test", status="new", requester_id="vk-files")
        for filename, visibility in (("support.txt", "public"), ("private.txt", "internal")):
            artifact_id = str(uuid4())
            content = (tmp_path / filename).read_bytes()
            await ArtifactsRepo(session).create(
                artifact_id, filename, filename, "text/plain", len(content), sha256(content).hexdigest(),
                None, kind="file", ticket_id=ticket.ticket_id,
            )
            await repo.add_event(
                ticket_id=ticket.ticket_id, device_id=None, agent_seq=None, event_type="chat_message",
                payload={"sender_role": "support", "visibility": visibility, "text": "",
                         "attachment_refs": [artifact_id], "attachments": [{"artifact_id": artifact_id, "name": filename}]},
            )

    api = AsyncMock()
    api.send_text.return_value = "files-screen"
    await VkTeamsNotifications(SETTINGS, sessions).send_due(api, limit=10)
    api.send_text.assert_awaited_once()
    api.send_file.assert_not_awaited()
    outbox_buttons = api.send_text.call_args.kwargs["keyboard"]
    attachment_callback = next(
        button["callbackData"] for row in outbox_buttons for button in row if button["text"] == "Получить вложения"
    )

    events = count(1)
    requester_file = b"test requester file"

    async def download(file_id, path, *, limit):
        assert file_id == "requester-file" and limit >= len(requester_file)
        path.write_bytes(requester_file)
        return "requester.txt", len(requester_file), sha256(requester_file).hexdigest()

    api.download_file.side_effect = download

    async def chat(identity, text=None, files=(), callback=None):
        async with sessions.begin() as session:
            event = VkTeamsEvent(next(events), identity, text=text, files=files, callback_data=callback)
            return await conversation_reply(event, session, SETTINGS, None, [], api)

    assert not (await chat(foreign, callback=attachment_callback)).files
    public_file, = (await chat(actor, callback=attachment_callback)).files
    assert public_file.name == "support.txt" and public_file.path.read_bytes() == operator_file
    assert "недоступно" in (await chat(foreign, f"/reply {ticket.ticket_code}")).text
    await chat(foreign, files=("requester-file",))
    api.download_file.assert_not_awaited()
    assert ticket.ticket_code in (await chat(actor, f"/reply {ticket.ticket_code}")).text
    reply = await chat(actor, "Файл к обращению", files=("requester-file",))
    assert "Ответ отправлен" in reply.text and ticket.ticket_code in reply.text
    async with sessions() as session:
        stored = await session.scalar(select(Artifact).where(Artifact.original_name == "requester.txt"))
        assert stored.ticket_id == ticket.ticket_id and (tmp_path / stored.storage_path).read_bytes() == requester_file
        items = await TicketEventsRepo(session).get_recent_timeline_events(ticket.ticket_id, chat_visibility="public")
        assert items[-1].payload["attachment_refs"] == [stored.artifact_id]
        assert items[-1].payload["text"] == "Файл к обращению"
