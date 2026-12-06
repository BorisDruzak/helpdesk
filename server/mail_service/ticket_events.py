
from datetime import timedelta
from types import SimpleNamespace

from loguru import logger

from app.repos.ui_actor_memberships import ui_actor_membership_ids
from mail_service.config import load_config
from mail_service.models import MailAddress
from mail_service.queue import enqueue, utcnow
from tickets.helpdesk_policy_runtime import resolve_effective_ticket_policy
from tickets.notification_service import _event_policy
from tickets.public_access import is_public_support_reply_payload, is_public_unbound_ticket
from tickets.statuses import requester_status_for_internal
from tickets.visibility_policy import _resolve_public_status_with_policy, get_template_visibility_policy


_POLICY_EVENTS = {"ticket_created": "ticket_created", "ticket_status": "status_changed", "ticket_reply": "chat_message"}


def is_public_support_reply(payload: dict) -> bool:
    return bool(payload.get("sender_actor_id")) and payload.get("visibility") == "public" and is_public_support_reply_payload(payload)


def _email_allowed(policy: dict, event_type: str) -> bool:
    event = _event_policy(policy, event_type) or {}
    channels, overrides = policy.get("channels"), event.get("channels")
    channels = channels if isinstance(channels, dict) else {}
    overrides = overrides if isinstance(overrides, dict) else {}
    return overrides.get("email", channels.get("email")) is True and event.get("requester", True) is True


async def ticket_mail_allowed(session, ticket, kind: str) -> bool:
    policy = await resolve_effective_ticket_policy(
        session, ticket, "notification", snapshot_fields=("notification_policy", "notifications"),
    )
    return _email_allowed(policy, _POLICY_EVENTS[kind])


async def _public_status_change(session, ticket, payload: dict) -> str | None:
    old, new = payload.get("from_status"), payload.get("to_status")
    if not old or not new or old == new or payload.get("visibility") in {"internal", "private"}:
        return None
    policy = await resolve_effective_ticket_policy(session, ticket, "visibility")
    policy = policy or get_template_visibility_policy(ticket)
    before = _resolve_public_status_with_policy(
        SimpleNamespace(status=old, requester_status=requester_status_for_internal(old)), policy,
    )
    after = _resolve_public_status_with_policy(
        SimpleNamespace(status=new, requester_status=payload.get("requester_status")), policy,
    )
    if before == after:
        return None
    return " ".join(after["public_status_label"].split())[:160] or None


async def enqueue_ticket_mail(session, ticket, kind: str, event_id: str, payload: dict | None = None) -> None:
    try:
        config = load_config()
        if config is None or not config.ticket_mail or ticket is None or not ticket.requester_id:
            return
        if is_public_unbound_ticket(ticket):
            return
        # A mail-specific problem must not affect the ticket or other channel writers.
        async with session.begin_nested():
            if not await ticket_mail_allowed(session, ticket, kind):
                return
            logins = await ui_actor_membership_ids(session, ticket.requester_id)
            address = await session.get(MailAddress, logins[0]) if logins else None
            if (address is None or not address.confirmed_at or address.blocked or not address.ticket_notifications
                    or not config.allows_recipient(address.email)):
                return
            public_status = None
            if kind == "ticket_status":
                public_status = await _public_status_change(session, ticket, payload or {})
                if public_status is None:
                    return
            await enqueue(
                session, kind, address.login, event_id, expires_at=utcnow() + timedelta(days=1),
                version=address.version, ticket_id=ticket.ticket_id, public_status=public_status,
            )
    except Exception:
        logger.warning("[mail] ticket email could not be queued")
