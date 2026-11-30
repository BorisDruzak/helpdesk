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
from tickets.requester_policy import requester_resolution_version, requester_ticket_actions
from tickets.statuses import requester_status_label_for_internal
from vk_teams.accounts import VkTeamsAccounts
from vk_teams.api import VkTeamsApiError, chat_chunks
from vk_teams.presentation import CANCEL_CREATION_CALLBACK, CREATION_MODES, MENU_CALLBACK, MENU_HINT, navigation_button
from vk_teams.screens import get_chat_screen, update_chat_screen
from vk_teams.ticket_files import public_message_files


_TICKET_ACTION = re.compile(r"ticket:(open|reply):([A-Za-z0-9_-]{1,40})")
_MESSAGE_ACTION = re.compile(r"m:([A-Za-z0-9_-]{1,40}):([0-9]{1,19})")
_RESOLUTION_ACTION = re.compile(r"r:([cn]):([A-Za-z0-9_-]{1,40}):([a-f0-9]{16})")
_SCREEN_ACTIONS = {
    "screen:tickets": "/tickets", "screen:resume": "/resume", "screen:search": "/new",
    "screen:next": "/screen-next", MENU_CALLBACK: "/menu", CANCEL_CREATION_CALLBACK: "/cancel-create",
}


def notification_ticket_command(callback_data: str) -> str | None:
    match = _TICKET_ACTION.fullmatch(callback_data)
    if match:
        return f"/{match[1]} {match[2]}"
    resolution = _RESOLUTION_ACTION.fullmatch(callback_data)
    if resolution:
        return f"/resolution {resolution[1]} {resolution[2]} {resolution[3]}"
    message = _MESSAGE_ACTION.fullmatch(callback_data)
    return f"/message {message[2]} {message[1]}" if message else _SCREEN_ACTIONS.get(callback_data)


def resolution_buttons(ticket) -> list[tuple[str, str]]:
    version = requester_resolution_version(ticket)
    if version is None:
        return []
    actions = requester_ticket_actions(ticket)
    buttons = []
    for action, permission, label in (
        ("c", "can_confirm_solution", "Подтвердить и закрыть"),
        ("n", "can_reopen", "Решение не помогло"),
    ):
        callback = f"r:{action}:{ticket.ticket_id}:{version}"
        if actions[permission] and _RESOLUTION_ACTION.fullmatch(callback):
            buttons.append((label, callback))
    return buttons


def _ticket_buttons(ticket) -> list[list[dict[str, str]]]:
    identifier = ticket.ticket_id
    open_action = f"ticket:open:{identifier}"
    if not notification_ticket_command(open_action):
        return []
    rows = [[{"text": "Открыть переписку", "callbackData": open_action}]]
    rows.extend([{"text": label, "callbackData": callback}] for label, callback in resolution_buttons(ticket))
    if requester_ticket_actions(ticket)["can_send_message"]:
        rows.append([{"text": "Ответить", "callbackData": f"ticket:reply:{identifier}"}])
    return rows


async def _support_message(session, ticket, payload: dict) -> dict | None:
    event_id = payload.get("source_event_id")
    if not isinstance(event_id, int) or isinstance(event_id, bool) or event_id <= 0:
        return None
    event = await TicketEventsRepo(session).get_event_by_id(ticket.ticket_id, event_id)
    if (event is None or event.event_type != "chat_message" or (event.payload or {}).get("visibility") != "public"
            or not _event_visible_to_requester(event)):
        return None
    message = _serialize_message_for_requester(event, ticket=ticket)
    return message if message["direction"] == "from_agent" else None


async def _reply_notification(session, ticket, message: dict, keyboard: list) -> str:
    code = ticket.ticket_code or ticket.ticket_id
    status = requester_status_label_for_internal(ticket.status)
    body = message["text"] or "Отправлено вложение."
    text = f"Новое сообщение по обращению {code}\n{ticket.title}\nСтатус: {status}\n\nПоддержка: {body}"
    files = await public_message_files(session, ticket, message)
    if files:
        text += "\n\nВложения: " + ", ".join(item.name for item in files)
    parts = chat_chunks(text, limit=3200)
    preview = next(parts)
    truncated = next(parts, None) is not None
    if truncated or files:
        callback = f"m:{ticket.ticket_id}:{message['event_id']}"
        if notification_ticket_command(callback):
            label = "Полный ответ и вложения" if truncated and files else (
                "Открыть сообщение целиком" if truncated else "Получить вложения"
            )
            keyboard.append([{"text": label, "callbackData": callback}])
    preview = preview.rstrip() + "…" if truncated else preview
    return f"{preview}\n\n{MENU_HINT}"


async def _screen_context(resolver, screen, login: str, keyboard: list) -> str:
    state = screen.state or {}
    mode = state.get("mode")
    keyboard.append([{"text": "Мои обращения", "callbackData": "screen:tickets"}])
    if mode in {"reply", "ticket"}:
        ticket = await resolver.get_ticket(actor_id=login, ticket_id=state.get("ticket_id") or "")
        if ticket is not None:
            name = f"{ticket.ticket_code or ticket.ticket_id} {ticket.title}".strip()
            return f"Вы пишете по обращению {name}.\n\n" if mode == "reply" else f"Открыто обращение {name}.\n\n"
    return ""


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
            resolver = RequesterIdentityResolver(session)
            ticket = await resolver.get_ticket(actor_id=link.user_login, ticket_id=note.ticket_id)
            payload = note.payload or {}
            visibility = "public" if note.event_type == "status_changed" else payload.get("visibility")
            if account is None or ticket is None or not is_public_update(note.event_type, visibility, payload):
                delivery.status = "skipped"
                return
            code = ticket.ticket_code or ticket.ticket_id
            keyboard = _ticket_buttons(ticket)
            is_reply = note.event_type == "chat_message"
            if is_reply:
                message = await _support_message(session, ticket, payload)
                if message is None:
                    delivery.status = "skipped"
                    return
                text = await _reply_notification(session, ticket, message, keyboard)
            else:
                status = payload.get("to_status") or payload.get("new_status") or ticket.status
                text = f"Статус обращения {code}: {requester_status_label_for_internal(status)}."
            try:
                if is_reply:
                    await api.send_text(link.chat_id, text, keyboard=keyboard + navigation_button())
                else:
                    await self._update_status_screen(api, session, link, resolver, text, keyboard)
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

    @staticmethod
    async def _update_status_screen(api, session, link, resolver, text, keyboard):
        screen = await get_chat_screen(session, link.id)
        if screen.state.get("mode") in CREATION_MODES:
            await api.send_text(link.chat_id, f"{text}\n\n{MENU_HINT}", keyboard=keyboard + navigation_button())
            return
        context = await _screen_context(resolver, screen, link.user_login, keyboard)
        parts = list(chat_chunks(context + text, limit=3200))
        rendered = parts[0] + f"\n\n{MENU_HINT}"
        pages = None
        if len(parts) > 1:
            pages = {"parts": parts, "page": 0, "actions": [
                (button["text"], notification_ticket_command(button["callbackData"]))
                for row in keyboard for button in row
            ]}
            keyboard.append([{"text": "Далее по сообщению", "callbackData": "screen:next"}])
            rendered += f"\n\nЧасть 1/{len(parts)}"
        await update_chat_screen(api, link.chat_id, screen, rendered, keyboard=keyboard + navigation_button())
        state = dict(screen.state or {})
        if pages:
            state["screen_pages"] = pages
        else:
            state.pop("screen_pages", None)
        screen.state = state
