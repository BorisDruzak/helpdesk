from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from aiohttp import FormData, web
from aiohttp.test_utils import TestClient, TestServer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import HelpdeskServiceCatalogAudit, HelpdeskServiceOffering, RoutingPolicy
from app.db.request_scenario_models import RequestStudioDraft, RequestStudioScenario, RequestStudioScenarioVersion
from auth.context import AuthContext, AuthType
from routes import setup_routes
from tests.test_request_scenario_submit_api import setup


pytestmark = pytest.mark.db_cleanup("full")
BASE = "/api/web/admin/request-studio"
OTHER = {"X-Test-Actor": "other-manager"}
ADMIN = {"X-Test-Role": "admin"}


@pytest.fixture
async def studio_manager_client():
    @web.middleware
    async def set_actor(request, handler):
        request["auth_context"] = AuthContext(
            request.headers.get("X-Test-Actor", "team-lead"),
            request.headers.get("X-Test-Role", "manager"),
            AuthType.UI_TOKEN,
        )
        return await handler(request)

    app = web.Application(middlewares=[set_actor])
    setup_routes(app)
    async with TestClient(TestServer(app)) as client:
        yield client


async def data(response, expected=200):
    assert response.status == expected, await response.text()
    return (await response.json()).get("data")


async def test_manager_studio_reopens_and_edits_existing_catalog_draft(studio_manager_client, test_engine):
    client = studio_manager_client
    source = await setup(test_engine)
    original = await data(await client.post("/api/web/management/services", json={
        "request_id": str(uuid4()), "service_code": source["service_code"],
        "title": "Старый черновик", "description": "Импортировать его не нужно.",
    }))
    catalog = await data(await client.get(BASE + "/catalog", params={"offering_code": original["code"]}))
    scenario, = catalog["scenarios"]
    identifier = scenario["id"]
    url = f"{BASE}/scenarios/{identifier}"
    before = await data(await client.get(url))
    changed = dict(before["draft"]["definition"], title="Настроенная услуга",
                   blocks=source["blocks"], entry_block_id=source["entry_block_id"])
    saved = await data(await client.put(url + "/draft", json={"revision": 1, "definition": changed}))
    assert saved["scenario"]["id"] == identifier
    assert saved["scenario"]["offering_full_code"] == original["code"]
    assert saved["draft"]["revision"] == 2
    assert saved["draft"]["updated_by"] == "team-lead"
    await data(await client.put(url + "/draft", json={"revision": 1, "definition": changed}), 409)
    simulation = await data(await client.post(url + "/simulate", json={"revision": 2}))
    assert simulation["state"]["current_block_id"] == source["entry_block_id"]
    readiness = await data(await client.post(url + "/readiness", json={"revision": 2}))
    assert readiness["confirmation_token"] is None

    async with async_sessionmaker(test_engine)() as session:
        offering = await session.scalar(select(HelpdeskServiceOffering).where(HelpdeskServiceOffering.full_code == original["code"]))
        audit = await session.scalar(select(HelpdeskServiceCatalogAudit).where(
            HelpdeskServiceCatalogAudit.object_code == identifier,
            HelpdeskServiceCatalogAudit.action == "save_draft",
        ))
        assert offering.lifecycle_status == "draft"
        assert offering.created_by == "team-lead"
        assert (audit.actor_role, audit.actor_id) == ("manager", "team-lead")


async def test_manager_edits_a_public_map_draft_without_changing_published_version(studio_manager_client, test_engine):
    source = await setup(test_engine)
    async with async_sessionmaker(test_engine, expire_on_commit=False)() as session:
        scenario = await session.scalar(select(RequestStudioScenario).where(
            RequestStudioScenario.offering_full_code == source["offering_full_code"]))
        session.add(RequestStudioDraft(scenario_id=scenario.id, definition=source, updated_by="administrator",
                                       base_version_id=scenario.published_version_id))
        await session.commit()

    url = f"{BASE}/scenarios/{scenario.id}"
    before = await data(await studio_manager_client.get(url))
    changed = dict(before["draft"]["definition"], title="Уточнённые сведения")
    saved = await data(await studio_manager_client.put(url + "/draft", json={"revision": 1, "definition": changed}))
    assert saved["draft"]["definition"]["title"] == "Уточнённые сведения"
    assert saved["scenario"]["published_version_id"] == scenario.published_version_id
    async with async_sessionmaker(test_engine)() as session:
        version = await session.get(RequestStudioScenarioVersion, scenario.published_version_id)
        assert version.definition["title"] == source["title"]


async def test_manager_studio_scopes_direct_ids_and_rejects_binding_changes(studio_manager_client, test_engine):
    client = studio_manager_client
    source = await setup(test_engine)
    changed = deepcopy(source)
    changed["scenario_key"] = "restricted_studio_" + uuid4().hex
    changed["offering_full_code"] = source["service_code"] + ".private"
    async with async_sessionmaker(test_engine)() as session:
        offering = await session.scalar(select(HelpdeskServiceOffering).where(
            HelpdeskServiceOffering.full_code == source["offering_full_code"]))
        session.add(HelpdeskServiceOffering(
            offering_id=str(uuid4()), service_id=offering.service_id, code="private",
            full_code=changed["offering_full_code"], name="Private", public_title="Частное предложение",
            request_template_key=source["service_code"], lifecycle_status="published",
            visibility="restricted", published_at=datetime.now(timezone.utc),
        ))
        await session.commit()
    private = await data(await client.post(BASE + "/scenarios", headers=ADMIN, json={"definition": changed}))
    creation = {"definition": {
        "schema_version": 4, "scenario_key": "studio_manager_" + uuid4().hex,
        "service_code": source["service_code"], "title": "Открытый черновик", "process_binding": {},
        "processing": {"defaults": {"route": "", "sla_profile": ""}},
    }}
    own = await data(await client.post(BASE + "/services", json=creation))
    retry = await data(await client.post(BASE + "/services", json=creation))
    assert retry["scenario"]["id"] == own["scenario"]["id"]
    own_url = f'{BASE}/scenarios/{own["scenario"]["id"]}'
    private_url = f'{BASE}/scenarios/{private["scenario"]["id"]}'
    for path, headers, definition in [(private_url, {}, changed), (own_url, OTHER, own["draft"]["definition"])]:
        await data(await client.get(path, headers=headers), 404)
        await data(await client.put(path + "/draft", headers=headers, json={"revision": 1, "definition": definition}), 404)
        await data(await client.post(path + "/readiness", headers=headers, json={"revision": 1}), 404)
    for offering, headers in [(changed["offering_full_code"], {}), (own["scenario"]["offering_full_code"], OTHER)]:
        catalog = await data(await client.get(BASE + "/catalog", params={"offering_code": offering}, headers=headers))
        assert not catalog["entries"]
        assert not any(item["full_code"] == offering for item in catalog["offerings"])
    rebound = dict(own["draft"]["definition"], offering_full_code=changed["offering_full_code"])
    await data(await client.put(own_url + "/draft", json={"revision": 1, "definition": rebound}), 400)
    await data(await client.post(own_url + "/publish-preview", json={"revision": 1}), 403)
    await data(await client.post(own_url + "/archive", json={"revision": 1}), 403)
    await data(await client.post(BASE + "/convert-forms", json={"apply": True}), 403)
    await data(await client.post(BASE + "/services", json={**creation, "copy_source_id": private["scenario"]["id"]}), 403)
    other = await data(await client.post(BASE + "/services", headers=OTHER, json=creation))
    assert other["scenario"]["id"] != own["scenario"]["id"]
    assert other["draft"]["updated_by"] == "other-manager"


async def test_manager_studio_options_project_only_published_choices(studio_manager_client, test_engine):
    source = await setup(test_engine)
    suffix = uuid4().hex[:8]
    allowed = f"author_visible_{suffix}"
    denied = f"author_hidden_{suffix}"
    async with async_sessionmaker(test_engine)() as session:
        for code, scope in [(allowed, source["service_code"]), (denied, "restricted")]:
            session.add(RoutingPolicy(
                code=code, version="1", title=code, is_active=True, published_at=datetime.now(timezone.utc),
                scope_level="service", scope_ref=scope, config_json={"unprojected_data": "internal"},
            ))
        await session.commit()
    options_url = BASE + "/authoring-options"
    options = await data(await studio_manager_client.get(options_url))
    choices = {item["code"]: item for item in options["policies"]["routing"]}
    assert allowed in choices and denied not in choices
    assert "config" not in choices[allowed]
    assert source["service_code"] in {item["template_code"] for item in options["request_templates"]}
    await data(await studio_manager_client.get(options_url, headers={"X-Test-Role": "support"}), 403)
    await data(await studio_manager_client.get("/api/web/admin/helpdesk-model/policies"), 403)
    draft = await data(await studio_manager_client.post(BASE + "/services", json={"definition": {
        "schema_version": 4, "scenario_key": "studio_policy_" + uuid4().hex,
        "service_code": source["service_code"], "title": "Сроки и маршруты", "process_binding": {},
    }}))
    url = f'{BASE}/scenarios/{draft["scenario"]["id"]}/draft'
    definition = deepcopy(draft["draft"]["definition"])
    definition["process_binding"]["policy_refs"] = {"routing": denied}
    response = await studio_manager_client.put(url, json={"revision": 1, "definition": definition})
    await data(response, 400)
    assert (await response.json())["error_code"] == "POLICY_REFERENCE_UNAVAILABLE"


async def test_manager_cannot_read_or_upload_files_on_another_draft(studio_manager_client, test_engine, monkeypatch, tmp_path):
    monkeypatch.setattr("web_api.request_scenario_asset_handlers.UPLOAD_DIR", tmp_path)
    client = studio_manager_client
    source = await setup(test_engine)
    payload = {"definition": {
        "schema_version": 4, "scenario_key": "studio_material_" + uuid4().hex,
        "service_code": source["service_code"], "title": "Материалы", "process_binding": {},
        "processing": {"defaults": {"route": "", "sla_profile": ""}},
    }}
    draft = await data(await client.post(BASE + "/services", json=payload))
    url = f'{BASE}/scenarios/{draft["scenario"]["id"]}/attachments'

    def form():
        value = FormData()
        value.add_field("file", "Подсказка".encode(), filename="help.txt")
        value.add_field("block_id", "instruction")
        return value

    await data(await client.post(url, headers=OTHER, data=form()), 404)
    reference = await data(await client.post(url, data=form()))
    assert (await client.get(reference["url"], headers=OTHER)).status == 404
    download = await client.get(reference["url"])
    assert download.status == 200 and await download.read() == "Подсказка".encode()
