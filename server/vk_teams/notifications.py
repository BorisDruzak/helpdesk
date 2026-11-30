"""Transactional VK Teams outbox for public requester updates."""

from datetime import datetime, timedelta, timezone
import re

from sqlalchemy import BigInteger, literal, select
from sqlalchemy.dialects.postgresql import insert

from app.db.models import TicketNotification
from app.db.vk_teams_models import VkTeamsAccountLink, VkTeamsNotification
from app.repos.ticket_events_repo import TicketEventsRepo
from requester.identity_service import RequesterIdentityResolver
from tickets.handlers import _event_visible_to_requester, _serialize_message_for_requester
from tickets.requester_policy import requester_ticket_actions
from tickets.statuses import requester_status_label_for_internal
from vk_teams.accounts import VkTeamsAccounts
from vk_teams.api import VkTeamsApiError, chat_chunks


_TICKET_ACTION = re.compile(r"ticket:(open|reply):([A-Za-z0-9_-]{1,40})")


def notification_ticket_command(callback_data: str) -> str | None:
    match = _TICKET_ACTION.fullmatch(callback_data)
    return f"/{match[1]} {match[2]}" if match else None


def _ticket_buttons(ticket) -> list[list[dict[str, str]]]:
    identifier = ticket.ticket_id
    open_action = f"ticket:open:{identifier}"
    if not notification_ticket_command(open_action):
        return []
    rows = [[{"text": "Открыть переписку", "callbackData": open_action}]]
    if requester_ticket_actions(ticket)["can_send_message"]:
        rows.append([{"text": "Ответить", "callbackData": f"ticket:reply:{identifier}"}])
    return rows


async def _support_message_text(session, ticket, payload: dict) -> str | None:
    event_id = payload.get("source_event_id")
    if not isinstance(event_id, int) or isinstance(event_id, bool) or event_id <= 0:
        return None
    event = await TicketEventsRepo(session).get_event_by_id(ticket.ticket_id, event_id)
    if (event is None or event.event_type != "chat_message" or (event.payload or {}).get("visibility") != "public"
            or not _event_visible_to_requester(event)):
        return None
    message = _serialize_message_for_requester(event, ticket=ticket)
    return message["text"] if message["direction"] == "from_agent" else None


def is_public_update(event_type: str, visibility: str, payload: dict) -> bool:
    if event_type == "status_changed":
        return visibility == "public"
    return event_type == "chat_message" and visibility == "public" and payload.get("visibility") == "public"


async def enqueue_update(session, notification) -> None:
    links = select(literal(notification.id, BigInteger()), VkTeamsAccountLink.id, VkTeamsAccountLink.bot_id).where(
        VkTeamsAccountLink.user_login == notification.actor_id, VkTeamsAccountLink.revoked_at.is_(None),
    )
    await session.execute(insert(VkTeamsNotification).from_select(
        ["notification_id", "link_id", "bot_id"], links,
    ).on_conflict_do_nothing())


class VkTeamsNotifications:
    def __init__(self, settings, sessions):
        self.settings, self.sessions = settings, sessions

    async def send_due(self, api, *, limit=3):
        for _ in range(limit):
            key = await self._claim()
            if key is None:
                return
            await self._deliver(api, key)

    async def _claim(self):
        now = datetime.now(timezone.utc)
        async with self.sessions.begin() as session:
            row = await session.scalar(select(VkTeamsNotification).where(
                VkTeamsNotification.bot_id == self.settings.bot_id,
                VkTeamsNotification.status.in_(("pending", "dispatching")), VkTeamsNotification.due_at <= now,
            ).order_by(VkTeamsNotification.due_at, VkTeamsNotification.notification_id).limit(1).with_for_update(skip_locked=True))
            if row is None:
                return None
            if row.status == "dispatching":
                row.status = "uncertain"
                VkTeamsAccounts(session, self.settings.bot_id).record(
                    "notification", "error", error_code="delivery_unconfirmed",
                )
                return None
            row.status, row.due_at = "dispatching", now + timedelta(minutes=2)
            row.attempts += 1
            return row.notification_id, row.link_id

    async def _deliver(self, api, key):
        bot_id = self.settings.bot_id
        async with self.sessions.begin() as session:
            delivery = await session.get(VkTeamsNotification, key, with_for_update=True)
            if delivery is None or delivery.status != "dispatching":
                return
            note = await session.get(TicketNotification, delivery.notification_id)
            link = await session.get(VkTeamsAccountLink, delivery.link_id, with_for_update={"read": True})
            if note is None or link is None or link.revoked_at is not None or note.actor_id != link.user_login:
                delivery.status = "skipped"
                return
            accounts = VkTeamsAccounts(session, bot_id)
            account = await accounts.resolve_link(link)
            ticket = await RequesterIdentityResolver(session).get_ticket(actor_id=link.user_login, ticket_id=note.ticket_id)
            payload = note.payload or {}
            visibility = "public" if note.event_type == "status_changed" else payload.get("visibility")
            if account is None or ticket is None or not is_public_update(note.event_type, visibility, payload):
                delivery.status = "skipped"
                return
            code = ticket.ticket_code or ticket.ticket_id
            text = f"Новое сообщение по обращению {code}."
            if note.event_type == "status_changed":
                status = payload.get("to_status") or payload.get("new_status") or ticket.status
                text = f"Статус обращения {code}: {requester_status_label_for_internal(status)}."
            else:
                body = await _support_message_text(session, ticket, payload)
                if body:
                    text = f"{code} {ticket.title}\n\nПоддержка: {body}"
            keyboard = _ticket_buttons(ticket)
            parts = list(chat_chunks(text))
            sent = 0
            try:
                for part in parts[:-1]:
                    await api.send_text(link.chat_id, part)
                    sent += 1
                await api.send_text(link.chat_id, parts[-1], keyboard=keyboard or None)
            except VkTeamsApiError as exc:
                error = str(exc)
                if sent:
                    delivery.status = "uncertain"
                    error = "delivery_partial"
                elif error == "http_429" and delivery.attempts < 4:
                    delivery.status = "pending"
                    delivery.due_at = datetime.now(timezone.utc) + timedelta(seconds=30 * delivery.attempts)
                else:
                    delivery.status = "uncertain" if error in {"network_error", "invalid_response"} or error.startswith("http_5") else "failed"
                accounts.record("notification", "error", user_login=link.user_login, error_code=error)
            else:
                delivery.status = "sent"
                accounts.record("notification", "success", user_login=link.user_login)
