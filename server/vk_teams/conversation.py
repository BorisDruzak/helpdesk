"""Route private chat events under the current requester identity."""

import hashlib
import secrets
import uuid
from copy import deepcopy
from dataclasses import replace

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.db.vk_teams_models import VkTeamsConversation
from app.repos.request_scenario_repo import ScenarioAdminError
from app.repos.request_scenario_session_repo import SessionAccessError
from app.repos.ticket_events_repo import TicketEventsRepo
from auth.context import AuthContext, AuthType
from requester.identity_service import RequesterIdentityResolver
from tickets.handlers import _event_visible_to_requester, _serialize_message_for_requester
from tickets.request_scenario_runtime import ScenarioConflict, ScenarioInputError
from tickets.statuses import requester_status_label_for_internal
from vk_teams.accounts import VkTeamsAccounts
from vk_teams.api import VkTeamsApiError
from vk_teams.identity import VkTeamsIdentityRepo
from vk_teams.login_bot import VkReply, login_button, login_reply
from vk_teams.login_links import chat_login_request
from vk_teams.notifications import notification_ticket_command
from vk_teams.scenario_chat import PAGE_SIZE, Prompt, ScenarioChat, SubmissionBlocked, catalog_page
from vk_teams.scenario_input import AnswerFormatError
from web_api.requester_handlers import RequesterChannelContext, requester_ticket_actions, write_requester_ticket_message


MAIN_MENU = Prompt("Выберите действие.", (("Новое обращение", "/new"), ("Мои обращения", "/tickets"),
                                         ("Продолжить сценарий", "/resume"), ("Войти в Helpdesk", "/login")))
HISTORY_PAGE_SIZE = 4
HISTORY_PREVIEW_LENGTH = 850


def _ticket_name(ticket) -> str:
    return f"{ticket.ticket_code or ticket.ticket_id} {ticket.title}".strip()


def _message_line(message, content: str) -> str:
    author = "Поддержка" if message["direction"] == "from_agent" else "Заявитель"
    return f"{author}: {content}"


class ConversationChat:
    def __init__(self, session, account, conversation, settings, request_state, pushes):
        self.session, self.row, self.settings = session, conversation, settings
        self.state = deepcopy(conversation.state)
        self.request = RequesterChannelContext(AuthContext(account.user_login, "user", AuthType.VK_TEAMS), request_state)
        self.actor_id = account.user_login
        self.pushes = pushes
        self.scenario = ScenarioChat(self.request, session, conversation, self.state, origin=settings.origin)
        self.resolver = RequesterIdentityResolver(session, state=request_state)

    async def dispatch(self, event, api=None) -> VkReply:
        command = (event.text or "").strip()
        if event.callback_data is not None:
            callback = self.state.get("callbacks", {}).get(event.callback_data) or notification_ticket_command(event.callback_data)
            if callback is None:
                return VkReply(event.actor.chat_id, "Эта кнопка устарела. /menu покажет доступные действия.")
            command = callback
        elif command in self.state.get("action_numbers", {}):
            command = self.state["action_numbers"][command]
        if command == "/login":
            return await login_reply(replace(event, text="/login", callback_data=None),
                                     VkTeamsIdentityRepo(self.session, self.settings.bot_id), self.settings)
        try:
            if event.files and api is not None:
                prompt = await self.scenario.attach(api, event.files)
            else:
                prompt = await self._command(command, event.event_id)
        except SessionAccessError as exc:
            self._record_error(event, exc.code)
            self.row.scenario_session_id = None
            self.state.update(mode="menu", form={})
            prompt = Prompt("Сценарий недоступен или срок черновика истёк. Выберите тему через /new.")
        except ScenarioConflict:
            prompt = await self.scenario.handle("/resume")
        except ScenarioInputError as exc:
            labels = ", ".join(str(key) for key in list(exc.errors)[:5])
            prompt = Prompt(f"Проверьте ответы ({labels}). /resume покажет текущий шаг.")
        except SubmissionBlocked as exc:
            self._record_error(event, exc.code)
            prompt = Prompt(str(exc), (("Вернуться к сценарию", "/resume"),))
        except (ScenarioAdminError, VkTeamsApiError) as exc:
            code = exc.code if isinstance(exc, ScenarioAdminError) else str(exc)
            self._record_error(event, code)
            tip = "Допустимый размер файла — до 20 МБ." if code == "file_too_large" else "Проверьте файл и повторите отправку."
            prompt = Prompt(f"Не удалось прикрепить файл. {tip}")
        except ValidationError:
            prompt = Prompt("Не удалось проверить ответ. Проверьте его длину и формат.")
        except AnswerFormatError as exc:
            prompt = Prompt(str(exc))
        nonce = secrets.token_hex(7)
        buttons = prompt.actions if len(prompt.actions) <= 8 else ()
        text = prompt.text
        self.state["action_numbers"] = {}
        if prompt.actions and not buttons:
            self.state["action_numbers"] = {str(index): action for index, (_, action) in enumerate(prompt.actions, 1)}
            text += "\n\n" + "\n".join(f"{index}. {label}" for index, (label, _) in enumerate(prompt.actions, 1))
        callbacks = {f"{nonce}:{index}": command for index, (_, command) in enumerate(buttons)}
        self.state["callbacks"] = callbacks
        self.row.state = self.state
        keyboard = [[{"text": label[:64], "callbackData": key}] for (label, _), key in zip(buttons, callbacks)]
        return VkReply(event.actor.chat_id, text, keyboard or None)

    def _record_error(self, event, code: str) -> None:
        VkTeamsAccounts(self.session, self.settings.bot_id).record(
            "conversation", "error", user_login=self.actor_id, error_code=code, event_id=event.event_id,
        )

    async def _command(self, command: str, event_id: int) -> Prompt:
        mode = self.state.get("mode")
        if command in {"/start", "/menu", "/help", "/cancel"}:
            self.state["mode"] = "menu"
            return MAIN_MENU
        if command == "/new":
            return await catalog_page(self.session, self.state, page=0)
        if command == "/tickets":
            self.state.update(mode="tickets", ticket_page=0)
            return await self._tickets(0)
        if command == "/resume":
            return await self.scenario.handle(command)
        if command.startswith("/open "):
            return await self._open_ticket(command.removeprefix("/open "))
        if command.startswith(("/history ", "/message ")):
            action, raw_id = command.split(" ", 1)
            if not raw_id.isascii() or not raw_id.isdecimal() or len(raw_id) > 19 or not 0 < int(raw_id) <= 2**63 - 1:
                return Prompt("Сообщение недоступно.")
            return await self._ticket_history(self.state.get("ticket_id"), event_id=int(raw_id), detail=action == "/message")
        if command == "/reply" or command.startswith("/reply "):
            identifier = command.removeprefix("/reply ") if command.startswith("/reply ") else self.state.get("ticket_id")
            return await self._start_reply(identifier)
        if mode == "reply" and command:
            return await self._reply_to_ticket(command, event_id)
        if mode == "scenario":
            return await self.scenario.handle(command)
        if mode in {"catalog", "tickets"}:
            if command in {"/more", "/previous"}:
                shift = 1 if command == "/more" else -1
                if mode == "catalog":
                    return await catalog_page(self.session, self.state, page=self.state.get("catalog_page", 0) + shift)
                return await self._tickets(self.state.get("ticket_page", 0) + shift)
            choices = self.state.get("catalog_choices" if mode == "catalog" else "ticket_choices", [])
            if command.isascii() and command.isdecimal() and len(command) <= 2 and 1 <= int(command) <= len(choices):
                selection = choices[int(command) - 1]
                if mode == "catalog":
                    return await self.scenario.start(*selection)
                return await self._open_ticket(selection)
            return Prompt("Введите номер из списка. /menu покажет главное меню.")
        self.state["mode"] = "menu"
        return MAIN_MENU

    async def _tickets(self, page: int) -> Prompt:
        page = max(0, page)
        tickets = await self.resolver.list_tickets(
            actor_id=self.actor_id, limit=PAGE_SIZE + 1, offset=page * PAGE_SIZE,
        )
        if not tickets and page:
            previous = self.state.get("ticket_page", 0)
            return await self._tickets(previous if previous < page else 0)
        items = tickets[:PAGE_SIZE]
        self.state.update(mode="tickets", ticket_page=page, ticket_choices=[ticket.ticket_id for ticket in items])
        if not tickets:
            return Prompt("У вас пока нет обращений.", (("Новое обращение", "/new"),))
        lines = ["Ваши обращения. Введите номер, чтобы открыть."]
        for index, ticket in enumerate(items, 1):
            status = requester_status_label_for_internal(ticket.status)
            lines.append(f"{index}. {ticket.ticket_code or ''} {ticket.title} ({status})".strip())
        actions = []
        if page:
            actions.append(("Предыдущие", "/previous"))
        if len(tickets) > PAGE_SIZE:
            actions.append(("Следующие", "/more"))
        return Prompt("\n".join(lines), tuple(actions))

    async def _open_ticket(self, identifier: str) -> Prompt:
        return await self._ticket_history(identifier)

    async def _ticket_history(self, identifier: str | None, *, event_id: int | None = None, detail: bool = False) -> Prompt:
        ticket = await self.resolver.get_ticket(actor_id=self.actor_id, ticket_id=(identifier or "")[:80])
        if ticket is None:
            if self.state.get("mode") == "reply":
                self.state["mode"] = "menu"
            return Prompt("Обращение недоступно.")
        self.state.update(mode="ticket", ticket_id=ticket.ticket_id)
        repo = TicketEventsRepo(self.session)
        anchor = await repo.get_event_by_id(ticket.ticket_id, event_id) if event_id is not None else None
        if event_id is not None and (anchor is None or anchor.event_type != "chat_message" or not _event_visible_to_requester(anchor)):
            return Prompt("Сообщение недоступно.")
        status = requester_status_label_for_internal(ticket.status)
        lines = [_ticket_name(ticket), f"Статус: {status}"]
        actions = []
        if detail:
            events = [anchor]
        else:
            events = await repo.get_recent_timeline_events(
                ticket.ticket_id, limit=HISTORY_PAGE_SIZE + 1, chat_visibility="public", before=anchor,
            )
            if len(events) > HISTORY_PAGE_SIZE:
                events = events[-HISTORY_PAGE_SIZE:]
                actions.append(("Более ранние сообщения", f"/history {events[0].id}"))
        if anchor is not None:
            actions.append(("Последние сообщения", "/open " + ticket.ticket_id))
        for index, event in enumerate(events, 1):
            if not _event_visible_to_requester(event):
                continue
            message = _serialize_message_for_requester(event, ticket=ticket)
            content = message["text"] or ("Вложение в Helpdesk" if message["attachments"] else "")
            if content:
                if not detail and len(content) > HISTORY_PREVIEW_LENGTH:
                    content = content[:HISTORY_PREVIEW_LENGTH] + "…"
                    actions.append((f"Читать сообщение {index} целиком", f"/message {event.id}"))
                lines.append(_message_line(message, content))
        if requester_ticket_actions(ticket)["can_send_message"]:
            actions.append(("Написать ответ", "/reply"))
        actions.append(("Все обращения", "/tickets"))
        return Prompt("\n\n".join(lines), tuple(actions))

    async def _start_reply(self, identifier: str | None) -> Prompt:
        ticket = await self.resolver.get_ticket(actor_id=self.actor_id, ticket_id=(identifier or "")[:80])
        if ticket is None or not requester_ticket_actions(ticket)["can_send_message"]:
            if self.state.get("mode") == "reply":
                self.state["mode"] = "menu"
            return Prompt("Обращение недоступно для ответа.", (("Выбрать обращение", "/tickets"),))
        self.state.update(mode="reply", ticket_id=ticket.ticket_id)
        name = _ticket_name(ticket)
        return Prompt(f"Вы пишете по обращению {name}.\nНапишите сообщение.",
                      (("Выбрать другое обращение", "/tickets"), ("Закончить переписку", "/cancel")))

    async def _reply_to_ticket(self, body: str, event_id: int) -> Prompt:
        identifier = self.state["ticket_id"]
        ticket = await self.resolver.get_ticket(actor_id=self.actor_id, ticket_id=identifier)
        if ticket is None:
            self.state["mode"] = "menu"
            return Prompt("Обращение недоступно.", (("Выбрать обращение", "/tickets"),))
        raw = (f"vk-teams:{self.settings.bot_id}:{event_id}").encode()
        message_id = str(uuid.UUID(bytes=hashlib.sha256(raw).digest()[:16], version=4))
        response = await write_requester_ticket_message(
            self.request, identifier, {"text": body, "message_id": message_id}, pushes=self.pushes, session=self.session,
        )
        if response.status >= 400:
            self.state["mode"] = "ticket"
            return Prompt("Ответ недоступен. Откройте обращение и проверьте его статус.", (("Открыть обращение", "/open " + identifier),))
        name = _ticket_name(ticket)
        return Prompt(f"Ответ отправлен.\nВы пишете по обращению {name}.",
                      (("Открыть переписку", "/open " + identifier), ("Выбрать другое обращение", "/tickets"),
                       ("Закончить переписку", "/cancel")))


async def conversation_reply(event, session, settings, request_state, pushes, api=None) -> VkReply | None:
    actor = event.actor
    if actor is None:
        return None
    identities = VkTeamsIdentityRepo(session, settings.bot_id)
    if not event.files and chat_login_request(event) is not None:
        return await login_reply(event, identities, settings)
    accounts = VkTeamsAccounts(session, settings.bot_id)
    link = await accounts.active_link(actor, lock=True)
    account = await accounts.resolve_link(link) if link is not None else None
    if link is None or account is None:
        return VkReply(actor.chat_id, "Для работы с обращениями подключите аккаунт Helpdesk.", login_button())
    await session.execute(insert(VkTeamsConversation).values(link_id=link.id).on_conflict_do_nothing())
    row = await session.scalar(select(VkTeamsConversation).where(VkTeamsConversation.link_id == link.id).with_for_update())
    return await ConversationChat(session, account, row, settings, request_state, pushes).dispatch(event, api)
