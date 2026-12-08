"""Use the existing SMTP outbox for two-way correspondence with email contacts."""
import asyncio
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select

from app.db.models import Artifact, TicketEvent
from config import ARTIFACT_MAX_BYTES, UPLOAD_DIR
from mail_service.config import inbound_enabled
from mail_service.models import MailInboundContact, MailInboundReceipt, MailInboundTicket
from mail_service.queue import enqueue, utcnow
from mail_service.ticket_events import is_public_support_reply
from tickets.request_scenario_assets import asset_mime_type, safe_asset_name


INTAKE_MAIL_KINDS = frozenset({"intake_ack", "intake_reply"})
INTAKE_PENDING = "intake_pending"
_MAX_OUTBOUND_FILE_BYTES = min(8 * 1024 * 1024, ARTIFACT_MAX_BYTES)


async def _enqueue(session, kind, ticket_id, contact, mailbox, event_key, thread_parent, *, event_id=None):
    if contact.state == "blocked" or mailbox == contact.email:
        return
    await enqueue(
        session, kind, "", str(event_key), expires_at=utcnow() + timedelta(days=1), status=INTAKE_PENDING,
        ticket_id=ticket_id, inbound_contact_id=contact.id, inbound_event_id=event_id, thread_parent=thread_parent,
        outbound_message_id=f"<{uuid4().hex}@{mailbox.partition('@')[2]}>",
    )


async def queue_intake_acknowledgment(session, ticket, contact, mailbox, message_id):
    await _enqueue(session, "intake_ack", ticket.ticket_id, contact, mailbox, ticket.ticket_id, message_id)


async def queue_mapped_contact_acknowledgment(session, link, contact):
    if not inbound_enabled() or contact.state != "mapped" or link.contact_id != contact.id:
        return
    origin = await session.scalar(select(MailInboundReceipt.message_id).where(
        MailInboundReceipt.ticket_id == link.ticket_id, MailInboundReceipt.outcome == "created",
    ).order_by(MailInboundReceipt.received_at).limit(1))
    await _enqueue(session, "intake_ack", link.ticket_id, contact, link.mailbox, link.ticket_id, origin)


async def queue_intake_operator_reply(session, ticket_id, event_id, payload):
    if not is_public_support_reply(payload):
        return
    text = payload.get("text")
    if not (isinstance(text, str) and text.strip()) and not attachment_refs(payload):
        return
    link = await session.get(MailInboundTicket, ticket_id)
    if link is None:
        return
    contact = await session.get(MailInboundContact, link.contact_id)
    if contact is None or contact.state != "mapped":
        return
    statement = select(MailInboundReceipt.message_id).where(
        MailInboundReceipt.ticket_id == ticket_id,
        MailInboundReceipt.outcome.in_(("created", "reply")),
        MailInboundReceipt.message_id.is_not(None),
    ).order_by(MailInboundReceipt.received_at.desc(), MailInboundReceipt.uid.desc()).limit(1)
    thread_parent = await session.scalar(statement)
    await _enqueue(session, "intake_reply", ticket_id, contact, link.mailbox, event_id, thread_parent, event_id=event_id)


def attachment_refs(payload):
    refs = payload.get("attachment_refs")
    if not isinstance(refs, list):
        return ()
    return tuple(dict.fromkeys(value for value in refs if isinstance(value, str) and len(value) <= 36))


async def public_reply_event(session, delivery):
    event = await session.scalar(select(TicketEvent).where(
        TicketEvent.id == delivery.inbound_event_id, TicketEvent.ticket_id == delivery.ticket_id,
        TicketEvent.event_type == "chat_message",
    ))
    return event if event is not None and is_public_support_reply(event.payload) else None


def _read_file(storage_path, expected_size):
    root = UPLOAD_DIR.resolve()
    try:
        path = (root / storage_path).resolve()
        if path.is_relative_to(root) and path.is_file():
            with path.open("rb") as source:
                content = source.read(expected_size + 1)
            if len(content) == expected_size:
                return content
    except (OSError, RuntimeError):
        return None
    return None


async def outbound_files(session, event):
    refs = attachment_refs(event.payload)
    files = []
    remaining = _MAX_OUTBOUND_FILE_BYTES
    for identifier in refs[:10]:
        artifact = await session.get(Artifact, identifier)
        if (artifact is None or artifact.ticket_id != event.ticket_id or artifact.operation_id is not None
                or not 1 <= artifact.size_bytes <= remaining
                or (artifact.expires_at is not None and artifact.expires_at <= utcnow())):
            continue
        content = await asyncio.to_thread(_read_file, artifact.storage_path, artifact.size_bytes)
        if content is not None:
            name = safe_asset_name(artifact.original_name)
            files.append((name, asset_mime_type(name), content))
            remaining -= len(content)
    return tuple(files), len(files) != len(refs)
