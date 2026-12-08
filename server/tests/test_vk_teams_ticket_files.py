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
from vk_teams.runner import VkTeamsRunner
from vk_teams import ticket_files

pytestmark = pytest.mark.db_cleanup("full")
SETTINGS = VkTeamsSettings("123", "https://helpdesk.example.test", "test-value")


@pytest.mark.parametrize(("extension", "mime", "content"), [
    ("png", "image/png", bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
                                     "0000000d4944415408d763f8cfc0f01f00050001ff89993d1d0000000049454e44ae426082")),
    ("pdf", "application/pdf", b"%PDF-1.4\n%%EOF\n"),
    ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", bytes.fromhex("504b0304")),
])
async def test_public_ticket_file_is_delivered_and_requester_can_send_a_file(test_engine, tmp_path, monkeypatch,
                                                                           extension, mime, content):
    monkeypatch.setenv("HELPDESK_VK_TEAMS_ENABLED", "1")
    monkeypatch.setattr(ticket_files, "UPLOAD_DIR", tmp_path)
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    actor = PrivateChat("vk-files", "vk-files-dm")
    foreign = PrivateChat("vk-foreign", "vk-foreign-dm")
    operator_file = content
    support_name, requester_name = f"support.{extension}", f"requester.{extension}"
    (tmp_path / support_name).write_bytes(operator_file)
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
        for filename, visibility, content_type in ((support_name, "public", mime), ("private.txt", "internal", "text/plain")):
            artifact_id = str(uuid4())
            content = (tmp_path / filename).read_bytes()
            await ArtifactsRepo(session).create(
                artifact_id, filename, filename, content_type, len(content), sha256(content).hexdigest(),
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
    requester_file = operator_file

    async def download(file_id, path, *, limit):
        assert file_id == "requester-file" and limit >= len(requester_file)
        path.write_bytes(requester_file)
        return requester_name, len(requester_file), sha256(requester_file).hexdigest()

    api.download_file.side_effect = download

    async def chat(identity, text=None, files=(), callback=None):
        async with sessions.begin() as session:
            event = VkTeamsEvent(next(events), identity, text=text, files=files, callback_data=callback)
            return await conversation_reply(event, session, SETTINGS, None, [], api)

    assert not (await chat(foreign, callback=attachment_callback)).files
    public_file, = (await chat(actor, callback=attachment_callback)).files
    assert public_file.name == support_name and public_file.path.read_bytes() == operator_file
    assert public_file.mime_type == mime
    await VkTeamsRunner(SETTINGS, test_engine, sessions)._handle(
        api, VkTeamsEvent(next(events), actor, callback_data=attachment_callback),
    )
    api.send_file.assert_awaited_once()
    assert api.send_file.await_args.args[1].mime_type == mime
    assert api.send_file.await_args.kwargs["keyboard"][0][0]["text"] == "Главное меню"
    assert "недоступно" in (await chat(foreign, f"/reply {ticket.ticket_code}")).text
    await chat(foreign, files=("requester-file",))
    api.download_file.assert_not_awaited()
    assert ticket.ticket_code in (await chat(actor, f"/reply {ticket.ticket_code}")).text
    reply = await chat(actor, "Файл к обращению", files=("requester-file",))
    assert "Ответ отправлен" in reply.text and ticket.ticket_code in reply.text
    async with sessions() as session:
        stored = await session.scalar(select(Artifact).where(Artifact.original_name == requester_name))
        assert stored.ticket_id == ticket.ticket_id and (tmp_path / stored.storage_path).read_bytes() == requester_file
        assert stored.mime_type == mime
        assert stored.kind == ("screenshot" if extension == "png" else "file")
        items = await TicketEventsRepo(session).get_recent_timeline_events(ticket.ticket_id, chat_visibility="public")
        assert items[-1].payload["attachment_refs"] == [stored.artifact_id]
        assert items[-1].payload["text"] == "Файл к обращению"


async def test_vk_requester_can_reply_with_a_file_to_an_email_ticket(test_engine, tmp_path, monkeypatch):
    from mail_service.models import MailInboundContact, MailInboundContactMember, MailInboundTicket

    monkeypatch.setenv("HELPDESK_VK_TEAMS_ENABLED", "1")
    monkeypatch.setattr(ticket_files, "UPLOAD_DIR", tmp_path)
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    login, actor = "vk-mail-requester", PrivateChat("vk-mail-user", "vk-mail-dm")
    content = b"Requester reply file"
    async with sessions.begin() as session:
        account = UiUser(user_login=login, actor_role="user", password_hash="unused")
        contact = MailInboundContact(id=uuid4().hex, email="vk-mail-org@example.test", state="mapped",
                                     target_kind="organization", organization="Test team")
        session.add_all((account, contact))
        await session.flush()
        await VkTeamsAccounts(session, SETTINGS.bot_id).link_account(actor, login)
        ticket = await TicketEventsRepo(session).create_ticket(
            str(uuid4()), None, "Mail ticket", "Test", status="new", requester_id="email-intake",
        )
        session.add_all((
            MailInboundContactMember(contact_id=contact.id, login=login),
            MailInboundTicket(ticket_id=ticket.ticket_id, contact_id=contact.id,
                              mailbox="helpdesk@example.test", authenticated=True),
        ))

    async def download(_file_id, path, *, limit):
        assert limit >= len(content)
        path.write_bytes(content)
        return "reply.txt", len(content), sha256(content).hexdigest()

    api = AsyncMock()
    api.download_file.side_effect = download
    async with sessions.begin() as session:
        start = await conversation_reply(VkTeamsEvent(1, actor, text=f"/reply {ticket.ticket_code}"),
                                         session, SETTINGS, None, [], api)
        assert ticket.ticket_code in start.text
    async with sessions.begin() as session:
        sent = await conversation_reply(VkTeamsEvent(2, actor, text="Ответ", files=("test-file",)),
                                        session, SETTINGS, None, [], api)
        assert "Ответ отправлен" in sent.text
        artifact = await session.scalar(select(Artifact).where(Artifact.ticket_id == ticket.ticket_id))
        assert artifact.mail_requester_upload_login == login
        assert artifact.mail_requester_upload_created_at == account.created_at
        messages = await TicketEventsRepo(session).get_recent_timeline_events(ticket.ticket_id, chat_visibility="public")
        assert messages[-1].payload["attachment_refs"] == [artifact.artifact_id]
