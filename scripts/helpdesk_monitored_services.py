"""Publish the monitored services through Request Studio's normal lifecycle."""

from copy import deepcopy

from sqlalchemy import select, text

import config
from app.db.request_scenario_models import RequestStudioScenario, RequestStudioScenarioVersion
from app.repos.request_scenario_repo import RequestScenarioRepo
from playbooks.catalog_diagnostics import NEW_SERVICE_ENTRIES
from scripts.helpdesk_phase1_catalog import STAGING_DATABASE, fingerprint, read_catalog, require_target
from tickets.request_scenario_publication import ScenarioPublicationService
from tickets.service_catalog_runtime import ServiceCatalogRuntimeResolver
from web_api.dto.request_scenario_admin import ScenarioPublish


SOURCE_KEY = "phase1_business_system"
PRODUCTION_DATABASES = frozenset({"helpdesk", "helpdesk_clean_20261113"})
DETAILS = [
    {"key": "request_details", "type": "textarea", "label": "Что произошло и какая помощь нужна?", "required": True,
     "help_text": "Укажите раздел, действие и видимую ошибку. Не указывайте пароли, коды входа или содержимое служебных документов."},
    {"key": "first_seen", "type": "text", "label": "Когда появилась проблема?", "required": False},
]


def build_definitions(source):
    if source.get("scenario_key") != SOURCE_KEY or source.get("schema_version") != 3:
        raise ValueError("The published information-system intake is required")
    definitions = []
    for key, service, title, entries in NEW_SERVICE_ENTRIES:
        definition = deepcopy(source)
        definition.update(scenario_key=key, title=title, description=f"Техническая поддержка. {title}.",
                          service_code=service, offering_full_code="", category_id=None, publish_offering=False)
        definition["process_binding"]["request_template_key"] = ""
        request = next(block for block in definition["blocks"] if block["id"] == "request")
        request.update(title="Опишите проблему", fields=deepcopy(DETAILS))
        if key == "monitored_vipnet":
            request["fields"][0]["help_text"] += " Если известен IP недоступного ресурса, укажите его."
        definition["entry_points"] = [
            {"key": entry, "title": f"{title}. {symptom}", "description": "Укажите, где и когда возникла проблема.",
             "reported_symptom": symptom, "synonyms": aliases, "enabled": True, "visibility": "public",
             "category_id": None, "target_block_id": "request"}
            for entry, symptom, aliases, _signals, _monitor in entries
        ]
        definitions.append(definition)
    return definitions


async def require_catalog_diagnostics_target(session, *, expected_database, apply):
    if not apply:
        await session.execute(text("SET TRANSACTION READ ONLY"))
    database = await session.scalar(text("SELECT current_database()"))
    if expected_database == STAGING_DATABASE:
        require_target(database)
    elif expected_database not in PRODUCTION_DATABASES or database != expected_database or config.APP_ENV != "prod":
        raise ValueError("The explicit production target requires the Helpdesk database and APP_ENV=prod")


async def publish_monitored_services(
    session_factory, auth, *, apply=False, expected_fingerprint=None, expected_database=STAGING_DATABASE,
):
    if not auth.is_admin() or not auth.actor_id:
        raise ValueError("A trusted admin is required")
    async with session_factory() as session:
        async with session.begin():
            await require_catalog_diagnostics_target(session, expected_database=expected_database, apply=apply)
            repo = RequestScenarioRepo(session, auth)
            publisher = ScenarioPublicationService(repo)
            if apply:
                await session.execute(text("SELECT pg_advisory_xact_lock(20261203, 1)"))
                for service in sorted({spec[1] for spec in NEW_SERVICE_ENTRIES}):
                    await repo._service_lock(service)
                await publisher._freeze_sources(write_offering=True)
                await session.execute(text(
                    "LOCK TABLE request_studio_scenarios, request_studio_drafts, request_studio_scenario_versions IN SHARE ROW EXCLUSIVE MODE"
                ))
            snapshot = await read_catalog(session)
            source, = [row for row in snapshot[RequestStudioScenario.__tablename__]
                       if row["scenario_key"] == SOURCE_KEY and row["enabled"] and not row["archived"]]
            version, = [row for row in snapshot[RequestStudioScenarioVersion.__tablename__]
                        if row["id"] == source["published_version_id"] and row["state"] == "published"]
            definitions = build_definitions(version["definition"])
            current_hash = fingerprint(snapshot)
            if not apply:
                return {
                    "fingerprint": current_hash, "definitions": definitions, "applied": False,
                    "services": [
                        {
                            "scenario_key": definition["scenario_key"],
                            "title": definition["title"],
                            "entries": [
                                {"key": entry["key"], "title": entry["title"]}
                                for entry in definition["entry_points"]
                            ],
                        }
                        for definition in definitions
                    ],
                }
            if current_hash != expected_fingerprint:
                raise ValueError("Catalogue changed. Obtain a fresh plan")
            published = {}
            for definition in definitions:
                created = await repo.create_service(definition)
                scenario, draft = created["scenario"], created["draft"]
                if scenario["archived"]:
                    raise ValueError("Prepared scenario is archived")
                if scenario["published_version_id"]:
                    existing = await session.get(RequestStudioScenarioVersion, scenario["published_version_id"])
                    if existing.definition != draft["definition"] or not scenario["enabled"]:
                        raise ValueError("Existing publication differs from the prepared map")
                else:
                    preview = await publisher.preview(scenario["id"], draft["revision"])
                    if not preview["readiness"]["can_publish"]:
                        raise ValueError(f"{scenario['scenario_key']} did not pass publication readiness")
                    await publisher.publish(scenario["id"], ScenarioPublish(
                        revision=draft["revision"], confirm=True, confirmation_token=preview["confirmation_token"],
                    ))
                published[scenario["offering_full_code"]] = {entry["key"] for entry in definition["entry_points"]}
            public = await ServiceCatalogRuntimeResolver(session).current_catalog_for_requester()
            for group in public["services"]:
                for offering in group["offerings"]:
                    published_keys = {item["entry_point_key"] for item in offering["catalog_items"]}
                    if published.get(offering["full_code"]) == published_keys:
                        published.pop(offering["full_code"])
            if published:
                raise ValueError("A new published service or entry is missing from requester view")
            return {"applied": True, "scenarios": [definition["scenario_key"] for definition in definitions]}
