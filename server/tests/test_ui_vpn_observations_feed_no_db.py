import hashlib
import json
import sqlite3
from pathlib import Path

import httpx
import pytest

from deploy.helpdesk_ui_vpn_observations import ui_vpn_observations
from deploy.helpdesk_ui_vpn_observations.ui_vpn_observations import create_app, project_observations
from playbooks.catalog_diagnostics import _MONITORS, _WAN


pytestmark = pytest.mark.no_db


def _sample():
    infrastructure = {
        "snapshotAt": "2026-12-03T02:12:00+05:00",
        "availability": "ready",
        "nodes": [{"private": "do not export"}],
        "serviceAudit": {"services": [
            {"id": "role:acti", "status": "warn", "hosts": ["private-host"]},
            {"id": "not-registered", "status": "critical"},
        ]},
    }
    websites = {
        "origin": "vpn-server", "stale": False, "checked_at": "2026-12-03T02:11:00+05:00",
        "sites": [{"url": "https://pos.gosuslugi.ru/user?secret=private", "status": "ok",
                   "http_status": 200, "source_address": "private-address"}],
        "history": [{"private": "history"}],
    }
    return project_observations(infrastructure, websites, {"role:acti"}, {"pos.gosuslugi.ru"})


def test_export_contains_only_allowlisted_observations():
    projected = _sample()
    assert projected["infrastructure"]["serviceAudit"]["services"] == [{"id": "role:acti", "status": "warn"}]
    assert projected["infrastructure"]["serviceAudit"]["nextOffset"] is None
    assert projected["websites"]["sites"] == [{"url": "https://pos.gosuslugi.ru/", "status": "ok", "http_status": 200}]
    assert "private" not in repr(projected)


def test_export_profile_covers_all_registered_catalog_monitors():
    root = Path(__file__).resolve().parents[2]
    profile = json.loads((root / "deploy/helpdesk_ui_vpn_observations/profiles.json").read_text(encoding="utf-8"))
    assert set(profile["service_ids"]) == {
        target for kind, target in _MONITORS.values() if kind == "services"
    } | set(_WAN.values()) | {"wan:rtk", "wan:is74"}
    assert set(profile["website_hosts"]) == {target for kind, target in _MONITORS.values() if kind == "websites"}


def test_production_reader_has_independent_credentials_and_an_exact_helpdesk_peer():
    root = Path(__file__).resolve().parents[2] / "deploy/helpdesk_ui_vpn_observations"
    production = (root / "helpdesk-ui-vpn-observations-production.service").read_text(encoding="utf-8")
    staging = (root / "helpdesk-ui-vpn-observations.service").read_text(encoding="utf-8")
    assert "IPAddressDeny=any\n" in production
    allows = [line for line in production.splitlines() if line.startswith("IPAddressAllow=")]
    assert allows == ["IPAddressAllow=192.168.100.19/32"]
    assert "HELPDESK_OBSERVATIONS_PEER=192.168.100.19" in production
    assert "HELPDESK_OBSERVATIONS_PORT=18451" in production
    for name in ("token.sha256", "tls-cert.pem", "tls-key.pem"):
        assert f"LoadCredential={name}:/etc/openvpn-web/helpdesk-observations-production/{name}" in production
    for hardening in ("DynamicUser=yes", "ProtectSystem=strict", "--no-proxy-headers", "--ws none"):
        assert hardening in production
    assert "User=helpdesk-ui-vpn-observer-prod\n" in production
    assert "User=helpdesk-ui-vpn-observer\n" in staging


@pytest.mark.asyncio
async def test_protected_route_read_uses_current_central_table_without_exporting_it(tmp_path):
    observed_at = "2026-12-03T05:30:00Z"
    database = tmp_path / "observer.sqlite"
    with sqlite3.connect(database) as db:
        db.executescript(
            "CREATE TABLE network_sources (id, name, enabled, last_status, last_collect_at);"
            "CREATE TABLE network_routes (source_id, dst_address, gateway, active, disabled, routing_table, last_seen_at);"
        )
        db.execute("INSERT INTO network_sources VALUES (1, 'mikrotik-main', 1, 'ok', ?)", (observed_at,))
        db.executemany("INSERT INTO network_routes VALUES (?, ?, ?, ?, ?, ?, ?)", [
            (1, "10.40.2.0/24", "192.168.100.20", 1, 0, "main", observed_at),
            (1, "10.40.2.42/32", "192.168.100.20", 1, 0, "main", observed_at),
            (1, "10.40.2.43/32", "192.168.100.1", 1, 0, "main", observed_at),
            (1, "10.40.2.44/32", "192.168.100.1", 0, 0, "main", observed_at),
            (2, "10.40.2.44/32", "192.168.100.1", 1, 0, "main", observed_at),
            (1, "10.40.2.44/32", "192.168.100.1", 1, 0, "other", observed_at),
            (1, "10.40.2.45/32", "192.168.100.20", 1, 0, "main", observed_at),
            (1, "10.40.2.45/32", "192.168.100.1", 1, 0, "main", observed_at),
            (1, "0.0.0.0/0", "192.168.100.1", 1, 0, "main", observed_at),
        ])
    before = database.read_bytes()
    routes = tmp_path / "routes.json"
    routes.write_text(json.dumps(ui_vpn_observations.project_vipnet_routes(database)), encoding="utf-8")
    assert database.read_bytes() == before
    token = "test-marker-" * 5
    app = create_app(tmp_path / "old.json", "192.0.2.15", hashlib.sha256(token.encode()).hexdigest(),
                     route_source=routes)
    auth = {"Authorization": f"Bearer {token}"}
    path = "/api/v1/network/vipnet-route"
    transport = httpx.ASGITransport(app=app, client=("192.0.2.15", 51000))
    async with httpx.AsyncClient(transport=transport, base_url="https://observer.test") as client:
        assert (await client.get(path, params={"target": "10.40.2.42"})).status_code == 401
        assert (await client.post(path, headers=auth)).status_code == 405
        assert (await client.get(path, headers=auth, params={"target": "10.40.2.0/24"})).status_code == 404
        response = await client.get(path, headers=auth, params={"target": "10.40.2.42"})
        assert response.json() == {"status": "ok", "data": {
            "target": "10.40.2.42", "state": "via_vipnet", "prefix": "10.40.2.42/32", "checked_at": observed_at,
        }}
        assert (await client.get(path, headers=auth, params={"target": "10.40.2.43"})).json()["data"]["state"] == "other_route"
        assert (await client.get(path, headers=auth, params={"target": "10.40.2.44"})).json()["data"]["state"] == "via_vipnet"
        assert (await client.get(path, headers=auth, params={"target": "10.40.2.45"})).json()["data"]["state"] == "ambiguous"
        assert (await client.get(path, headers=auth, params={"target": "10.40.3.1"})).json()["data"]["state"] == "not_observed"
        routes.unlink()
        assert (await client.get(path, headers=auth, params={"target": "10.40.2.42"})).status_code == 503
    transport = httpx.ASGITransport(app=app, client=("192.0.2.16", 51000))
    async with httpx.AsyncClient(transport=transport, base_url="https://observer.test") as client:
        assert (await client.get(path, headers=auth, params={"target": "10.40.2.42"})).status_code == 403
    with sqlite3.connect(database) as db:
        db.execute("UPDATE network_sources SET last_collect_at='2026-12-03T05:31:00Z' WHERE id=1")
    with pytest.raises(ValueError, match="observation incomplete"):
        ui_vpn_observations.project_vipnet_routes(database)


@pytest.mark.asyncio
async def test_feed_checks_peer_token_method_and_fixed_query(tmp_path):
    token = "test-marker-" * 5
    source = tmp_path / "snapshot.json"
    source.write_text(json.dumps(_sample()), encoding="utf-8")
    app = create_app(source, "192.0.2.15", hashlib.sha256(token.encode()).hexdigest())
    params = {"view": "services", "service_offset": "0"}
    headers = {"Authorization": f"Bearer {token}"}
    path = "/api/v1/network/infrastructure"
    transport = httpx.ASGITransport(app=app, client=("192.0.2.15", 51000))
    async with httpx.AsyncClient(transport=transport, base_url="https://observer.test") as client:
        assert (await client.get(path, params=params)).status_code == 401
        assert (await client.get(path, params=params, headers={"Authorization": "Bearer " + "x" * 50})).status_code == 401
        assert (await client.get(path, headers=headers, params={**params, "query": "all"})).status_code == 404
        response = await client.get(path, headers=headers, params=params)
        assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
        assert (await client.post(path, headers=headers, params=params)).status_code == 405
        assert (await client.get("/api/v1/network/websites", headers=headers)).status_code == 200
        assert (await client.get("/openapi.json", headers=headers)).status_code == 404
        source.unlink()
        assert (await client.get(path, headers=headers, params=params)).status_code == 503
    transport = httpx.ASGITransport(app=app, client=("192.0.2.16", 51000))
    async with httpx.AsyncClient(transport=transport, base_url="https://observer.test") as client:
        assert (await client.get(path, headers={**headers, "X-Forwarded-For": "192.0.2.15"}, params=params)).status_code == 403
