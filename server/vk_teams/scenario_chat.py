"""VK prompts for the published requester scenario runtime."""

import json
from dataclasses import dataclass, replace
from urllib.parse import urlencode

from aiohttp import web

from app.repos.request_scenario_session_repo import RequestScenarioSessionRepo, SessionAccessError
from tickets.service_catalog_runtime import ServiceCatalogRuntimeResolver
from tickets.service_catalog_search import search_public_catalog
from vk_teams.api import VkTeamsFile
from vk_teams.scenario_input import AnswerFormatError, display_answer, input_options, parse_answer
from vk_teams.scenario_files import scenario_materials, upload_scenario_file
from web_api.dto.request_scenario import ScenarioAnswerRequest
from web_api.dto.request_scenario_session import SessionBack, SessionSubmit
from web_api.request_scenario_submit import submit_scenario


PAGE_SIZE = 4
CATALOG_PAGE_SIZE = 3
CATALOG_ACTIONS = (("Общий список", "/catalog"), ("Нет моего обращения", "/unlisted"))
CATALOG_CHOICES = {"/category", "/offering", "/topic", "/filter", "/filter-option"}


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


async def unlisted_topic(session) -> tuple[str, str] | None:
    catalog = await ServiceCatalogRuntimeResolver(session).current_catalog_for_requester()
    fallback = catalog["fallback"]
    if fallback.get("entry_point_key"):
        return fallback["full_code"], fallback["entry_point_key"]
    for service in catalog["services"]:
        if service["service_code"] != "other":
            continue
        for offering in service["offerings"]:
            for item in offering["catalog_items"]:
                if item.get("entry_point_key") == "not_found":
                    return offering["full_code"], "not_found"
    return None


def _catalog_matches(catalog, query, guided, filters):
    services = [{**service, "offerings": [item for item in service["offerings"] if item["full_code"] in guided]}
                for service in catalog["services"]]
    search_catalog = {**catalog, "services": services}
    result = search_public_catalog(search_catalog, query, limit=50, area=filters.get("catalog_area", ""),
                                   symptom=filters.get("catalog_symptom", ""))
    matches = {}
    for hit in result["results"]:
        code = hit["offering_full_code"]
        if hit["result_kind"] == "service":
            entries = guided[code]["catalog_items"]
            if len(entries) > 1:
                matches.setdefault(("/offering", code), hit["title"])
                continue
            hit = entries[0]
        matches.setdefault(("/topic", code, hit.get("entry_point_key")), hit["title"])
    text = (f"Найдено вариантов: {len(matches)}. Выберите подходящий или введите новый запрос." if matches
            else "Ничего не найдено. Введите другую тему или выберите действие ниже.")
    if result["corrected_query"] and matches:
        text = f"Возможно, вы имели в виду: {result['corrected_query']}\n\n{text}"
    return matches, text


async def catalog_page(
    session, state: dict, *, page: int, query: str | None = None, category: str | None = None,
    reset: bool = False, paginate: bool = False, choice: list[str] | None = None,
) -> Prompt:
    query = state.get("catalog_query", "") if query is None else query.strip()
    catalog = await ServiceCatalogRuntimeResolver(session).current_catalog_for_requester()
    questions = {question["key"]: question for question in (catalog.get("catalog_guide") or {}).get("questions", [])}
    option_labels = {key: {option["value"]: option["label"] for option in question["options"] if option["value"] != "unknown"}
                     for key, question in questions.items()}
    filters = {key: value for key, value in ({} if reset else state.get("catalog_filters", {})).items()
               if value in option_labels.get(key, {})}
    refinement = state.get("catalog_refinement") if paginate else None
    offering_code = None
    if paginate or choice:
        category = state.get("catalog_category")
        offering_code = state.get("catalog_offering")
    if choice:
        match choice:
            case ["/category", category]:
                query, offering_code = "", None
            case ["/offering", offering_code]:
                query, category = "", None
            case ["/refine"]:
                refinement = "questions"
            case ["/filter", key] if key in questions:
                refinement = key
            case ["/filter-option", key, value] if key in questions:
                category, offering_code = None, None
                if value in option_labels[key]:
                    filters[key] = value
                elif not value or value == "unknown":
                    filters.pop(key, None)
    services = {service["service_code"]: service for service in catalog["services"] if any(
        offering["guided_scenario_enabled"] for offering in service["offerings"])}
    selected = services.get(category)
    guided = {offering["full_code"]: offering for service in ([selected] if selected else services.values())
              for offering in service["offerings"] if offering["guided_scenario_enabled"]}
    selected_offering = guided.get(offering_code)
    matches = {}
    guidance = ()
    if questions and refinement == "questions":
        matches = {("/filter", key): question["label"] for key, question in questions.items()}
        text = "Выберите, что хотите уточнить."
    elif refinement in questions:
        question = questions[refinement]
        matches = {("/filter-option", refinement, option["value"]): option["label"] for option in question["options"]}
        if refinement in filters and not any(option["value"] == "unknown" for option in question["options"]):
            matches[("/filter-option", refinement, "")] = "Любой вариант"
        text = question["label"]
    elif len(query) > 200:
        text = "Сократите запрос до 200 символов."
    elif query or filters:
        matches, text = _catalog_matches(catalog, query, guided, filters)
        if filters:
            labels = " · ".join(option_labels[key][value] for key, value in filters.items())
            text = f"Уточнения поиска — {labels}\n\n{text}"
    elif selected or selected_offering:
        offerings = {offering_code: selected_offering} if selected_offering else guided
        for code, offering in offerings.items():
            for item in offering["catalog_items"]:
                matches[("/topic", code, item.get("entry_point_key"))] = item["title"]
        title = (selected_offering or selected)["title"]
        text = f"{title}\nВыберите тему или введите запрос для поиска."
    else:
        matches = {("/category", code): service["title"] for code, service in services.items()}
        text = ("Введите название нужной категории или опишите проблему своими словами. "
                "Например, «принтер не печатает». Можно выбрать категорию ниже.")

    size = CATALOG_PAGE_SIZE
    if questions:
        size -= 1
        if refinement == "questions" or refinement in questions:
            guidance = (("К результатам поиска", "/search-results"),)
        else:
            guidance = (("Уточнить поиск", "/refine"),)
    choices = list(matches.items())
    page = min(max(page, 0), max(0, (len(choices) - 1) // size))
    window = choices[page * size:(page + 1) * size]
    state.update(mode="catalog", catalog_query=query, catalog_category=category, catalog_page=page,
                 catalog_offering=offering_code, catalog_filters=filters, catalog_refinement=refinement,
                 catalog_choices=[list(key) for key, _ in window])
    actions = [(title, f"{key[0]} {index}") for index, (key, title) in enumerate(window)]
    if page:
        actions.append(("← Назад", "/previous"))
    if (page + 1) * size < len(choices):
        actions.append(("Далее →", "/more"))
    return Prompt(text, tuple(actions) + guidance + CATALOG_ACTIONS)


def _document_text(document) -> str:
    if not isinstance(document, dict):
        return ""
    return (document.get("text") or "") + ("\n" if document.get("type") == "hardBreak" else "") + "".join(
        _document_text(part) + ("\n" if part.get("type") in {"paragraph", "heading", "listItem"} else "")
        for part in document.get("content", [])
    )


def _show_answer(prompt: Prompt, label: str, value: str) -> Prompt:
    if len(value) > 400:
        value = value[:399] + "…"
    return replace(prompt, text=f"{label} → {value}\n\n{prompt.text}")


class ScenarioChat:
    def __init__(self, request, session, conversation, state: dict, *, origin: str):
        self.request = request
        self.repo = RequestScenarioSessionRepo(session, request.auth_context)
        self.conversation = conversation
        self.state = state
        self.origin = origin

    async def draft_details(self) -> tuple[str, str] | None:
        identifier = self.conversation.scenario_session_id
        if identifier is None:
            return None
        try:
            row, runtime = await self.repo.load(identifier)
        except SessionAccessError:
            return None
        if row.state != "active":
            return None
        entry = row.results.get("_entry_point") or {}
        return (entry.get("title") or runtime.definition.title, runtime.blocks[row.current_block_id].title)

    async def start(self, offering: str, entry_point: str | None) -> Prompt:
        view = await self.repo.start(offering, entry_point)
        self.conversation.scenario_session_id = view["id"]
        self.state.pop("form", None)
        params = {"offering": offering}
        if entry_point:
            params["entry"] = entry_point
        self.state["scenario_url"] = self.origin + "/app/requester/new?" + urlencode(params)
        prompt = await self._render(view)
        topic = (view.get("entry_point") or {}).get("title")
        return _show_answer(prompt, "Тема", topic) if topic else prompt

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
        actions = {value: label for label, value in self._step_actions(block)}
        if command in actions:
            action_key = command.removeprefix("/action ") if command.startswith("/action ") else None
            result = command.removeprefix("/result ") if command.startswith("/result ") else None
            if block["kind"] == "instruction" and result is None:
                result = "acknowledged"
            prompt = await self._advance(view, action_key=action_key, result=result)
            return _show_answer(prompt, block["title"], actions[command])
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
            summary = self._summary(view)
            return Prompt("Обращение отправлено в Helpdesk." + summary,
                          (("Открыть обращение", "/open " + view["linked_ticket_id"]),))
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
            lines.append(self._summary(view).lstrip("\n"))
        if kind == "finish":
            self.state["mode"] = "menu"
            lines.append(block.get("message") or "Сценарий завершён.")
        actions = self._step_actions(block)
        if kind == "submit_ticket":
            actions = (("Отправить обращение", "/submit"),)
        if view["back_targets"]:
            actions += (("Назад", "/back"),)
        return await self._with_materials(view, Prompt("\n".join(filter(None, lines)), actions), attachments, fetch_materials)

    @staticmethod
    def _summary(view) -> str:
        topic = (view.get("entry_point") or {}).get("title")
        lines = [f"Тема → {topic}"] if topic else []
        lines.extend(f"{item['label']} → {item['display_value']}" for item in view["block"].get("answers", []))
        return "\n\n" + "\n".join(lines) if lines else ""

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
        feedback = None
        if command.startswith("/edit "):
            index = command.removeprefix("/edit ")
            if index.isascii() and index.isdecimal() and 1 <= int(index) <= len(fields):
                current = fields[int(index) - 1]
                form["options_page"] = 0
                form.pop("selection", None)
        elif current and command in {"/more", "/previous"}:
            last = max(0, (len(input_options(current)) - 1) // PAGE_SIZE)
            form["options_page"] = min(last, max(0, form["options_page"] + (1 if command == "/more" else -1)))
        elif current and (command in {"/skip", "/unknown", "/picked"} or command.startswith("/pick ")
                          or command and not command.startswith("/")):
            key = current["key"]
            updated = dict(answers)
            multiple = current["type"] == "multi_select"
            if command.startswith("/pick "):
                pick = command.removeprefix("/pick ")
                options = input_options(current)
                if not pick.isascii() or not pick.isdecimal() or len(pick) > 10 or not 1 <= int(pick) <= len(options):
                    raise AnswerFormatError("Выберите вариант из текущего вопроса.")
                if multiple:
                    label, value = options[int(pick) - 1]
                    selection = form.setdefault("selection", list(answers.get(key) or []))
                    if value in selection:
                        selection.remove(value)
                        feedback = (current["label"], f"Снят выбор «{label}»")
                    else:
                        selection.append(value)
                        feedback = (current["label"], display_answer(current, selection))
                else:
                    command = pick
            if command == "/skip":
                if current["required"] and key not in answers:
                    return Prompt("Это обязательное поле. Введите ответ.")
                feedback = (current["label"], display_answer(current, answers[key]) if key in answers else "Пропущено")
            elif command == "/picked":
                if not multiple or not form.get("selection"):
                    raise AnswerFormatError("Выберите хотя бы один вариант.")
                updated[key] = form["selection"]
            elif feedback is None:
                updated[key] = parse_answer(current, command)
            if not (multiple and command.startswith("/pick ")):
                visible = await projected(updated)
                fields = visible["fields"]
                visible_keys = {field["key"] for field in fields}
                form["answers"] = {key: value for key, value in updated.items() if key in visible_keys}
                form["completed"] = list(dict.fromkeys(item for item in (*form["completed"], key) if item in visible_keys))
                pending = [field for field in fields if field["key"] not in form["completed"]]
                feedback = feedback or (current["label"], display_answer(current, updated[key]))
                current = None
                form["options_page"] = 0
                form.pop("selection", None)
        elif command == "/next" or command.startswith("/action "):
            if command not in {value for _, value in self._step_actions(visible)}:
                return Prompt("Это действие сейчас недоступно. /resume покажет текущий шаг.")
            action = command.removeprefix("/action ") if command.startswith("/action ") else None
            return await self._advance(view, action_key=action, answers=answers)
        current = current or (pending[0] if pending else None)
        form["field"] = current["key"] if current else None
        actions = (("Назад", "/back"),) if view["back_targets"] else ()
        if current is None:
            fields_text = "\n".join(
                f"{i}. {field['label']} → {display_answer(field, form['answers'][field['key']])}"
                for i, field in enumerate(fields, 1) if field["key"] in form["answers"]
            )
            text = f"{block['title']}\n{fields_text}\nЧтобы изменить ответ, отправьте /edit и номер поля."
            prompt = Prompt(text, self._step_actions(visible) + actions)
            return _show_answer(prompt, *feedback) if feedback else prompt
        text = self._question(current)
        if not current["required"] or current["key"] in form["answers"]:
            actions = (("Оставить без изменения" if current["key"] in form["answers"] else "Пропустить", "/skip"),) + actions
        if current.get("allow_unknown"):
            actions = (("Не знаю", "/unknown"),) + actions
        prompt = await self._with_materials(
            view, Prompt(text, self._option_actions(current, form) + actions),
            current.get("help_attachments", []), command == "/materials",
        )
        return _show_answer(prompt, *feedback) if feedback else prompt

    @staticmethod
    def _option_actions(field: dict, form: dict) -> tuple[tuple[str, str], ...]:
        options = input_options(field)
        offset = form["options_page"] * PAGE_SIZE
        selected = form.get("selection", []) if field["type"] == "multi_select" else []
        actions = [(("✓ " if value in selected else "") + label, f"/pick {index}")
                   for index, (label, value) in enumerate(options[offset:offset + PAGE_SIZE], offset + 1)]
        if field["type"] == "multi_select" and selected:
            actions.append(("Подтвердить выбор", "/picked"))
        if offset:
            actions.append(("Предыдущие варианты", "/previous"))
        if offset + PAGE_SIZE < len(options):
            actions.append(("Следующие варианты", "/more"))
        return tuple(actions)

    def _question(self, field: dict) -> str:
        kind = field["type"]
        lines = [field["label"], field.get("help_text", ""), _document_text(field.get("help_document"))]
        if kind in {"select", "radio", "multi_select", "checkbox"} or kind.endswith("_picker"):
            lines.append("Выберите ответ кнопкой ниже." if input_options(field) else "Доступных вариантов нет.")
        if kind == "date":
            lines.append("Укажите дату в формате ГГГГ-ММ-ДД.")
        if kind == "datetime":
            lines.append("Укажите дату и время в формате ГГГГ-ММ-ДД ЧЧ:ММ.")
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
