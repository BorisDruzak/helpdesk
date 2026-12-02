"""Review and publish the catalog question changes for existing Studio maps.

Run with the server and repository roots on PYTHONPATH. A trusted admin
AuthContext and an independently verified deployment/session factory are supplied
by the caller. The default operation is read-only. Apply one reviewed map at a
time using its returned fingerprint and the expected database name. The caller
owns deployment identity, backup and authorization for the target environment.
"""
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from types import SimpleNamespace

from sqlalchemy import select, text

from app.db.request_scenario_models import RequestStudioScenario, RequestStudioScenarioVersion
from app.repos.request_scenario_repo import RequestScenarioRepo, definition_hash
from tickets.request_scenario_catalog import category_path_is_public, project_catalog_entries
from tickets.request_scenario_conditions import evaluate_condition, leaves
from tickets.request_scenario_publication import ScenarioPublicationService, _policy_fields, scenario_diff
from tickets.request_scenario_readiness import _entrance_variants
from tickets.request_scenario_validation import validate_scenario
from tickets.request_studio_catalog_projection import draft_definition_changed
from web_api.dto.request_scenario import ScenarioDefinition
from web_api.dto.request_scenario_admin import ScenarioPublish, ScenarioSave


@dataclass(frozen=True)
class FieldEdit:
    block: str
    key: str
    label: str | None = None
    hint: str | None = None
    optional: bool = False
    remove: bool = False
    hide_with: tuple[str, ...] = ()


SAFE_TEXT = "Не указывайте пароли, коды входа и ссылки с токенами. Скройте персональные данные."


def _application_context(hint):
    return (
        FieldEdit("q_context", "technical_context", label="Дополнительные сведения о сбое",
                  hint=f"Укажите только то, чего ещё нет в описании. {hint} "
                       f"Если известно, добавьте примерное время сбоя и когда всё работало. {SAFE_TEXT}",
                  optional=True),
        FieldEdit("q_context", "first_seen", remove=True),
        FieldEdit("q_context", "steps_taken", label="Результаты дополнительных проверок",
                  hint="Заполните, если уже что-то проверили и ещё об этом не написали.", optional=True),
    )


EDITS = {
    # Browser, web-app and printer-setup maps already ask for symptoms on the
    # selected entrance. The common page adds only new information.
    "scenario_111d25a179ff4b7d8485f64e4bb542a4": _application_context(
        "Можно добавить версию браузера и ОС."),
    "scenario_98fab16b56384fe7971566b9cad3b51c": _application_context(
        "Можно добавить тип клиента Directum, его версию или сеть подключения. Содержимое документов не нужно."),
    "scenario_3b92d781423844c8b03ae17b6a5d376c": _application_context(
        "Можно добавить раздел ЕСЭД74 или безопасный идентификатор карточки, если он ещё не указан."),
    "scenario_c8a2606f189244c49552676b7e92d907": _application_context(
        "Можно добавить профиль организации или браузер. Не указывайте СНИЛС, данные паспорта и коды подтверждения."),
    "scenario_07e1ad63644047c88e8f43b53aaca48b": _application_context(
        "Можно добавить роль в ФРГУ, браузер или ОС."),
    "scenario_b38b809643324b0bb1d0c009e832b6d5": _application_context(
        "Можно добавить роль, браузер или указать, открыта ли публичная карта или служебный кабинет."),
    "scenario_0517c0226f704caeb2034fd1b7738a26": _application_context(
        "Можно добавить версию приложения или браузера. Не передавайте QR-коды входа и переписку."),
    "scenario_5919ba17f2764b54a99fddb1b617d21f": _application_context(
        "Можно добавить версию браузера или почтовой программы. Содержимое переписки не нужно."),
    "scenario_9b982cfc34274f3f80f0d495478b06db": _application_context(
        "Можно добавить имя очереди принтера, ОС или способ подключения. Не указывайте PIN защищённой печати."),
    "scenario_import_eb5a6e15da084b7e86fd17d28d0aad47": (
        FieldEdit("q_context", "target_context", label="Где проявляется сбой?",
                  hint="Для сбоя при подключении VPN выберите «VPN». Если затрудняетесь, выберите «Не знаю»."),
        FieldEdit("details_moved_desk", "moved_desk_q1", label="Где пропала связь после переезда?",
                  hint=f"Укажите здание, старый и новый кабинеты, имя компьютера и номер розетки, если он указан. "
                       f"Если появилось сообщение об ошибке, добавьте его текст. {SAFE_TEXT}"),
        FieldEdit("details_moved_desk", "moved_desk_q2", label="Горит ли индикатор сетевого подключения?",
                  hint="Заполните, если видите индикатор на сетевом разъёме.", optional=True),
        FieldEdit("details_name_resolution", "name_resolution_q1", label="Какой сайт или сервер не открывается по имени?",
                  hint=f"Укажите имя и точный текст ошибки, например «Сервер не найден». {SAFE_TEXT}"),
        FieldEdit("details_name_resolution", "name_resolution_q2", remove=True),
        FieldEdit("details_name_resolution", "name_resolution_q3",
                  label="Открываются ли другие внутренние ресурсы?",
                  hint="Если уже знаете, укажите, открывается ли проблемный ресурс у коллег."),
        FieldEdit("q_details", "problem_details", hide_with=("moved_desk_q1", "name_resolution_q1")),
    ),
    "scenario_import_04076e1e003543788a9269bc34a28d50": (
        FieldEdit("q_context", "target_context", label="Как принтер подключён к рабочему месту?",
                  hint="Если вы не знаете тип подключения, выберите «Не знаю»."),
        FieldEdit("q_details", "printer_identity", label="Модель или имя принтера",
                  hint="Укажите модель с корпуса или имя в списке принтеров. Если не знаете, напишите «Не знаю»."),
        FieldEdit("q_details", "location", label="Где стоит принтер?",
                  hint="Укажите здание и кабинет, если знаете."),
        FieldEdit("detail_queue", "queue_facts", label="Что видно в очереди печати?",
                  hint=f"Укажите примерное время отправки, статус задания и сообщение об ошибке. "
                       f"Если уже проверяли другой документ, напишите, напечатался ли он. {SAFE_TEXT}"),
        FieldEdit("q_details", "problem_details", hide_with=("queue_facts",)),
    ),
    "scenario_import_0700e4f36d0c432d9b8915de9973560d": (
        FieldEdit("details_clock", "clock_q1", label="Какие время и часовой пояс показывает компьютер?"),
        FieldEdit("details_sleep", "sleep_q1", label="После какого действия возникает сбой?",
                  hint=f"Например, после сна, блокировки или закрытия крышки. Добавьте модель компьютера, если знаете. {SAFE_TEXT}"),
        FieldEdit("details_keyboard_layout", "keyboard_layout_q1", label="Какие языки и способ переключения используете?"),
        FieldEdit("q_details", "problem_details", hide_with=("clock_q1", "sleep_q1", "keyboard_layout_q1")),
    ),
    "scenario_import_3a8b97ac485c4c60bf5433e767ca65c6": (
        FieldEdit("q_details", "problem_details", hide_with=("multipage_q1", "size_q1")),
    ),
    "scenario_import_3e55f90dafd54c55bcd6f8a6cd4819b3": (
        FieldEdit("q_context", "office_product", label="Версия программы и формат файла",
                  hint="Добавьте, если знаете и ещё не указали в описании.", optional=True),
        FieldEdit("q_details", "problem_details", label="Дополнительные сведения",
                  hint=f"Добавьте только новое, например точный текст ошибки или результат проверки. {SAFE_TEXT}",
                  optional=True),
    ),
    "scenario_import_9b42ccf015d14d4b89e5bbeb3d854232": (
        FieldEdit("intro_file_share", "entry_file_share", label="К какой папке нужен доступ?"),
        FieldEdit("intro_nextcloud", "entry_nextcloud", label="К какой папке или файлу в Nextcloud нужен доступ?"),
        FieldEdit("intro_directum", "entry_directum", label="К какому разделу или документу Directum нужен доступ?"),
        FieldEdit("intro_vpn", "entry_vpn", label="Для какого сотрудника требуется доступ к VPN?"),
        FieldEdit("intro_account", "entry_account", label="Какая учётная запись заблокирована и в какой системе?"),
        FieldEdit("intro_role", "entry_role", label="У кого и в какой системе нужно изменить права?"),
        FieldEdit("q_kind", "request_kind", label="Доступ нужен впервые, раньше работал или нужно изменить права?"),
        FieldEdit("q_context", "target_context", label="К какой группе относится ресурс?",
                  hint="Если вашей системы нет в списке, выберите «Учётная запись / другой ресурс»."),
        FieldEdit("q_details", "resource_name", remove=True),
    ),
    "scenario_import_e3c8ee2a4748444e993cf27ff2cff622": (
        FieldEdit("intro_install", "entry_install", label="Какую программу нужно установить?"),
        FieldEdit("intro_update", "entry_update", label="Какую программу нужно обновить?",
                  hint="Если знаете, укажите текущую и нужную версии."),
        FieldEdit("intro_remove", "entry_remove", label="Какую программу нужно удалить?"),
        FieldEdit("intro_license", "entry_license", label="Для какой программы нужна лицензия?",
                  hint="Укажите программу и версию, если известна. Не передавайте лицензионные ключи."),
        FieldEdit("intro_error", "entry_error", label="Какая программа не запускается и что сообщает?",
                  hint=f"Укажите название программы и текст ошибки, если он есть. {SAFE_TEXT}"),
        FieldEdit("q_kind", "request_kind", label="Какая операция нужна с программой?",
                  hint="При запросе лицензии выберите установку, если программа ещё не установлена, "
                       "или исправление ошибки, если она установлена и не активируется."),
        FieldEdit("q_context", "target_context", label="Какая ОС установлена на рабочем компьютере?"),
        FieldEdit("q_details", "resource_name", remove=True),
    ),
}


def _block_fields(raw):
    return {(block["id"], field["key"]): (block, field)
            for block in raw["blocks"] for field in block.get("fields", ())}


def _visibility_guard(keys):
    checks = [{"op": "exists", "source": "answer", "field": key} for key in keys]
    return {"op": "not", "condition": checks[0] if len(checks) == 1 else {"op": "or", "conditions": checks}}


def rewrite_fields(raw, edits, *, policy_fields=()):
    """Apply the reviewed edits without changing graph/entry and policy identity."""
    candidate = deepcopy(raw)
    definition = ScenarioDefinition.model_validate(raw)
    fields = _block_fields(candidate)
    fields_by_key = {key: field for (_, key), (_, field) in fields.items()}
    graph_inputs = set()
    for block in definition.blocks:
        conditions = [edge.when for edge in block.transitions]
        for field in getattr(block, "fields", ()):
            conditions.extend((field.visible_when, field.required_when))
        graph_inputs.update(leaf.field for condition in conditions for leaf in leaves(condition)
                            if leaf.source == "answer")
    protected = graph_inputs | set(policy_fields)
    for edit in edits:
        location = (edit.block, edit.key)
        if location not in fields:
            if edit.remove and edit.key not in fields_by_key:
                continue  # Retrying an already applied removal.
            raise ValueError(f"Question is missing from its reviewed block: {edit.block}.{edit.key}")
        block, field = fields[location]
        guard = _visibility_guard(edit.hide_with) if edit.hide_with else None
        if edit.optional or edit.remove or guard:
            mapping = field.get("process_mapping") or {}
            if (edit.key in protected or field["type"] not in {"text", "textarea"}
                    or mapping.get("fact_key") or mapping.get("effects")
                    or set(mapping.get("roles", ())) - {"display_only"} or field.get("aliases")
                    or field.get("required_when") or field.get("visible_when") not in (None, guard)
                    or field.get("help_document") or field.get("help_attachments")
                    or (field.get("validation") or {}).get("optional_when_legacy_missing")):
                raise ValueError(f"Question contributes protected content or processing: {edit.block}.{edit.key}")
        for key in edit.hide_with:
            trigger = fields_by_key.get(key) or {}
            if (not trigger.get("required") or trigger.get("visible_when") or trigger.get("allow_unknown")
                    or (trigger.get("validation") or {}).get("optional_when_legacy_missing")):
                raise ValueError(f"Specialized answer is not guaranteed on its path: {key}")
        if edit.remove:
            block["fields"].remove(field)
            continue
        if edit.label is not None:
            field["label"] = edit.label
        if edit.hint is not None:
            if field.get("help_document"):
                raise ValueError(f"Question uses rich help content: {edit.block}.{edit.key}")
            field["help_text"] = edit.hint
        if edit.optional:
            field["required"] = False
        if guard:
            field["visible_when"] = guard
    issues = validate_scenario(ScenarioDefinition.model_validate(candidate))
    if issues:
        raise ValueError("Invalid reviewed graph: " + ", ".join(f"{issue.code}:{issue.path}" for issue in issues))
    return candidate, scenario_diff(raw, candidate)


def question_counts(definition, *, entry_keys=None):
    """Count visible required fields along actual requester submission paths."""
    blocks = {block.id: block for block in definition.blocks}
    if entry_keys is None:
        entry_keys = [entry.key for entry in definition.entry_points if entry.enabled and entry.visibility == "public"]
    result = {}
    for entry_key in entry_keys or [None]:
        terminal_states = _entrance_variants(definition, limit=512, process_fields=(), entry_point_key=entry_key)
        counts = [
            sum(1 for identifier in state.history for field in getattr(blocks[identifier], "fields", ())
                if evaluate_condition(field.visible_when, state.answers)
                and (field.required or field.required_when and evaluate_condition(field.required_when, state.answers)))
            for state in terminal_states if blocks[state.current_block_id].kind == "submit_ticket"
        ]
        if counts:
            result[entry_key or "(implicit)"] = {"min": min(counts), "max": max(counts)}
    return result


def _processing_outcomes(outcomes):
    """Compare path outcomes and durations without taking wall-clock timestamps."""
    counts = Counter()
    for outcome in outcomes:
        stable = dict(outcome)
        if "ola" in stable:
            stable["ola"] = {key: value for key, value in stable["ola"].items() if not key.endswith("_preview")}
        counts[definition_hash(stable)] += 1
    return counts


async def _load(repo, publisher, scenario_key, *, lock):
    session = repo.session
    identifier = await session.scalar(select(RequestStudioScenario.id).where(RequestStudioScenario.scenario_key == scenario_key))
    if not identifier:
        raise ValueError(f"Public map is missing: {scenario_key}")
    row, draft = await repo.detail(identifier)
    if lock:
        await repo._service_lock(row.service_code)
        row, draft = await repo.detail(identifier, lock=True)
        await publisher._freeze_sources(write_offering=draft.definition.get("publish_offering") is True)
    version = await session.get(RequestStudioScenarioVersion, row.published_version_id) if row.published_version_id else None
    if not row.enabled or row.archived or not version or version.state != "published":
        raise ValueError(f"Public map is unavailable: {scenario_key}")
    if draft.base_version_id != version.id or draft_definition_changed(draft.definition, version.definition):
        raise ValueError(f"Map has a separate author draft: {scenario_key}")
    source = await publisher._snapshot(row, draft)
    categories = {item["id"]: item for item in source["taxonomy"]}
    if (any((source[kind] or {}).get("visibility") != "public"
            or (source[kind] or {}).get("lifecycle_status") != "published" for kind in ("service", "offering"))
            or not category_path_is_public(row.category_id, categories)):
        raise ValueError(f"Map is unavailable in the public catalog: {scenario_key}")
    definition = ScenarioDefinition.model_validate(version.definition)
    entries = project_catalog_entries(definition, categories, version.id)
    if definition.entry_points and not entries:
        raise ValueError(f"Map has no public entrances: {scenario_key}")
    return row, draft, source, version, [entry["key"] for entry in entries]


async def _update_map(repo, publisher, scenario_key, *, apply, expected_fingerprint):
    row, draft, source, version, entry_keys = await _load(repo, publisher, scenario_key, lock=apply)
    policy_fields = _policy_fields(source["effective_template"]) | _policy_fields(source["policies"])
    candidate, diff = rewrite_fields(draft.definition, EDITS[scenario_key], policy_fields=policy_fields)
    approval_hash = definition_hash({"current_binding": publisher._binding(row, draft, source), "candidate": candidate})
    result = {"scenario_key": scenario_key, "title": version.definition["title"],
              "version": version.version, "version_id": version.id, "revision": draft.revision,
              "fingerprint": approval_hash, "diff": diff}
    if apply:
        if approval_hash != expected_fingerprint:
            raise ValueError("Publication inputs changed; obtain and review a fresh plan")
        if not diff:
            return {**result, "applied": True, "changed": False}
        saved = await repo.save(row.id, ScenarioSave(revision=draft.revision, definition=candidate))
        revision = saved["draft"]["revision"]
        preview = await publisher.preview(row.id, revision)
        if not preview["readiness"]["can_publish"]:
            raise ValueError(f"Canonical publication readiness failed: {scenario_key}")
        published = await publisher.publish(row.id, ScenarioPublish(
            revision=revision, confirm=True, confirmation_token=preview["confirmation_token"]))
        return {**result, "applied": True, "changed": True, "published_version": published["version"]["version"],
                "published_version_id": published["version"]["id"]}
    result["questions_before"] = question_counts(ScenarioDefinition.model_validate(version.definition), entry_keys=entry_keys)
    result["questions_after"] = question_counts(ScenarioDefinition.model_validate(candidate), entry_keys=entry_keys)
    if diff:
        before = await publisher._assess(row, draft, source)
        after = await publisher._assess(row, SimpleNamespace(definition=candidate), source)
        if not before["readiness"]["can_publish"] or not after["readiness"]["can_publish"]:
            issues = [f'{item["code"]}:{item["path"]}' for report in (before, after) for item in report["readiness"]["issues"]]
            raise ValueError(f"Canonical publication readiness failed for {scenario_key}: {', '.join(dict.fromkeys(issues))}")
        if _processing_outcomes(before["outcomes"]) != _processing_outcomes(after["outcomes"]):
            raise ValueError(f"Question edits changed routing, SLA, priority, OLA, approval or self-service outcomes: {scenario_key}")
        result["variants_checked"] = after["readiness"]["variants_checked"]
    return {**result, "applied": False}


async def update_catalog_questions(session_factory, auth, *, expected_database="helpdesk_staging_db",
                                   scenario_key=None, apply=False, expected_fingerprint=None):
    """Plan all reviewed maps by default; apply only one matching reviewed map."""
    if not auth.is_admin() or not auth.actor_id:
        raise ValueError("A trusted authenticated admin context is required")
    if scenario_key is not None and scenario_key not in EDITS:
        raise ValueError("Select a reviewed public map")
    if apply and (scenario_key is None or not expected_fingerprint):
        raise ValueError("Apply requires a single map and its reviewed fingerprint")
    async with session_factory() as session:
        async with session.begin():
            if not apply:
                await session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
            if not expected_database or await session.scalar(text("SELECT current_database()")) != expected_database:
                raise ValueError("Connected database does not match the reviewed target")
            repo = RequestScenarioRepo(session, auth)
            publisher = ScenarioPublicationService(repo)
            keys = [scenario_key] if scenario_key else EDITS
            return [await _update_map(repo, publisher, key, apply=apply, expected_fingerprint=expected_fingerprint) for key in keys]
