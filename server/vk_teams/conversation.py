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
from vk_teams.api import VkTeamsApiError, chat_chunks
from vk_teams.identity import VkTeamsIdentityRepo
from vk_teams.login_bot import VkReply, login_button, login_reply
from vk_teams.login_links import chat_login_request
from vk_teams.notifications import notification_ticket_command, resolution_buttons
from vk_teams.presentation import (
    CANCEL_CREATION, CREATION_HINT, CREATION_MODES, MENU, MENU_HINT, REQUESTER_TICKET_PATH,
    navigation_button, ticket_web_action,
)
from vk_teams.scenario_chat import (
    CATALOG_ACTIONS, CATALOG_CHOICES, Prompt, ScenarioChat, SubmissionBlocked, catalog_page, unlisted_topic,
)
from vk_teams.scenario_input import AnswerFormatError
from vk_teams.ticket_files import public_message_files, save_reply_file
from web_api.requester_handlers import (
    RequesterChannelContext,
    close_requester_ticket,
    reopen_requester_ticket,
    requester_ticket_actions,
    write_requester_ticket_message,
)


MAIN_MENU = Prompt(
    "Выберите действие.\n\n«Новое обращение» создаёт заявку. В «Моих обращениях» можно найти ответ поддержки.",
    (("Новое обращение", "/new"), ("Мои обращения", "/tickets")),
)
BUTTON_TEXT_LIMIT = 64
HISTORY_PAGE_SIZE = 4
HISTORY_PREVIEW_LENGTH = 850
TICKET_PAGE_SIZE = 3
TICKET_SEARCH_ACTIONS = (("Общий список", "/all-tickets"), ("Нет моего обращения", "/new"))
CATALOG_BUTTON_PAIRS = {("/previous", "/more"), ("/catalog", "/unlisted")}


def _ticket_name(ticket) -> str:
    return f"{ticket.ticket_code or ticket.ticket_id} {ticket.title}".strip()


def _message_line(message, content: str) -> str:
    author = "Поддержка" if message["direction"] == "from_agent" else "Заявитель"
    separator = "\n" if "\n" in content else " "
    return f"{author}:{separator}{content}"


def _shorten_label(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _draft_button_label(topic: str, step: str) -> str:
    topic, step = " ".join(topic.split()), " ".join(step.split())
    prefix, separator = "Черновик: ", " · "
    if not step or topic == step:
        return _shorten_label(prefix + topic, BUTTON_TEXT_LIMIT)
    budget = BUTTON_TEXT_LIMIT - len(prefix) - len(separator)
    topic = _shorten_label(topic, budget - min(len(step), 15))
    return prefix + topic + separator + _shorten_label(step, budget - len(topic))


class ConversationChat:
    def __init__(self, session, account, conversation, settings, request_state, pushes):
        self.session, self.row, self.settings = session, conversation, settings
        self.state = deepcopy(conversation.state)
        self.request = RequesterChannelContext(AuthContext(account.user_login, "user", AuthType.VK_TEAMS), request_state)
        self.actor_id = account.user_login
        self.browser_login_enabled = account.password_login_enabled
        self.pushes = pushes
        self.scenario = ScenarioChat(self.request, session, conversation, self.state, origin=settings.origin)
        self.resolver = RequesterIdentityResolver(session, state=request_state)

    async def dispatch(self, event, api=None) -> VkReply:
        mode = self.state.get("mode")
        command = (event.text or "").strip()
        if event.callback_data is not None:
            callback = self.state.get("callbacks", {}).get(event.callback_data) or notification_ticket_command(event.callback_data)
            if callback is None:
                creating = mode in CREATION_MODES
                hint = CREATION_HINT if creating else MENU_HINT
                return VkReply(event.actor.chat_id, f"Эта кнопка устарела.\n\n{hint}", navigation_button(creating=creating),
                               screen_link_id=self.row.link_id)
            command = callback
        elif command in self.state.get("action_numbers", {}):
            command = self.state["action_numbers"][command]
        if command == "/login":
            return await login_reply(replace(event, text="/login", callback_data=None),
                                     VkTeamsIdentityRepo(self.session, self.settings.bot_id), self.settings)
        turn_page = not event.files and command in {"/screen-prev", "/screen-next"} and self.state.get("screen_pages")
        turn_buttons = not event.files and command in {"/buttons-prev", "/buttons-next"} and self.state.get("button_pages")
        try:
            if turn_buttons:
                saved = self.state["button_pages"]
                prompt = Prompt(saved["text"], tuple(tuple(action) for action in saved["actions"]))
            elif turn_page:
                prompt = self._screen_page(-1 if command == "/screen-prev" else 1)
            elif event.files and api is not None and mode == "reply":
                prompt = (await self._reply_to_ticket(command, event.event_id, api=api, file_id=event.files[0])
                          if len(event.files) == 1 else Prompt("Отправляйте по одному файлу в сообщении."))
            elif event.files and api is not None and mode in CREATION_MODES:
                prompt = await self.scenario.attach(api, event.files)
            elif event.callback_data is not None and command.startswith("/resolution "):
                prompt = await self._resolution_decision(command)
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
            prompt = await self.scenario.handle("/resume")
            prompt = replace(prompt, text=f"{exc}\n\n{prompt.text}")
        creating = self.state.get("mode") in CREATION_MODES
        hint = CREATION_HINT if creating else MENU_HINT
        is_home = prompt.actions == MAIN_MENU.actions
        if is_home and (draft := await self.scenario.draft_details()) is not None:
            prompt = replace(prompt, actions=prompt.actions + ((_draft_button_label(*draft), "/resume"),))
        if not turn_page and not turn_buttons:
            parts = list(chat_chunks(prompt.text, limit=3200))
            if len(parts) > 1:
                self.state["screen_pages"] = {"parts": parts, "page": 0, "actions": prompt.actions}
                first = self._screen_page(0)
                prompt = Prompt(first.text, first.actions, prompt.files)
            else:
                self.state.pop("screen_pages", None)
        nonce = secrets.token_hex(7)
        navigation = None if is_home else CANCEL_CREATION if creating else MENU
        buttons = self._button_page(prompt, command if turn_buttons else None, navigation)
        self.state["action_numbers"] = {}
        callbacks = {}
        keyboard = []
        is_catalog = self.state.get("mode") == "catalog"
        previous_action = None
        for index, (label, action) in enumerate(buttons):
            if action.startswith(REQUESTER_TICKET_PATH):
                button = {"text": label, "url": self.settings.origin + action}
            else:
                key = f"{nonce}:{index}"
                callbacks[key] = action
                button = {"text": label[:BUTTON_TEXT_LIMIT], "callbackData": key}
            if is_catalog and action.partition(" ")[0] in CATALOG_CHOICES:
                button["style"] = "primary"
            if is_catalog and (previous_action, action) in CATALOG_BUTTON_PAIRS:
                keyboard[-1].append(button)
            else:
                keyboard.append([button])
            previous_action = action
        self.state["callbacks"] = callbacks
        self.row.state = self.state
        if is_home:
            keyboard.append([{"text": "Открыть веб-версию", "url": self.settings.origin + "/app"}])
            if self.browser_login_enabled:
                keyboard.append([{"text": "Получить ссылку для входа", "callbackData": "login"}])
            text = f"Вы вошли в бот под аккаунтом Helpdesk {self.actor_id}.\n\n{prompt.text}"
        else:
            text = f"{prompt.text}\n\n{hint}"
        return VkReply(event.actor.chat_id, text, keyboard or None, prompt.files, self.row.link_id)

    def _button_page(self, prompt, command, navigation):
        pinned = tuple(action for action in prompt.actions if action in CATALOG_ACTIONS + TICKET_SEARCH_ACTIONS)
        fixed = pinned + ((navigation,) if navigation else ())
        actions = tuple(action for action in prompt.actions if action not in (*pinned, MENU, CANCEL_CREATION))
        if len(actions) + len(fixed) <= 8:
            self.state.pop("button_pages", None)
            return actions + fixed
        size = 6 - len(fixed)
        page = 0
        if command is not None:
            prior = self.state["button_pages"]["page"]
            page = min(max(0, prior + (1 if command == "/buttons-next" else -1)), (len(actions) - 1) // size)
        self.state["button_pages"] = {"page": page, "actions": prompt.actions, "text": prompt.text}
        total = len(actions)
        actions = actions[page * size:(page + 1) * size]
        if page:
            actions += (("Предыдущие кнопки", "/buttons-prev"),)
        if (page + 1) * size < total:
            actions += (("Ещё кнопки", "/buttons-next"),)
        return actions + fixed

    def _screen_page(self, step: int) -> Prompt:
        state = self.state["screen_pages"]
        parts = state["parts"]
        page = min(len(parts) - 1, max(0, state["page"] + step))
        state["page"] = page
        actions = tuple(tuple(action) for action in state["actions"])
        if page:
            actions += (("Назад по сообщению", "/screen-prev"),)
        if page + 1 < len(parts):
            actions += (("Далее по сообщению", "/screen-next"),)
        return Prompt(f"{parts[page]}\n\nЧасть {page + 1}/{len(parts)}", actions)

    def _record_error(self, event, code: str) -> None:
        VkTeamsAccounts(self.session, self.settings.bot_id).record(
            "conversation", "error", user_login=self.actor_id, error_code=code, event_id=event.event_id,
        )

    async def _command(self, command: str, event_id: int) -> Prompt:
        mode = self.state.get("mode")
        if command == "/cancel-create" and mode in CREATION_MODES:
            self.state["mode"] = "menu"
            return replace(MAIN_MENU, text=f"Создание остановлено.\n\n{MAIN_MENU.text}")
        if command in {"/start", "/menu", "/help", "/cancel", "/cancel-create"}:
            self.state["mode"] = "menu"
            return MAIN_MENU
        if command in {"/new", "/catalog"}:
            return await catalog_page(self.session, self.state, page=0, query="", reset=True)
        if command == "/unlisted":
            target = await unlisted_topic(self.session)
            if target:
                return await self.scenario.start(*target)
            return Prompt("Общий сценарий пока недоступен. Выберите тему из каталога.", (("Общий список", "/catalog"),))
        if command.startswith("/search "):
            return await catalog_page(self.session, self.state, page=0, query=command.removeprefix("/search "),
                                      reset=mode != "catalog")
        if command in {"/tickets", "/all-tickets"}:
            self.state["ticket_query"] = ""
            return await self._tickets(0)
        if command == "/resume":
            return await self.scenario.handle(command)
        if command.startswith("/open "):
            return await self._open_ticket(command.removeprefix("/open "))
        if command.startswith(("/history ", "/message ")):
            action, raw_id, *target = command.split(" ", 2)
            if not raw_id.isascii() or not raw_id.isdecimal() or len(raw_id) > 19 or not 0 < int(raw_id) <= 2**63 - 1:
                return Prompt("Сообщение недоступно.")
            identifier = target[0] if action == "/message" and target else self.state.get("ticket_id")
            return await self._ticket_history(identifier, event_id=int(raw_id), detail=action == "/message")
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
                    return await catalog_page(self.session, self.state, page=self.state.get("catalog_page", 0) + shift,
                                              paginate=True)
                return await self._tickets(self.state.get("ticket_page", 0) + shift)
            if mode == "catalog":
                action, _, index = command.partition(" ")
                if command in {"/refine", "/search-results"}:
                    return await catalog_page(self.session, self.state, page=0, choice=[command])
                if action in CATALOG_CHOICES:
                    choices = self.state.get("catalog_choices", [])
                    if len(index) == 1 and index.isascii() and index.isdecimal() and int(index) < len(choices):
                        choice = choices[int(index)]
                        if choice[0] == action == "/topic":
                            return await self.scenario.start(*choice[1:])
                        if choice[0] == action:
                            return await catalog_page(self.session, self.state, page=0, choice=choice)
                    return await catalog_page(self.session, self.state, page=0, paginate=True)
                if command and not command.startswith("/"):
                    return await catalog_page(self.session, self.state, page=0, query=command)
                return await catalog_page(self.session, self.state, page=0, query="")
            if command and not command.startswith("/"):
                self.state["ticket_query"] = command[:120]
                return await self._tickets(0)
            return await self._tickets(self.state.get("ticket_page", 0))
        self.state["mode"] = "menu"
        return MAIN_MENU

    async def _tickets(self, page: int) -> Prompt:
        query = self.state.get("ticket_query", "")
        page = max(0, page)
        size = TICKET_PAGE_SIZE
        tickets = await self.resolver.list_tickets(
            actor_id=self.actor_id, limit=size + 1, offset=page * size, query=query, include_closed=False,
        )
        if not tickets and page:
            previous = self.state.get("ticket_page", 0)
            return await self._tickets(previous if previous < page else 0)
        items = tickets[:size]
        self.state.update(mode="tickets", ticket_page=page)
        if not tickets:
            return Prompt("По запросу ничего не найдено." if query else "У вас пока нет открытых обращений.",
                          TICKET_SEARCH_ACTIONS)
        actions = [(_ticket_name(ticket), "/open " + ticket.ticket_id) for ticket in items]
        if page:
            actions.append(("Предыдущие", "/previous"))
        if len(tickets) > size:
            actions.append(("Следующие", "/more"))
        return Prompt("Выберите обращение или введите часть названия для поиска.", tuple(actions) + TICKET_SEARCH_ACTIONS)

    async def _open_ticket(self, identifier: str) -> Prompt:
        return await self._ticket_history(identifier)

    async def _resolution_decision(self, command: str) -> Prompt:
        _, decision, ticket_id, version = command.split()
        if decision == "c":
            action, data = close_requester_ticket, {}
            note = "Решение подтверждено. Обращение закрыто."
        else:
            action, data = reopen_requester_ticket, {"reason_code": "not_resolved"}
            note = "Обращение возвращено в работу."
        async with self.session.begin_nested() as transaction:
            response = await action(
                self.request, ticket_id, data, session=self.session, pushes=self.pushes,
                expected_resolution=version,
            )
            if response.status >= 400:
                await transaction.rollback()
        if response.status == 404:
            return Prompt("Обращение недоступно.")
        if response.status >= 400:
            note = "Решение изменилось или действие недоступно. Проверьте текущий статус."
        history = await self._ticket_history(ticket_id)
        return replace(history, text=f"{note}\n\n{history.text}")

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
        actions = [(label, notification_ticket_command(callback)) for label, callback in resolution_buttons(ticket)]
        actions.append(ticket_web_action(ticket))
        files = ()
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
            has_files = bool(message["attachments"] or message["attachment_refs"])
            content = message["text"] or ("Вложение" if has_files else "")
            if content:
                if not detail and len(content) > HISTORY_PREVIEW_LENGTH:
                    content = content[:HISTORY_PREVIEW_LENGTH] + "…"
                if not detail and (has_files or len(message["text"]) > HISTORY_PREVIEW_LENGTH):
                    title = f"Сообщение {index} и вложения" if has_files else f"Читать сообщение {index} целиком"
                    actions.append((title, f"/message {event.id}"))
                if detail and has_files:
                    files = await public_message_files(self.session, ticket, message)
                    if not files:
                        content += "\nВложения недоступны в чате."
                lines.append(_message_line(message, content))
        if requester_ticket_actions(ticket)["can_send_message"]:
            actions.append(("Написать ответ", "/reply"))
        actions.append(("Найти обращение", "/tickets"))
        return Prompt("\n\n".join(lines), tuple(actions), files)

    async def _start_reply(self, identifier: str | None) -> Prompt:
        ticket = await self.resolver.get_ticket(actor_id=self.actor_id, ticket_id=(identifier or "")[:80])
        if ticket is None or not requester_ticket_actions(ticket)["can_send_message"]:
            if self.state.get("mode") == "reply":
                self.state["mode"] = "menu"
            return Prompt("Обращение недоступно для ответа.", (("Выбрать обращение", "/tickets"),))
        self.state.update(mode="reply", ticket_id=ticket.ticket_id)
        name = _ticket_name(ticket)
        instruction = "Напишите сообщение или прикрепите файл." if requester_ticket_actions(ticket)["can_attach_files"] else "Напишите сообщение."
        return Prompt(f"Вы пишете по обращению {name}.\n{instruction}",
                      (("Выбрать другое обращение", "/tickets"), ("Закончить переписку", "/cancel")))

    async def _reply_to_ticket(self, body: str, event_id: int, *, api=None, file_id=None) -> Prompt:
        identifier = self.state["ticket_id"]
        ticket = await self.resolver.get_ticket(actor_id=self.actor_id, ticket_id=identifier)
        if ticket is None:
            self.state["mode"] = "menu"
            return Prompt("Обращение недоступно.", (("Выбрать обращение", "/tickets"),))
        raw = (f"vk-teams:{self.settings.bot_id}:{event_id}").encode()
        message_id = str(uuid.UUID(bytes=hashlib.sha256(raw).digest()[:16], version=4))
        data = {"text": body, "message_id": message_id}
        if file_id is None:
            response = await write_requester_ticket_message(
                self.request, identifier, data, pushes=self.pushes, session=self.session,
            )
        else:
            await TicketEventsRepo(self.session).get_ticket(identifier, for_update=True)
            current = await self.resolver.get_ticket(actor_id=self.actor_id, ticket_id=identifier)
            if current is None or not requester_ticket_actions(current)["can_attach_files"]:
                return Prompt(f"К обращению {_ticket_name(ticket)} нельзя добавить файл.",
                              (("Открыть переписку", "/open " + identifier),))
            path = None
            try:
                async with self.session.begin_nested() as upload:
                    artifact_id, path = await save_reply_file(
                        self.session, current, api, file_id, requester_login=self.actor_id,
                    )
                    data["attachment_refs"] = [artifact_id]
                    response = await write_requester_ticket_message(
                        self.request, identifier, data, pushes=self.pushes, session=self.session,
                    )
                    if response.status >= 400:
                        await upload.rollback()
                        path.unlink(missing_ok=True)
            except BaseException:
                if path is not None:
                    path.unlink(missing_ok=True)
                raise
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
        if settings.link_handoff_enabled:
            return await login_reply(event, identities, settings)
        return VkReply(actor.chat_id, "Для работы с обращениями подключите аккаунт Helpdesk.\n\n"
                       "Нажмите «Войти в Helpdesk» и подтвердите вход по ссылке.", login_button())
    await session.execute(insert(VkTeamsConversation).values(link_id=link.id).on_conflict_do_nothing())
    row = await session.scalar(select(VkTeamsConversation).where(VkTeamsConversation.link_id == link.id).with_for_update())
    return await ConversationChat(session, account, row, settings, request_state, pushes).dispatch(event, api)
