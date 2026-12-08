from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import Ticket
from app.repos.ticket_events_repo import TicketEventsRepo

pytestmark = pytest.mark.db_cleanup("full")


def _message(sender="employee@example.test", message_id="<initial@example.test>", references=(), authentication="trusted"):
    return SimpleNamespace(
        sender=sender, subject="Проверка почтовой заявки", body="Не печатает принтер",
        message_id=message_id, references=references, attachments=(), authentication=authentication,
    )


@pytest.mark.asyncio
async def test_mail_creates_unclassified_ticket_once_and_adds_trusted_replies(test_engine):
    from mail_service.intake import ingest_message
    from mail_service.models import MailInboundContact, MailInboundTicket

    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    mailbox = "helpdesk@example.test"
    async with sessions.begin() as session:
        created = await ingest_message(session, mailbox, 7, 100, _message())
        ticket = await session.get(Ticket, created.ticket_id)
        link = await session.get(MailInboundTicket, ticket.ticket_id)
        contact = await session.get(MailInboundContact, link.contact_id)
        assert created.status == "created"
        assert ticket.title == "Проверка почтовой заявки"
        assert ticket.category_id is ticket.service_id is ticket.subcategory_id is None
        assert ticket.custom_fields["intake_source"] == "email"
        assert ticket.custom_fields["requires_manual_triage"] is True
        assert contact.email == "employee@example.test"
        assert contact.state == "pending"
        assert link.authenticated is True

    async with sessions.begin() as session:
        repeated_uid = await ingest_message(session, mailbox, 7, 100, _message())
        repeated_message = await ingest_message(session, mailbox, 7, 101, _message())
        reply = await ingest_message(session, mailbox, 7, 102, _message(
            message_id="<reply@example.test>", references=("<initial@example.test>",),
        ))
        assert [repeated_uid.status, repeated_message.status, reply.status] == ["duplicate", "duplicate", "reply"]
        assert {repeated_uid.ticket_id, repeated_message.ticket_id, reply.ticket_id} == {created.ticket_id}
        assert len((await session.scalars(select(Ticket))).all()) == 1
        events = await TicketEventsRepo(session).get_events(created.ticket_id, event_types=["chat_message"])
        assert len(events) == 2


@pytest.mark.asyncio
async def test_untrusted_or_other_sender_cannot_join_existing_mail_thread(test_engine):
    from mail_service.intake import ingest_message
    from mail_service.models import MailInboundContact, MailInboundTicket

    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    mailbox = "helpdesk@example.test"
    async with sessions.begin() as session:
        created = await ingest_message(session, mailbox, 8, 1, _message())
        link = await session.get(MailInboundTicket, created.ticket_id)
        contact = await session.get(MailInboundContact, link.contact_id)
        contact.state, contact.target_kind = "mapped", "external"
        forged = await ingest_message(session, mailbox, 8, 2, _message(
            message_id="<forged@example.test>", references=("<initial@example.test>",), authentication="unverified",
        ))
        stranger = await ingest_message(session, mailbox, 8, 3, _message(
            sender="other@example.test", message_id="<other@example.test>", references=("<initial@example.test>",),
        ))
        assert len({created.ticket_id, forged.ticket_id, stranger.ticket_id}) == 3
        assert (await session.get(MailInboundTicket, forged.ticket_id)).authenticated is False
        events = await TicketEventsRepo(session).get_events(created.ticket_id, event_types=["chat_message"])
        assert len(events) == 1

@pytest.mark.asyncio
async def test_public_operator_email_reply_uses_the_thread_without_portal_account(test_engine, monkeypatch):
    from cryptography.fernet import Fernet

    from mail_service.intake import ingest_message
    from mail_service.models import MailDelivery, MailInboundContact, MailInboundTicket
    from mail_service.worker import MailWorker

    for key, value in {
        "KOORDINATA_MAIL_ENABLED": "1", "KOORDINATA_MAIL_SMTP_HOST": "smtp.example.test",
        "KOORDINATA_MAIL_FROM": "helpdesk@example.test", "KOORDINATA_MAIL_ORIGIN": "https://desk.example.test",
        "KOORDINATA_MAIL_KEY": Fernet.generate_key().decode(), "KOORDINATA_MAIL_INBOUND_ENABLED": "1",
    }.items():
        monkeypatch.setenv(key, value)
    from mail_service.config import load_config

    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    worker = MailWorker(load_config(), sessions)
    async with sessions.begin() as session:
        created = await ingest_message(session, "helpdesk@example.test", 9, 1, _message())
        link = await session.get(MailInboundTicket, created.ticket_id)
        contact = await session.get(MailInboundContact, link.contact_id)
        contact.state, contact.target_kind = "mapped", "external"
        repo = TicketEventsRepo(session)
        for visibility in ("internal", "public"):
            await repo.add_event(
                ticket_id=created.ticket_id, device_id=None, agent_seq=None, event_type="chat_message",
                payload={
                    "sender_role": "support", "sender_actor_id": "operator",
                    "visibility": visibility, "text": f"{visibility} response",
                },
            )
        deliveries = (await session.scalars(select(MailDelivery).order_by(MailDelivery.kind))).all()
        assert [row.kind for row in deliveries] == ["intake_ack", "intake_reply"]
        assert {row.thread_parent for row in deliveries} == {"<initial@example.test>"}
        ack = await worker._message(session, deliveries[0])
        reply = await worker._message(session, deliveries[1])
        assert ack[0] == reply[0] == "employee@example.test"
        assert "public response" in reply[2]
        assert "internal" not in reply[2]

@pytest.mark.asyncio
async def test_worker_checkpoints_existing_inbox_and_retries_failed_ingestion(test_engine, monkeypatch):
    from mail_service import inbound_worker
    from mail_service.inbound_transport import InboundConfig, InboxBatch, InboxDelivery, InboxUnavailable
    from mail_service.models import MailInboundMailbox

    mailbox = "helpdesk@example.test"
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    worker = inbound_worker.InboundMailWorker(InboundConfig("imap.example.test", 993, mailbox, mailbox, "fake"), sessions)
    observed = []

    def read(_config, *, uidvalidity, last_uid):
        observed.append((uidvalidity, last_uid))
        if uidvalidity is None:
            return InboxBatch(123, initial_checkpoint=50)
        if len(observed) == 2:
            raise InboxUnavailable("mailbox_metadata_unconfirmed")
        return InboxBatch(123, deliveries=(InboxDelivery(51, raw=b"fixture"),))

    def parse(raw, *, trusted_authserv_id):
        assert raw == b"fixture"
        return _message()

    monkeypatch.setattr(inbound_worker, "read_inbox", read)
    monkeypatch.setattr(inbound_worker, "parse_inbound", parse)
    await worker.poll_once()
    await worker.poll_once()
    async with sessions() as session:
        state = await session.get(MailInboundMailbox, mailbox)
        assert state.last_uid == 50
        assert state.last_error == "inbound_poll_failed"
        assert not (await session.scalars(select(Ticket))).all()
    await worker.poll_once()
    async with sessions() as session:
        state = await session.get(MailInboundMailbox, mailbox)
        assert state.last_uid == 51
        assert state.last_error is None
        assert len((await session.scalars(select(Ticket))).all()) == 1
    assert observed == [(None, 0), (123, 50), (123, 50)]

@pytest.mark.asyncio
async def test_invalid_smtp_config_does_not_block_ticket_and_durable_ack(test_engine, monkeypatch):
    from mail_service.intake import ingest_message
    from mail_service.models import MailDelivery

    monkeypatch.setenv("KOORDINATA_MAIL_ENABLED", "1")
    monkeypatch.delenv("KOORDINATA_MAIL_SMTP_HOST", raising=False)
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    async with sessions.begin() as session:
        created = await ingest_message(session, "helpdesk@example.test", 13, 1, _message())
    async with sessions() as session:
        intent = await session.scalar(select(MailDelivery).where(MailDelivery.ticket_id == created.ticket_id))
        assert created.status == "created"
        assert intent.kind == "intake_ack"
        assert intent.status == "intake_pending"


@pytest.mark.asyncio
@pytest.mark.parametrize("old_state", ["closed", "archived"])
async def test_thread_selects_active_successor_after_predecessor_leaves_queue(test_engine, old_state):
    from mail_service.intake import ingest_message

    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    mailbox = "helpdesk@example.test"
    async with sessions.begin() as session:
        first = await ingest_message(session, mailbox, 14, 1, _message())
        predecessor = {"status": "closed"} if old_state == "closed" else {"archived_at": datetime.now(timezone.utc)}
        await TicketEventsRepo(session).update_ticket(first.ticket_id, **predecessor)
        successor = await ingest_message(session, mailbox, 14, 2, _message(
            message_id="<second@example.test>", references=("<initial@example.test>",),
        ))
        reply = await ingest_message(session, mailbox, 14, 3, _message(
            message_id="<third@example.test>", references=("<initial@example.test>", "<second@example.test>"),
        ))
        assert first.ticket_id != successor.ticket_id
        assert reply.status == "reply"
        assert reply.ticket_id == successor.ticket_id


@pytest.mark.asyncio
async def test_attachment_compensation_preserves_files_with_committed_artifacts(test_engine, tmp_path):
    from uuid import uuid4

    from app.repos.artifacts_repo import ArtifactsRepo
    from mail_service.inbound_transport import InboundConfig
    from mail_service.inbound_worker import InboundMailWorker

    paths = [tmp_path / f"mail_{uuid4()}.bin" for _ in range(2)]
    for path in paths:
        path.write_bytes(b"fixture")
    committed, rolled_back = paths
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    async with sessions.begin() as session:
        ticket = await TicketEventsRepo(session).create_ticket(
            str(uuid4()), None, "Attachment compensation", "", requester_id="fixture",
        )
        await ArtifactsRepo(session).create(
            committed.stem.removeprefix("mail_"), committed.name, "fixture.txt",
            "text/plain", 7, "0" * 64, None, ticket_id=ticket.ticket_id,
        )
    worker = InboundMailWorker(
        InboundConfig("imap.example.test", 993, "helpdesk@example.test", "login", "fake"), sessions,
    )
    await worker._remove_rolled_back_attachments(paths)
    assert committed.is_file()
    assert not rolled_back.exists()
