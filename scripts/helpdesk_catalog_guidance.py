"""Prepare and publish catalog guide metadata through the normal Studio workflow."""
from copy import deepcopy
import re

from sqlalchemy import text

from scripts.helpdesk_phase1_catalog import fingerprint, read_catalog, require_target

GUIDE_KEY = "requester_catalog_guide"
GUIDE_ENTRY = "undetermined"
GUIDE_SOURCE = "phase1_business_system"
GUIDE_TITLE = "Не знаю, в чём проблема"

AREAS = {
    "computer": "На компьютере или в программе",
    "print_scan": "Принтер или сканер",
    "network": "Интернет, Wi-Fi или VPN",
    "online_service": "Сайт или рабочая система",
    "account": "Учётная запись или доступ",
    "communication": "Почта, чат или телефония",
    "signing": "Электронная подпись",
    "security": "Подозрительная активность",
}
SYMPTOMS = {
    "unavailable": "Устройство или сервис недоступен",
    "cannot_open": "Не открывается или не включается",
    "sign_in": "Не удаётся войти или нет доступа",
    "slow_unstable": "Работает медленно или прерывается",
    "setup_request": "Нужно подключить, установить или настроить",
    "operation_error": "Ошибка при выполнении действия",
}

# Reviewed public scenario identities. Names and translations may change.
SCENARIO_AREAS = {
    "scenario_98fab16b56384fe7971566b9cad3b51c": ("computer", "online_service"),
    "scenario_import_81eefa4ea98b41e98eb76e97d2f14178": ("computer", "online_service"),
    "scenario_0517c0226f704caeb2034fd1b7738a26": ("communication", "online_service"),
    "scenario_import_0700e4f36d0c432d9b8915de9973560d": ("computer",),
    "scenario_111d25a179ff4b7d8485f64e4bb542a4": ("computer", "online_service"),
    "scenario_import_61236e2bdf7d4e16a3a0bedd12e5d3f5": ("communication",),
    "phase1_password_recovery": ("account",),
    "scenario_b38b809643324b0bb1d0c009e832b6d5": ("online_service",),
    "scenario_c8a2606f189244c49552676b7e92d907": ("online_service", "account"),
    "scenario_import_9b42ccf015d14d4b89e5bbeb3d854232": ("account",),
    "requester_eis_20261105": ("online_service",),
    "scenario_3b92d781423844c8b03ae17b6a5d376c": ("online_service",),
    "phase1_equipment_replacement": ("computer",),
    "scenario_import_52c2560b463f4103952f542db928c022": ("computer",),
    GUIDE_SOURCE: ("online_service",),
    "scenario_import_3e55f90dafd54c55bcd6f8a6cd4819b3": ("computer",),
    "scenario_9b982cfc34274f3f80f0d495478b06db": ("print_scan",),
    "scenario_import_4dd659ee6a884c81b8528a9de61faaed": ("security",),
    "converted_608172b40d7c3d522f177feeb944362f": ("account", "online_service"),
    "converted_f76ae0b0a03b997b5db0be7e02c827cd": ("computer", "account"),
    "scenario_5919ba17f2764b54a99fddb1b617d21f": ("communication", "online_service"),
    "scenario_import_04076e1e003543788a9269bc34a28d50": ("print_scan",),
    "scenario_import_eb5a6e15da084b7e86fd17d28d0aad47": ("network",),
    "scenario_import_3a8b97ac485c4c60bf5433e767ca65c6": ("print_scan",),
    "phase1_new_account": ("account",),
    "scenario_import_a475df57cd4c437cb635788f6f9933f6": ("communication",),
    "scenario_import_e3c8ee2a4748444e993cf27ff2cff622": ("computer",),
    "scenario_import_a956c11ff13744c18b41286d2d4eef41": ("computer", "online_service"),
    "scenario_07e1ad63644047c88e8f43b53aaca48b": ("online_service",),
    "scenario_import_daf1ce1b5ce64629858dc19b5b928229": ("signing",),
    "scenario_import_6efca7d294374bdcb5186ca07de309d7": ("communication",),
    "requester_electronic_budget_20261105": ("online_service",),
}
SYMPTOM_PATTERNS = {
    "unavailable": r"недоступ|нет (?:сети|интернета|подключения)|не подключа|не видит|отключ",
    "cannot_open": r"не (?:открыва|запуска|включа|загружа)|не удаётся (?:открыть|запустить)",
    "sign_in": r"вход|войти|парол|авторизац|доступ (?:запрещ|отсутств)|уч[её]тная запись заблокир",
    "slow_unstable": r"медлен|завис|прерыва|обрыв|тормоз|нестабиль",
    "setup_request": r"настро|установ|подключить|создани[ея] уч[её]тной|нужен|нужно|требуется|замен|выдать",
}


def classify_definition(raw):
    candidate = deepcopy(raw)
    areas = SCENARIO_AREAS.get(raw.get("scenario_key"))
    if not areas:
        return candidate
    candidate.setdefault("catalog_areas", list(areas))
    if not candidate.get("entry_points"):
        candidate.setdefault("catalog_symptoms", ["operation_error"])
    for entrance in candidate.get("entry_points", ()):
        if entrance.get("visibility", "public") != "public" or not entrance.get("enabled", True):
            continue
        title = entrance["title"].casefold()
        symptoms = [code for code, pattern in SYMPTOM_PATTERNS.items() if re.search(pattern, title)]
        entrance.setdefault("catalog_symptoms", symptoms or ["operation_error"])
    return candidate


def _question(key, label, options):
    return {"key": key, "type": "radio", "label": label,
            "options": [{"value": value, "label": text} for value, text in
                        {**options, "unknown": "Не могу определить"}.items()]}


def build_guide_definition(source):
    if source.get("scenario_key") != GUIDE_SOURCE or source.get("schema_version") not in {3, 4}:
        raise ValueError("The published business-system intake is required")
    processing = deepcopy(source["processing"])
    if processing["defaults"]["route"] != "first_line":
        raise ValueError("The guide requires the existing first-line route")
    submit = next(block for block in source["blocks"] if block["kind"] == "submit_ticket")
    if any(submit.get(key) for key in ("route", "sla_profile", "policy_ref", "routing_policy_ref", "ola_policy_ref", "ola_targets")):
        raise ValueError("The guide source uses a terminal processing override")
    return {
        "schema_version": 4, "scenario_key": GUIDE_KEY, "service_code": "other", "offering_full_code": "",
        "title": GUIDE_TITLE, "description": "Уточните, что происходит, или передайте вопрос в поддержку.",
        "entry_block_id": "classification", "catalog_guide_entry_key": GUIDE_ENTRY,
        "entry_points": [{
            "key": GUIDE_ENTRY, "title": GUIDE_TITLE, "target_block_id": "classification",
            "synonyms": ["не могу выбрать услугу", "не знаю куда обратиться", "не могу определить проблему"],
        }],
        "process_binding": {**deepcopy(source["process_binding"]), "request_template_key": ""},
        "processing": processing,
        "blocks": [
            {
                "id": "classification", "kind": "form_page", "title": "Что удалось заметить?",
                "fields": [
                    _question("catalog_area", "Где возникла проблема?", AREAS),
                    _question("catalog_symptom", "Что происходит?", SYMPTOMS),
                    {"key": "problem_details", "type": "textarea", "label": "Опишите, что произошло",
                     "required": True, "validation": {"max_length": 5000}},
                ],
                "transitions": [{"to": submit["id"]}],
            },
            deepcopy(submit),
        ],
    }


def _rows(snapshot):
    versions = {row["id"]: row for row in snapshot["request_studio_scenario_versions"]}
    drafts = {row["scenario_id"]: row for row in snapshot["request_studio_drafts"]}
    public_services = {
        row["service_id"] for row in snapshot["helpdesk_services"]
        if row["lifecycle_status"] == "published" and row["visibility"] == "public"
    }
    public_offerings = {
        row["full_code"] for row in snapshot["helpdesk_service_offerings"]
        if row["service_id"] in public_services and row["lifecycle_status"] == "published" and row["visibility"] == "public"
    }
    for row in snapshot["request_studio_scenarios"]:
        if row["archived"] or not row["enabled"] or row["offering_full_code"] not in public_offerings:
            continue
        version = versions.get(row["published_version_id"])
        if version and version["state"] == "published":
            yield row, drafts[row["id"]], version["definition"]


async def publish_catalog_guidance(session_factory, auth, *, apply=False, expected_fingerprint=None,
                                   isolated_test=False, expected_database=None):
    """Plan with reads only. Apply uses fingerprint, CAS, and ordinary Studio publication."""
    from app.repos.request_scenario_repo import RequestScenarioRepo
    from tickets.request_scenario_publication import ScenarioPublicationService
    from tickets.request_studio_catalog_projection import draft_definition_changed
    from tickets.service_catalog_runtime import ServiceCatalogRuntimeResolver
    from web_api.dto.request_scenario_admin import ScenarioPublish, ScenarioSave

    if not auth.is_admin() or not auth.actor_id:
        raise ValueError("A trusted admin context is required")
    async with session_factory() as session, session.begin():
        if not apply:
            await session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        database = await session.scalar(text("SELECT current_database()"))
        if isolated_test or expected_database is None:
            require_target(database, isolated_test=isolated_test)
        if expected_database is not None and (not expected_database or database != expected_database):
            raise ValueError("Catalog database has changed; verify the intended deployment target")
        repo = RequestScenarioRepo(session, auth)
        publisher = ScenarioPublicationService(repo)
        if apply:
            await session.execute(text("SELECT pg_advisory_xact_lock(20261202, 4)"))
            service_codes = {item["code"] for item in await repo.catalog.list_services()}
            for service_code in sorted(service_codes):
                await repo._service_lock(service_code)
            await publisher._freeze_sources(write_offering=True)
            await session.execute(text("LOCK TABLE request_studio_scenarios, request_studio_drafts, "
                                       "request_studio_scenario_versions IN SHARE ROW EXCLUSIVE MODE"))
        snapshot = await read_catalog(session)
        digest = fingerprint(snapshot)
        public = list(_rows(snapshot))
        source = next((raw for row, _, raw in public if row["scenario_key"] == GUIDE_SOURCE), None)
        if source is None:
            raise ValueError("The published business-system intake could not be found")
        guides = [row for row, _, raw in public if raw.get("catalog_guide_entry_key")]
        if len(guides) > 1 or any(row["scenario_key"] != GUIDE_KEY for row in guides):
            raise ValueError("A different catalog guide is already published")
        changes, skipped = [], []
        for row, draft, raw in public:
            candidate = classify_definition(raw)
            if candidate == raw:
                continue
            if draft_definition_changed(draft["definition"], raw):
                skipped.append(row["title"])
                continue
            changes.append((row, draft, candidate))
        result = {"fingerprint": digest, "classifications": [row["title"] for row, _, _ in changes],
                  "skipped_dirty_drafts": skipped, "guide_needed": not guides,
                  "guide_created": False, "applied": False}
        if not apply:
            return result
        if not expected_fingerprint or digest != expected_fingerprint:
            raise ValueError("Catalog changed since review; obtain a fresh plan")

        async def publish(identifier, revision):
            preview = await publisher.preview(identifier, revision)
            if not preview["readiness"]["can_publish"]:
                codes = sorted({issue["code"] for issue in preview["readiness"]["issues"]})
                raise ValueError(f"Studio readiness blocked {identifier}: {', '.join(codes)}")
            await publisher.publish(identifier, ScenarioPublish(
                revision=revision, confirm=True, confirmation_token=preview["confirmation_token"],
            ))

        for row, draft, candidate in changes:
            saved = await repo.save(row["id"], ScenarioSave(revision=draft["revision"], definition=candidate))
            await publish(row["id"], saved["draft"]["revision"])

        if not guides:
            created = await repo.create_service(build_guide_definition(source))
            await publish(created["scenario"]["id"], created["draft"]["revision"])
            result["guide_created"] = True
        projection = await ServiceCatalogRuntimeResolver(session).current_catalog_for_requester()
        if not projection.get("catalog_guide"):
            raise ValueError("The guide did not become available in the requester catalog")
        result["guide_offering"] = projection["catalog_guide"]["offering_full_code"]
        result["applied"] = True
        return result
