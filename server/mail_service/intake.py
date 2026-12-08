"""Store an inbound email and its ticket side effects in the caller's transaction."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.db.models import Ticket
from app.repos.artifacts_repo import ArtifactsRepo
from app.repos.ticket_events_repo import TicketEventsRepo
from config import ARTIFACT_MAX_BYTES, UPLOAD_DIR
from mail_service.inbound_identity import claim_verified_mailbox, lock_inbound_address
from mail_service.models import MailDelivery, MailInboundContact, MailInboundReceipt, MailInboundTicket
from tickets.create_flow import create_ticket_with_side_effects
from tickets.request_scenario_assets import asset_mime_type, safe_asset_name
from tickets.statuses import TERMINAL_STATUSES, is_terminal_status
from tickets.workflow_service import TicketWorkflowService


@dataclass(frozen=True)
class IntakeResult:
    status: str
    ticket_id: str | None = None
    events: tuple[tuple[str, tuple, dict], ...] = ()


async def reject_delivery(
    session, mailbox: str, uidvalidity: int, uid: int, reason: str, *, source_key: str = "",
) -> None:
    await session.execute(insert(MailInboundReceipt).values(
        mailbox=mailbox, source_key=source_key, uidvalidity=uidvalidity, uid=uid, outcome="rejected", reason=reason,
    ).on_conflict_do_nothing())


async def _contact(session, email: str) -> MailInboundContact:
    # Serializes receipt deduplication and ownership proof with staff edits for this sender.
    await lock_inbound_address(session, email)
    await session.execute(insert(MailInboundContact).values(id=uuid4().hex, email=email).on_conflict_do_nothing())
    return await session.scalar(select(MailInboundContact).where(MailInboundContact.email == email).with_for_update())


async def _thread_ticket(session, mailbox, contact, references, *, authenticated: bool):
    if not references:
        return None
    inbound = select(MailInboundReceipt.ticket_id).where(
        MailInboundReceipt.mailbox == mailbox, MailInboundReceipt.sender == contact.email,
        MailInboundReceipt.authenticated.is_(True), MailInboundReceipt.message_id.in_(references),
    )
    outbound = select(MailDelivery.ticket_id).where(
        MailDelivery.inbound_contact_id == contact.id, MailDelivery.status.in_(("dispatching", "accepted", "uncertain")),
        MailDelivery.outbound_message_id.in_(references),
    )
    # For unchecked delivery, only a reply to our own unpredictable ID can join an existing thread.
    matched = (inbound.union(outbound) if authenticated else outbound).subquery()
    candidates = select(Ticket.ticket_id).join(matched, matched.c.ticket_id == Ticket.ticket_id).where(
        Ticket.status.not_in(TERMINAL_STATUSES), Ticket.archived_at.is_(None),
    )
    ids = set((await session.scalars(candidates)).all())
    if len(ids) != 1:
        return None
    ticket_id = ids.pop()
    link = await session.get(MailInboundTicket, ticket_id)
    if (not link or link.mailbox != mailbox or link.contact_id != contact.id
            or (not link.authenticated and contact.state != "mapped")):
        return None
    ticket = await TicketEventsRepo(session).get_ticket(ticket_id, for_update=True)
    return ticket if ticket is not None and ticket.archived_at is None and not is_terminal_status(ticket.status) else None


async def _attachment_refs(session, ticket, items, paths: list[Path]) -> list[dict]:
    artifacts = ArtifactsRepo(session)
    result = []
    for item in items:
        if len(item.content) > ARTIFACT_MAX_BYTES:
            continue
        identifier = str(uuid4())
        name = safe_asset_name(item.filename)
        mime_type = asset_mime_type(name)
        path = UPLOAD_DIR / f"mail_{identifier}.bin"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as output:
            paths.append(path)
            output.write(item.content)
        await artifacts.create(
            identifier, path.name, name, mime_type, len(item.content), sha256(item.content).hexdigest(),
            ticket.device_id, kind="file", ticket_id=ticket.ticket_id,
        )
        result.append({
            "artifact_id": identifier, "filename": name, "name": name,
            "mime_type": mime_type, "size_bytes": len(item.content), "kind": "file",
        })
    return result


async def _add_message(session, ticket, message, contact, paths: list[Path], *, initial: bool):
    attachments = await _attachment_refs(session, ticket, message.attachments, paths)
    event_id = str(uuid4())
    payload = {
        "message_id": event_id, "sender_role": "user", "from": "user", "visibility": "public",
        "source": "email", "text": message.body, "is_initial": initial,
    }
    if message.authentication == "trusted" and contact.display_name and contact.state == "mapped":
        payload["sender_display_name"] = contact.display_name
    if attachments:
        payload["attachments"] = attachments
        payload["attachment_refs"] = [item["artifact_id"] for item in attachments]
    repo = TicketEventsRepo(session)
    result = await repo.add_event(
        ticket_id=ticket.ticket_id, device_id=None, agent_seq=None, event_type="chat_message",
        payload=payload, trace_id=str(uuid4()), event_id=event_id,
    )
    events = [("chat_message", result, payload)] if result else []
    if events and not initial and ticket.status == "waiting_on_user":
        transition = await TicketWorkflowService(session, repo).apply_triggered_transition(
            ticket_id=ticket.ticket_id, trigger="requester_replied", actor_id="system",
            actor_role="system", reason="requester_reply", source="requester_reply",
            trigger_actor_id=ticket.requester_id, trigger_actor_role="user", fallback_status="assigned",
        )
        if transition.get("event_result"):
            events.append(("status_changed", transition["event_result"], transition["event_payload"]))
    return tuple(events)


async def ingest_message(
    session, mailbox: str, uidvalidity: int, uid: int, message, *,
    source_key: str = "", saved_paths: list[Path] | None = None, state=None,
) -> IntakeResult:
    if message.authentication == "failed" or message.sender == mailbox:
        reason = "mail_authentication_failed" if message.authentication == "failed" else "self_mail"
        await reject_delivery(session, mailbox, uidvalidity, uid, reason, source_key=source_key)
        return IntakeResult("rejected")
    authenticated = message.authentication == "trusted"
    contact = await _contact(session, message.sender)
    previous = await session.get(MailInboundReceipt, (mailbox, source_key, uidvalidity, uid))
    if previous is not None:
        return IntakeResult("duplicate", previous.ticket_id)

    receipt = MailInboundReceipt(
        mailbox=mailbox, source_key=source_key, uidvalidity=uidvalidity, uid=uid, sender=message.sender,
        message_id=message.message_id, authenticated=authenticated, outcome="rejected",
    )
    session.add(receipt)
    if contact.state == "blocked":
        receipt.reason = "blocked_sender"
        return IntakeResult("rejected")

    if message.message_id:
        duplicate = await session.scalar(select(MailInboundReceipt).where(
            MailInboundReceipt.mailbox == mailbox, MailInboundReceipt.sender == message.sender,
            MailInboundReceipt.message_id == message.message_id,
            MailInboundReceipt.authenticated.is_(authenticated),
            MailInboundReceipt.outcome.in_(("created", "reply")),
        ).order_by(MailInboundReceipt.received_at).limit(1))
        if duplicate is not None:
            receipt.outcome = "duplicate"
            receipt.ticket_id = duplicate.ticket_id
            return IntakeResult("duplicate", duplicate.ticket_id)

    await claim_verified_mailbox(session, message.sender)
    ticket = None
    if authenticated or contact.state == "mapped":
        ticket = await _thread_ticket(session, mailbox, contact, message.references, authenticated=authenticated)
    initial = ticket is None
    if initial:
        created = await create_ticket_with_side_effects(
            session, device_id=None, requester_id=f"mail-contact:{contact.id}",
            title=message.subject, description=message.body, initial_message_text="", include_public_access=False,
            user_display_name=(contact.display_name if contact.state == "mapped" else None)
            or "Почтовый заявитель",
            extra_custom_fields={"intake_source": "email", "requires_manual_triage": True},
            state=state,
        )
        ticket = created["ticket"]
        session.add(MailInboundTicket(
            ticket_id=ticket.ticket_id, contact_id=contact.id, mailbox=mailbox, authenticated=authenticated,
        ))
    # The worker compensates file writes if the surrounding database commit fails.
    paths = saved_paths if saved_paths is not None else []
    events = await _add_message(session, ticket, message, contact, paths, initial=initial)
    receipt.ticket_id = ticket.ticket_id
    receipt.outcome = "created" if initial else "reply"
    if initial and authenticated:
        from mail_service.inbound_outbound import queue_intake_acknowledgment

        await queue_intake_acknowledgment(session, ticket, contact, mailbox, message.message_id)
    return IntakeResult(receipt.outcome, ticket.ticket_id, events)
