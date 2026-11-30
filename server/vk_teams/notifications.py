"""Transactional VK Teams outbox for public requester updates."""

from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from sqlalchemy import BigInteger, literal, select
from sqlalchemy.dialects.postgresql import insert

from app.db.models import TicketNotification
from app.db.vk_teams_models import VkTeamsAccountLink, VkTeamsNotification
from requester.identity_service import RequesterIdentityResolver
from tickets.statuses import requester_status_label_for_internal
from vk_teams.accounts import VkTeamsAccounts
from vk_teams.api import VkTeamsApiError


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
            url = self.settings.origin + "/app/requester/tickets/" + quote(ticket.ticket_id, safe="")
            try:
                await api.send_text(link.chat_id, text, keyboard=[[{"text": "Открыть в Helpdesk", "url": url}]])
            except VkTeamsApiError as exc:
                error = str(exc)
                if error == "http_429" and delivery.attempts < 4:
                    delivery.status = "pending"
                    delivery.due_at = datetime.now(timezone.utc) + timedelta(seconds=30 * delivery.attempts)
                else:
                    delivery.status = "uncertain" if error in {"network_error", "invalid_response"} or error.startswith("http_5") else "failed"
                accounts.record("notification", "error", user_login=link.user_login, error_code=error)
            else:
                delivery.status = "sent"
                accounts.record("notification", "success", user_login=link.user_login)
