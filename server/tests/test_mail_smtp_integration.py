
import asyncio
from collections import deque
from datetime import datetime, timedelta, timezone
from email import policy
from email.parser import BytesParser
import ipaddress
import ssl
from uuid import uuid4

import pytest
import pytest_asyncio
from cryptography import x509
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from tests.conftest import TEST_UI_USER_PREFIX


pytestmark = pytest.mark.db_cleanup("full")


@pytest_asyncio.fixture(params=["starttls", "implicit"])
async def smtp_receiver(tmp_path, monkeypatch, request):
    """Loopback-only SMTP receiver with a trusted, ephemeral test certificate."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(hours=1)).add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ipaddress.IPv4Address("127.0.0.1"))]), critical=False,
        ).sign(key, hashes.SHA256()))
    cert_file, key_file = tmp_path / "smtp-cert.pem", tmp_path / "smtp-key.pem"
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_file.write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
    ))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert_file, key_file)
    received, outcomes = [], deque()
    tls_mode = request.param

    async def serve(reader, writer):
        try:
            writer.write(b"220 loopback SMTP\r\n")
            await writer.drain()
            while line := await reader.readline():
                command = line.split()[0].upper()
                if command == b"EHLO" and writer.get_extra_info("ssl_object") is None:
                    writer.write(b"250-loopback SMTP\r\n250 STARTTLS\r\n")
                    await writer.drain()
                    continue
                if command == b"STARTTLS":
                    writer.write(b"220 start TLS\r\n")
                    await writer.drain()
                    await writer.start_tls(context)
                    continue
                if command == b"DATA":
                    assert writer.get_extra_info("ssl_object") is not None
                    writer.write(b"354 end with dot\r\n")
                    await writer.drain()
                    lines = []
                    while (chunk := await reader.readline()) not in {b".\r\n", b""}:
                        lines.append(chunk[1:] if chunk.startswith(b"..") else chunk)
                    outcome = outcomes.popleft() if outcomes else "accept"
                    if outcome == "retry":
                        writer.write(b"451 temporary failure\r\n")
                        await writer.drain()
                        continue
                    received.append(BytesParser(policy=policy.default).parsebytes(b"".join(lines)))
                    if outcome == "uncertain":
                        return
                writer.write(b"250 OK\r\n")
                await writer.drain()
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except (OSError, ssl.SSLError):
                pass

    server = await asyncio.start_server(serve, "127.0.0.1", 0, ssl=context if tls_mode == "implicit" else None)
    port = server.sockets[0].getsockname()[1]
    settings = {
        "ENABLED": "1", "TICKETS": "1", "TLS": tls_mode, "SMTP_HOST": "127.0.0.1",
        "SMTP_PORT": str(port), "FROM": "koordinata@example.test",
        "ORIGIN": "https://koordinata.example.test", "CA_FILE": str(cert_file), "KEY": Fernet.generate_key().decode(),
    }
    for key, value in settings.items():
        monkeypatch.setenv("KOORDINATA_MAIL_" + key, value)
    async with server:
        yield received, outcomes


@pytest.mark.asyncio
async def test_requester_creation_and_public_status_deliver_once_over_tls(
    test_client_light, test_engine, smtp_receiver, monkeypatch,
):
    from app.db.models import TicketNotification, UiUser
    from app.db.vk_teams_models import VkTeamsAccountLink, VkTeamsNotification
    from app.repos.helpdesk_policy_repo import HelpdeskPolicyRepo
    from app.repos.ticket_events_repo import TicketEventsRepo
    from auth.password_service import hash_password
    from mail_service import accounts
    from mail_service.config import load_config
    from mail_service.models import MailAddress, MailDelivery
    from mail_service.ticket_events import enqueue_ticket_mail
    from mail_service.worker import MailWorker
    from tests.test_requester_workspace_api import _headers, _person_for_login
    from tests.test_ticket_create_contracts import _seed_queue
    from tests.test_web_support_api import _support_headers

    monkeypatch.setenv("HELPDESK_VK_TEAMS_ENABLED", "1")
    received, outcomes = smtp_receiver
    login, email = "mail-self-owner", "requester@example.test"
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    config = load_config()
    worker = MailWorker(config, sessions)
    async with sessions.begin() as session:
        await _person_for_login(session, login=login)
        session.add_all([
            UiUser(user_login=login, password_hash=hash_password("mail-previous-password")),
            UiUser(user_login="support-test", password_hash="unused", actor_role="support"),
        ])
        await session.flush()
        await _seed_queue(session, code="servicedesk_l1", name="ServiceDesk L1", members=["support-test"])
        session.add(VkTeamsAccountLink(
            id=uuid4().hex, bot_id="mail-test", vk_user_id="requester", chat_id="private-fixture",
            user_login=login, linked_at=datetime.now(timezone.utc),
        ))
        assert await accounts.set_address(session, config, login, "mail-previous-password", email)
        await HelpdeskPolicyRepo(session).publish_policy(
            kind="notification", code="mail-pilot", title="Email pilot", scope_level="system", scope_ref=None,
            config={"channels": {"email": True}, "on_created": {"requester": True},
                    "on_status_changed": {"requester": True}},
            actor_id="admin-test", actor_role="admin",
        )
    assert await worker.process_one()
    assert len(received) == 1
    proof = next(line.rsplit("=", 1)[-1] for line in received.pop().get_content().splitlines() if "#mail-confirm=" in line)
    async with sessions.begin() as session:
        assert await accounts.use_link(session, "confirm", proof)
        address = await session.get(MailAddress, login)
        address.ticket_notifications = True

    created = await test_client_light.post(
        "/api/web/requester/tickets", headers=_headers(TEST_UI_USER_PREFIX + login),
        json={"title": "Секретная тема", "description": "Секретное описание", "device_scope": "none"},
    )
    assert created.status == 200, await created.text()
    ticket_id = (await created.json())["data"]["ticket_id"]
    async with sessions.begin() as session:
        repo = TicketEventsRepo(session)
        ticket = await repo.get_ticket(ticket_id)
        code = ticket.ticket_code
        assert await session.scalar(select(MailDelivery.id).where(
            MailDelivery.ticket_id == ticket_id, MailDelivery.kind == "ticket_created",
        ))
        await enqueue_ticket_mail(session, ticket, "ticket_created", ticket_id)
        assert not await session.scalar(select(TicketNotification.id).where(
            TicketNotification.actor_id == login, TicketNotification.ticket_id == ticket_id,
            TicketNotification.event_type == "chat_message",
            TicketNotification.payload["is_initial"].as_boolean().is_(True),
        ))
    outcomes.append("retry")
    assert await worker.process_one()
    assert not received
    async with sessions.begin() as session:
        job = await session.scalar(select(MailDelivery).where(MailDelivery.kind == "ticket_created"))
        assert (job.status, job.attempts, job.error_code) == ("pending", 1, "data_451")
        job.due_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    assert await worker.process_one()

    changed = await test_client_light.post(
        f"/api/web/support/tickets/{ticket_id}/status", headers=_support_headers(),
        json={"to_status": "in_progress", "reason": "Служебная причина"},
    )
    assert changed.status == 200, await changed.text()
    outcomes.append("uncertain")
    assert await worker.process_one()
    assert not await worker.process_one()
    assert [str(message["To"]) for message in received] == [email, email]
    assert len({str(message["Message-ID"]) for message in received}) == 2
    assert [str(message["Subject"]) for message in received] == [
        f"Обращение {code} принято", f"Изменён статус обращения {code}",
    ]
    content = "\n".join(message.get_content() for message in received)
    assert "Обращение в работе" in content
    assert ticket_id in content
    assert all(value not in content for value in ("Секретная", "Секретное", "Служебная причина", "in_progress"))
    message_url = f"/api/web/support/tickets/{ticket_id}/messages"
    for visibility in ("internal", "public"):
        payload = {"message_id": str(uuid4()), "text": "Содержание ответа остаётся в заявке", "visibility": visibility}
        for _ in range(2):
            reply = await test_client_light.post(message_url, headers=_support_headers(), json=payload)
            assert reply.status == 200, await reply.text()
        if visibility == "internal":
            assert not await worker.process_one()
    assert await worker.process_one()
    assert not await worker.process_one()
    assert len(received) == 3
    assert str(received[-1]["Subject"]) == f"Ответ на обращение {code}"
    assert "Содержание ответа" not in received[-1].get_content()
    async with sessions() as session:
        results = (await session.execute(select(MailDelivery.kind, MailDelivery.status, MailDelivery.attempts)
            .where(MailDelivery.ticket_id == ticket_id))).all()
        assert set(results) == {("ticket_created", "accepted", 2), ("ticket_status", "uncertain", 1), ("ticket_reply", "accepted", 1)}
        assert await session.scalar(select(VkTeamsNotification.notification_id).join(
            TicketNotification, TicketNotification.id == VkTeamsNotification.notification_id,
        ).where(
            TicketNotification.ticket_id == ticket_id,
            TicketNotification.payload["to_status"].as_string() == "in_progress",
            VkTeamsNotification.status == "pending",
        ).limit(1))


@pytest.mark.asyncio
async def test_rollback_of_ticket_event_rolls_back_mail_and_replayed_event_enqueues_once(test_engine, smtp_receiver):
    from app.db.models import Ticket, UiUser
    from app.repos.ticket_events_repo import TicketEventsRepo
    from mail_service.models import MailAddress, MailDelivery

    maker = async_sessionmaker(test_engine, expire_on_commit=False)
    ticket_id, login = str(uuid4()), "rollback-owner"
    async with maker.begin() as session:
        session.add(UiUser(user_login=login, password_hash="unused"))
        await session.flush()
        session.add(MailAddress(login=login, email="rollback@example.test", version=uuid4().hex,
                                confirmed_at=datetime.now(timezone.utc), ticket_notifications=True))
        session.add(Ticket(ticket_id=ticket_id, title="Rollback", description="Rollback", status="in_progress",
                           requester_id=login, custom_fields={"request_template": {"notification_policy": {
                               "channels": {"email": True}, "on_status_changed": {"requester": True},
                           }}}))
    event_id = str(uuid4())
    event = {"from_status": "new", "to_status": "in_progress"}
    async with maker() as session:
        repo = TicketEventsRepo(session)
        await repo.add_event(ticket_id, None, None, "status_changed", event, event_id=event_id)
        assert await session.scalar(select(MailDelivery.id).where(MailDelivery.ticket_id == ticket_id))
        await session.rollback()
    async with maker.begin() as session:
        assert not await session.scalar(select(MailDelivery.id).where(MailDelivery.ticket_id == ticket_id))
        repo = TicketEventsRepo(session)
        await repo.add_event(ticket_id, None, None, "status_changed", event, event_id=event_id)
        await repo.add_event(ticket_id, None, None, "status_changed", event, event_id=event_id)
        assert len((await session.scalars(select(MailDelivery.id).where(MailDelivery.ticket_id == ticket_id))).all()) == 1

@pytest.mark.asyncio
async def test_email_only_ticket_replies_round_trip_over_smtp_tls(test_engine, smtp_receiver, monkeypatch, tmp_path):
    from app.repos.artifacts_repo import ArtifactsRepo
    from app.repos.ticket_events_repo import TicketEventsRepo
    from mail_service import inbound_outbound
    from mail_service.config import load_config
    from mail_service.inbound_transport import parse_inbound
    from mail_service.intake import ingest_message
    from mail_service.models import MailDelivery, MailInboundContact, MailInboundTicket
    from mail_service.worker import MailWorker

    monkeypatch.setenv("KOORDINATA_MAIL_INBOUND_ENABLED", "1")
    monkeypatch.setattr(inbound_outbound, "UPLOAD_DIR", tmp_path)
    received, _ = smtp_receiver
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    worker = MailWorker(load_config(), sessions)
    mailbox = "helpdesk@example.test"

    def inbound(message_id, body, parent=None):
        headers = (
            "From: External User <contact@example.test>\r\n"
            f"To: {mailbox}\r\nSubject: Helpdesk mail smoke\r\n"
            f"Message-ID: {message_id}\r\n"
        )
        if parent:
            headers += f"In-Reply-To: {parent}\r\n"
        return parse_inbound(f"{headers}\r\n{body}\r\n".encode(), trusted_authserv_id="gateway.example.test")

    async with sessions.begin() as session:
        result = await ingest_message(session, mailbox, 12, 1, inbound("<first@example.test>", "Original private body"))
        link = await session.get(MailInboundTicket, result.ticket_id)
        contact = await session.get(MailInboundContact, link.contact_id)
        assert not link.authenticated
        assert not (await session.scalars(select(MailDelivery).where(MailDelivery.ticket_id == result.ticket_id))).all()
        contact.state, contact.target_kind = "mapped", "external"
        await inbound_outbound.queue_mapped_contact_acknowledgment(session, link, contact)
    monkeypatch.setenv("KOORDINATA_MAIL_INBOUND_ENABLED", "0")
    assert not await worker.process_one()
    monkeypatch.setenv("KOORDINATA_MAIL_INBOUND_ENABLED", "1")
    assert await worker.process_one()
    assert len(received) == 1
    acknowledgment = received[0]
    assert acknowledgment["Reply-To"] == mailbox
    assert acknowledgment["Auto-Submitted"] == "auto-replied"
    assert acknowledgment["In-Reply-To"] == "<first@example.test>"
    assert "Original private body" not in acknowledgment.get_body().get_content()

    identifier = str(uuid4())
    filename = "instructions.txt"
    (tmp_path / filename).write_bytes(b"fixture")
    async with sessions.begin() as session:
        await ArtifactsRepo(session).create(
            identifier, filename, filename, "text/plain", 7, "0" * 64, None, ticket_id=result.ticket_id,
        )
        await TicketEventsRepo(session).add_event(
            ticket_id=result.ticket_id, device_id=None, agent_seq=None, event_type="chat_message",
            payload={
                "sender_actor_id": "operator", "sender_role": "support", "visibility": "public",
                "text": "", "attachment_refs": [identifier],
            },
        )
    assert await worker.process_one()
    assert len(received) == 2
    public_reply = received[1]
    assert public_reply["In-Reply-To"] == "<first@example.test>"
    attachment, = public_reply.iter_attachments()
    assert attachment.get_filename() == filename
    assert attachment.get_payload(decode=True) == b"fixture"

    async with sessions.begin() as session:
        delivery = await session.scalar(select(MailDelivery).where(
            MailDelivery.ticket_id == result.ticket_id, MailDelivery.kind == "intake_reply",
        ))
        delivery.status = "uncertain"
        delivery.expires_at = datetime.now(timezone.utc) - timedelta(days=40)
    await worker.prune()

    async with sessions.begin() as session:
        reply = await ingest_message(session, mailbox, 12, 2, inbound(
            "<new-reply@example.test>", "New requester message", str(public_reply["Message-ID"]),
        ))
    assert reply.status == "reply"
    assert reply.ticket_id == result.ticket_id
