"""VK prompts for the published requester scenario runtime."""

import json
from dataclasses import dataclass
from urllib.parse import urlencode

from aiohttp import web

from app.repos.request_scenario_session_repo import RequestScenarioSessionRepo
from tickets.service_catalog_runtime import ServiceCatalogRuntimeResolver
from tickets.service_catalog_search import search_public_catalog
from vk_teams.api import VkTeamsFile
from vk_teams.scenario_input import input_options, parse_answer
from vk_teams.scenario_files import scenario_materials, upload_scenario_file
from web_api.dto.request_scenario import ScenarioAnswerRequest
from web_api.dto.request_scenario_session import SessionBack, SessionSubmit
from web_api.request_scenario_submit import submit_scenario


PAGE_SIZE = 8
CHOICE_PAGE_SIZE = 6


@dataclass(frozen=True)
class Prompt:
    text: str
    actions: tuple[tuple[str, str], ...] = ()
    files: tuple[VkTeamsFile, ...] = ()


class SubmissionBlocked(ValueError):
    def __init__(self, response: web.Response):
        body = json.loads(response.body)
        self.code = body.get("error_code", "SUBMISSION_BLOCKED")
        super().__init__(body.get("error") or "Не удалось создать обращение. Проверьте данные или откройте Helpdesk.")


def topic_search_prompt(state: dict) -> Prompt:
    state.update(mode="catalog", catalog_query="", catalog_page=0, catalog_choices=[])
    return Prompt("Введите тему обращения или опишите проблему. Например, «принтер не печатает».")


async def catalog_page(session, state: dict, *, page: int, query: str | None = None) -> Prompt:
    query = state.get("catalog_query", "") if query is None else query.strip()
    if not query:
        return topic_search_prompt(state)
    if len(query) > 200:
        return Prompt("Сократите запрос до 200 символов.")
    catalog = await ServiceCatalogRuntimeResolver(session).current_catalog_for_requester()
    guided = {offering["full_code"]: offering for service in catalog["services"] for offering in service["offerings"]
              if offering["guided_scenario_enabled"]}
    found = search_public_catalog(catalog, query, limit=50)
    matches = {}
    for hit in found["results"]:
        code = hit["offering_full_code"]
        if code not in guided:
            continue
        entries = guided[code]["catalog_items"] if hit["result_kind"] == "service" else [hit]
        for item in entries:
            matches.setdefault((code, item.get("entry_point_key")), item["title"])
    choices = list(matches.items())
    page = min(max(page, 0), max(0, (len(choices) - 1) // CHOICE_PAGE_SIZE))
    window = choices[page * CHOICE_PAGE_SIZE:(page + 1) * CHOICE_PAGE_SIZE]
    state.update(mode="catalog", catalog_query=query, catalog_page=page, catalog_choices=[list(key) for key, _ in window])
    if not choices:
        return Prompt("Ничего не найдено. Попробуйте другие слова.")
    actions = [(title, f"/topic {index}") for index, (_, title) in enumerate(window)]
    if page:
        actions.append(("Предыдущие темы", "/previous"))
    if (page + 1) * CHOICE_PAGE_SIZE < len(choices):
        actions.append(("Следующие темы", "/more"))
    return Prompt(f"Найдено тем: {len(choices)}. Нажмите на подходящую или введите новый запрос.", tuple(actions))


def _document_text(document) -> str:
    if not isinstance(document, dict):
        return ""
    return (document.get("text") or "") + ("\n" if document.get("type") == "hardBreak" else "") + "".join(
        _document_text(part) + ("\n" if part.get("type") in {"paragraph", "heading", "listItem"} else "")
        for part in document.get("content", [])
    )


def _options_prompt(field: dict, page: int) -> str:
    options = input_options(field)
    if not options:
        return "Доступных вариантов нет."
    offset = page * PAGE_SIZE
    details = [f"{index}. {label}" for index, (label, _) in enumerate(options[offset:offset + PAGE_SIZE], offset + 1)]
    details.append("Введите номера через запятую." if field["type"] == "multi_select" else "Введите номер варианта.")
    if offset + PAGE_SIZE < len(options):
        details.append("/more — следующие варианты")
    if offset:
        details.append("/previous — предыдущие варианты")
    return "\n".join(details)


class ScenarioChat:
    def __init__(self, request, session, conversation, state: dict, *, origin: str):
        self.request = request
        self.repo = RequestScenarioSessionRepo(session, request.auth_context)
        self.conversation = conversation
        self.state = state
        self.origin = origin

    async def start(self, offering: str, entry_point: str | None) -> Prompt:
        view = await self.repo.start(offering, entry_point)
        self.conversation.scenario_session_id = view["id"]
        self.state.pop("form", None)
        params = {"offering": offering}
        if entry_point:
            params["entry"] = entry_point
        self.state["scenario_url"] = self.origin + "/app/requester/new?" + urlencode(params)
        return await self._render(view)

    async def attach(self, api, files: tuple[str, ...]) -> Prompt:
        identifier = self.conversation.scenario_session_id
        form = self.state.get("form") or {}
        if self.state.get("mode") != "scenario" or not identifier or not form.get("field"):
            return Prompt("Откройте вопрос с текстовым полем и отправьте файл ещё раз.")
        if len(files) != 1:
            return Prompt("Отправляйте по одному файлу на сообщение.")
        row, runtime = await self.repo.load(identifier)
        if self.state.get("scenario_step") != [row.revision, row.current_block_id]:
            return await self.handle("/resume")
        answers = ScenarioAnswerRequest(expected_block_id=row.current_block_id, revision=row.revision, answers=form["answers"])
        name = await upload_scenario_file(api, self.repo, row, runtime, answers, form["field"], files[0])
        prompt = await self.handle("/resume")
        return Prompt(f"Прикреплён файл {name}.\n\n{prompt.text}", prompt.actions)

    async def handle(self, command: str) -> Prompt:
        identifier = self.conversation.scenario_session_id
        if identifier is None:
            return Prompt("Нет начатого сценария. Выберите тему командой /new.")
        view = await self.repo.read(identifier)
        identity = [view["revision"], view["block"]["id"]]
        if command == "/resume" or self.state.get("scenario_step") != identity:
            return await self._render(view)
        if command == "/back" and view["back_targets"]:
            payload = SessionBack(revision=view["revision"], target_block_id=view["back_targets"][-1]["id"])
            return await self._render(await self.repo.command(identifier, "back", payload))
        block = view["block"]
        if block["kind"] == "form_page":
            return await self._form(view, command)
        if block["kind"] == "instruction" and command == "/materials":
            return await self._render(view, fetch_materials=True)
        if block["kind"] == "submit_ticket" and command == "/submit":
            payload = SessionSubmit(revision=view["revision"], confirm=True)
            async with self.repo.session.begin_nested():
                submitted = await submit_scenario(self.request, self.repo, identifier, payload)
                if isinstance(submitted, web.Response):
                    raise SubmissionBlocked(submitted)
            return await self._render(submitted)
        actions = self._step_actions(block)
        if command in {action[1] for action in actions}:
            action_key = command.removeprefix("/action ") if command.startswith("/action ") else None
            result = command.removeprefix("/result ") if command.startswith("/result ") else None
            if block["kind"] == "instruction" and result is None:
                result = "acknowledged"
            return await self._advance(view, action_key=action_key, result=result)
        return await self._render(view)

    async def _advance(self, view, *, action_key=None, result=None, answers=None) -> Prompt:
        kind = "answer" if view["block"]["kind"] == "form_page" else "advance"
        payload = ScenarioAnswerRequest(
            expected_block_id=view["block"]["id"], revision=view["revision"], action_key=action_key,
            current_result=result, answers=answers or {},
        )
        return await self._render(await self.repo.command(view["id"], kind, payload))

    @staticmethod
    def _step_actions(block) -> tuple[tuple[str, str], ...]:
        kind = block["kind"]
        if kind == "resolution_check":
            return (("Да", "/result yes"), ("Нет", "/result no"), ("Не знаю", "/result unknown"))
        if kind not in {"instruction", "navigation", "review", "form_page"}:
            return ()
        actions = tuple((action["label"], "/action " + action["key"]) for action in block.get("actions", []))
        if "actions" not in block:
            actions = (("Инструкция выполнена" if kind == "instruction" else "Продолжить", "/next"),)
        if block.get("can_request_ticket"):
            actions += (("Нужна помощь поддержки", "/result request_ticket"),)
        return actions

    async def _render(self, view, *, fetch_materials: bool = False) -> Prompt:
        identity = [view["revision"], view["block"]["id"]]
        if self.state.get("scenario_step") != identity:
            self.state.pop("form", None)
        self.state.update(mode="scenario", scenario_step=identity)
        if view["state"] == "ticket_created":
            self.state.update(mode="menu", ticket_id=view["linked_ticket_id"])
            return Prompt("Обращение отправлено в Helpdesk.", (("Открыть обращение", "/open " + view["linked_ticket_id"]),))
        block = view["block"]
        kind = block["kind"]
        if kind == "form_page":
            return await self._form(view, "/show")
        lines = [block["title"]]
        attachments = []
        if kind == "instruction":
            content = block.get("content") or {}
            lines.extend([content.get("body", ""), _document_text(content.get("rich_document"))])
            attachments = content.get("attachments") or []
        if kind in {"review", "submit_ticket"}:
            lines.extend(f"{item['label']}: {item['display_value']}" for item in block.get("answers", []))
        if kind == "finish":
            lines.append(block.get("message") or "Сценарий завершён.")
        actions = self._step_actions(block)
        if kind == "submit_ticket":
            actions = (("Отправить обращение", "/submit"),)
        if view["back_targets"]:
            actions += (("Назад", "/back"),)
        return await self._with_materials(view, Prompt("\n".join(filter(None, lines)), actions), attachments, fetch_materials)

    async def _form(self, view, command: str) -> Prompt:
        block = view["block"]
        form = self.state.setdefault("form", {
            "answers": {field["key"]: field["value"] for field in block["fields"] if "value" in field},
            "completed": [], "field": None, "options_page": 0,
        })
        answers = form["answers"]

        async def projected(values):
            payload = ScenarioAnswerRequest(expected_block_id=block["id"], revision=view["revision"], answers=values)
            return (await self.repo.preview(view["id"], payload))["block"]

        visible = await projected(answers) if answers else block
        fields = visible["fields"]
        pending = [field for field in fields if field["key"] not in form["completed"]]
        current = next((field for field in fields if field["key"] == form["field"]), None)
        if command.startswith("/edit "):
            index = command.removeprefix("/edit ")
            if index.isascii() and index.isdecimal() and 1 <= int(index) <= len(fields):
                current = fields[int(index) - 1]
                form["options_page"] = 0
        elif current and command in {"/more", "/previous"}:
            last = max(0, (len(input_options(current)) - 1) // PAGE_SIZE)
            form["options_page"] = min(last, max(0, form["options_page"] + (1 if command == "/more" else -1)))
        elif current and (command in {"/skip", "/unknown"} or command and not command.startswith("/")):
            key = current["key"]
            updated = dict(answers)
            if command == "/skip":
                if current["required"] and key not in answers:
                    return Prompt("Это обязательное поле. Введите ответ.")
            else:
                updated[key] = parse_answer(current, command)
            visible = await projected(updated)
            fields = visible["fields"]
            visible_keys = {field["key"] for field in fields}
            form["answers"] = {key: value for key, value in updated.items() if key in visible_keys}
            form["completed"] = [item for item in (*form["completed"], key) if item in visible_keys]
            pending = [field for field in fields if field["key"] not in form["completed"]]
            current = None
            form["options_page"] = 0
        elif command == "/next" or command.startswith("/action "):
            if command not in {value for _, value in self._step_actions(visible)}:
                return Prompt("Это действие сейчас недоступно. /resume покажет текущий шаг.")
            action = command.removeprefix("/action ") if command.startswith("/action ") else None
            return await self._advance(view, action_key=action, answers=answers)
        current = current or (pending[0] if pending else None)
        form["field"] = current["key"] if current else None
        actions = (("Назад", "/back"),) if view["back_targets"] else ()
        if current is None:
            fields_text = "\n".join(f"{i}. {field['label']}" for i, field in enumerate(fields, 1))
            return Prompt(f"{block['title']}\n{fields_text}\nЧтобы изменить ответ, отправьте /edit и номер поля.",
                          self._step_actions(visible) + actions)
        text = self._question(current, form["options_page"])
        if not current["required"] or current["key"] in form["answers"]:
            actions = (("Оставить без изменения" if current["key"] in form["answers"] else "Пропустить", "/skip"),) + actions
        return await self._with_materials(
            view, Prompt(text, actions), current.get("help_attachments", []), command == "/materials",
        )

    def _question(self, field: dict, page: int) -> str:
        kind = field["type"]
        lines = [field["label"], field.get("help_text", ""), _document_text(field.get("help_document"))]
        if kind in {"select", "radio", "multi_select"} or kind.endswith("_picker"):
            lines.append(_options_prompt(field, page))
        if kind == "checkbox":
            lines.append("Ответьте «да» или «нет».")
        if kind == "date":
            lines.append("Укажите дату в формате ГГГГ-ММ-ДД.")
        if kind == "datetime":
            lines.append("Укажите дату и время в формате ГГГГ-ММ-ДД ЧЧ:ММ.")
        if field.get("allow_unknown"):
            lines.append("Если не знаете ответ, отправьте /unknown.")
        if kind in {"text", "textarea"}:
            lines.append("При необходимости прикрепите файл к этому ответу.")
        return "\n".join(filter(None, lines))

    async def _with_materials(self, view, prompt: Prompt, attachments: list[dict], fetch: bool) -> Prompt:
        if not attachments:
            return prompt
        actions = (("Получить материалы", "/materials"),) + prompt.actions
        files = await scenario_materials(self.repo.session, view["version_id"], attachments) if fetch else ()
        text = prompt.text
        if fetch and len(files) < len({ref["asset_id"] for ref in attachments}):
            url = self.state.get("scenario_url")
            text += "\n\nНекоторые материалы недоступны в чате."
            if url:
                text += "\nОткрыть сценарий в Helpdesk: " + url
        return Prompt(text, actions, files)
