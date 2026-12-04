from __future__ import annotations

from datetime import datetime, timezone

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from auth.context import AuthContext, AuthType
from routes import setup_routes


def _sample_snapshot() -> dict:
    return {
        "generated_at": "2026-05-21T08:00:00+00:00",
        "readiness": {"status": "blocked", "score": 40, "blockers": [], "warnings": [], "gates": []},
        "security": {},
        "runtime": {},
        "database": {},
        "agents": {},
        "operations": {},
        "observer_integrity": {},
        "logs": {},
        "alerts": [],
        "release": {},
        "smoke": {"status": "unknown"},
        "links": {
            "observer": "/app/admin/settings/observer",
            "inventory": "/app/admin/inventory",
            "device_operations": "/app/admin/device-operations",
            "command_center": "/app/support",
            "approval_center": "/app/support/approvals",
            "logs": "/app/admin/settings/tech?tab=logs",
        },
    }


def _app_with_role(role: str | None):
    middlewares = []
    if role:
        @web.middleware
        async def auth_context_middleware(request, handler):
            request["auth_context"] = AuthContext(
                actor_id=f"{role}-1",
                actor_role=role,
                auth_type=AuthType.UI_TOKEN,
                token="test-token",
            )
            return await handler(request)

        middlewares.append(auth_context_middleware)
    app = web.Application(middlewares=middlewares)
    setup_routes(app)
    return app


@pytest.fixture
def snapshot_handler_patch(monkeypatch):
    from tech import handlers as tech_handlers

    async def fake_overview(_request):
        return {"postgres_health": {"reachable": True}}

    async def fake_snapshot(_request, _overview):
        return _sample_snapshot()

    monkeypatch.setattr(tech_handlers, "_build_overview", fake_overview)
    monkeypatch.setattr(tech_handlers, "build_tech_panel_v2_snapshot", fake_snapshot)


@pytest.mark.no_db
@pytest.mark.parametrize(
    ("role", "expected_status"),
    [(None, 401), ("support", 403), ("manager", 403), ("admin", 200)],
)
async def test_system_status_requires_admin_and_marks_missing_sources(role, expected_status, monkeypatch):
    from tech import system_status

    def unavailable_session():
        raise RuntimeError("session maker unavailable")

    monkeypatch.setattr(system_status, "get_session", unavailable_session)
    async with TestClient(TestServer(_app_with_role(role))) as client:
        response = await client.get("/api/web/admin/tech/status")
        payload = await response.json() if response.status == 200 else {}

    assert response.status == expected_status
    if expected_status == 200:
        assert payload["services"]["helpdesk"] == "ok"
        assert payload["services"]["postgresql"] != "ok"
        assert payload["services"]["observer"] == "unknown"
        assert set(payload["resources"]) == {"cpu_count", "load", "memory", "disk"}
        assert payload["generated_at"]


@pytest.mark.no_db
async def test_tech_panel_snapshot_contract(snapshot_handler_patch):
    async with TestClient(TestServer(_app_with_role("admin"))) as client:
        response = await client.get("/api/web/admin/tech/snapshot")
        payload = await response.json()

    assert response.status == 200
    assert {
        "generated_at",
        "readiness",
        "security",
        "runtime",
        "database",
        "agents",
        "operations",
        "observer_integrity",
        "logs",
        "alerts",
        "release",
        "smoke",
        "links",
    }.issubset(payload.keys())


@pytest.mark.no_db
@pytest.mark.parametrize(
    ("role", "expected_status"),
    [
        (None, 401),
        ("requester", 403),
        ("user", 403),
        ("support", 200),
        ("admin", 200),
        ("auditor", 200),
    ],
)
async def test_tech_panel_snapshot_permissions(snapshot_handler_patch, role, expected_status):
    async with TestClient(TestServer(_app_with_role(role))) as client:
        response = await client.get("/api/web/admin/tech/snapshot")
    assert response.status == expected_status


@pytest.mark.no_db
@pytest.mark.parametrize(
    ("source_state", "expected_status", "expected_code", "expected_title"),
    [
        (
            {"status": "unavailable", "code": "registry_external_timeout"},
            "unavailable",
            "registry_external_timeout",
            "Данные качества инвентаря Реестра временно недоступны",
        ),
        (
            {"status": "invalid", "code": "registry_projection_invalid"},
            "invalid",
            "registry_projection_invalid",
            "Данные качества инвентаря Реестра некорректны",
        ),
    ],
)
async def test_tech_snapshot_keeps_registry_inventory_quality_degradation_alert_visible(
    monkeypatch,
    source_state,
    expected_status,
    expected_code,
    expected_title,
):
    from tech import handlers as tech_handlers

    alert = tech_handlers._inventory_quality_degradation_alert(source_state)

    async def fake_overview(_request):
        return {
            "postgres_health": {"reachable": False},
            "alerts": [alert],
        }

    monkeypatch.setattr(tech_handlers, "_build_overview", fake_overview)
    async with TestClient(TestServer(_app_with_role("admin"))) as client:
        response = await client.get("/api/web/admin/tech/snapshot")
        payload = await response.json()

    assert response.status == 200
    degradation = next(alert for alert in payload["alerts"] if alert["kind"] == "registry_inventory_quality_degraded")
    assert degradation["details"] == {"status": expected_status, "code": expected_code}
    assert degradation["title"] == expected_title
    assert degradation["description"]


@pytest.mark.no_db
def test_readiness_gate_blocks_when_db_persistence_disabled():
    from tech.snapshot import aggregate_readiness, build_readiness_gates

    gates = build_readiness_gates(
        config_values={
            "ENABLE_DB_PERSISTENCE": False,
            "PILOT_STAND_MODE": True,
            "AUTH_UI_CONFIG_FALLBACK_ENABLED": False,
            "AUTH_ALLOW_QUERY_TOKEN": False,
            "REQUIRE_HTTPS": True,
            "REQUIRE_WSS": True,
            "WEB_SESSION_COOKIE_SECURE": True,
            "WEB_SESSION_COOKIE_HTTPONLY": True,
            "WEB_SESSION_COOKIE_SAMESITE": "lax",
            "PILOT_MIN_AGENT_VERSION": "2.0.0",
        },
        database={"reachable": True, "migrations_status": "ok", "last_restore_drill": {"status": "success"}},
        security={"agent_connection_policy": {"mode": "manual", "status": "ok"}},
        runtime={"schedulers": {"inventory_scheduler": "running"}},
        agents={"below_baseline": 0},
        smoke={"status": "ok", "last_business_smoke": {"status": "success"}},
    )

    gate = next(item for item in gates if item["key"] == "db_persistence_enabled")
    assert gate["status"] == "blocked"
    assert aggregate_readiness(gates)["status"] == "blocked"


@pytest.mark.no_db
@pytest.mark.parametrize(
    ("config_key", "expected_gate"),
    [
        ("AUTH_UI_CONFIG_FALLBACK_ENABLED", "auth_no_dev_fallback"),
        ("AUTH_ALLOW_QUERY_TOKEN", "query_token_disabled"),
    ],
)
def test_pilot_auth_policy_gates_block_for_unsafe_fallbacks(config_key, expected_gate):
    from tech.snapshot import build_readiness_gates

    config_values = {
        "ENABLE_DB_PERSISTENCE": True,
        "PILOT_STAND_MODE": True,
        "AUTH_UI_CONFIG_FALLBACK_ENABLED": False,
        "AUTH_ALLOW_QUERY_TOKEN": False,
        "REQUIRE_HTTPS": True,
        "REQUIRE_WSS": True,
        "WEB_SESSION_COOKIE_SECURE": True,
        "WEB_SESSION_COOKIE_HTTPONLY": True,
        "WEB_SESSION_COOKIE_SAMESITE": "lax",
        "PILOT_MIN_AGENT_VERSION": "2.0.0",
    }
    config_values[config_key] = True

    gates = build_readiness_gates(
        config_values=config_values,
        database={"reachable": True, "migrations_status": "ok", "last_restore_drill": {"status": "success"}},
        security={"agent_connection_policy": {"mode": "manual", "status": "ok"}},
        runtime={"schedulers": {"inventory_scheduler": "running"}},
        agents={"below_baseline": 0},
        smoke={"status": "ok", "last_business_smoke": {"status": "success"}},
    )

    gate = next(item for item in gates if item["key"] == expected_gate)
    assert gate["status"] == "blocked"


@pytest.mark.no_db
def test_app_env_pilot_blocks_readiness_without_legacy_pilot_flag():
    from tech.snapshot import build_readiness_gates

    gates = build_readiness_gates(
        config_values={
            "APP_ENV": "pilot",
            "ENABLE_DB_PERSISTENCE": True,
            "PILOT_STAND_MODE": False,
            "AUTH_UI_CONFIG_FALLBACK_ENABLED": False,
            "AUTH_ALLOW_QUERY_TOKEN": False,
            "REQUIRE_HTTPS": False,
            "REQUIRE_WSS": False,
            "WEB_SESSION_COOKIE_SECURE": False,
            "WEB_SESSION_COOKIE_HTTPONLY": True,
            "WEB_SESSION_COOKIE_SAMESITE": "lax",
            "PILOT_MIN_AGENT_VERSION": "2.0.0",
        },
        database={"reachable": True, "migrations_status": "ok", "last_restore_drill": {"status": "success"}},
        security={"agent_connection_policy": {"mode": "manual", "status": "ok"}},
        runtime={"schedulers": {"inventory_scheduler": "disabled"}},
        agents={"below_baseline": 0},
        smoke={"status": "ok", "last_business_smoke": {"status": "success"}},
    )

    assert next(item for item in gates if item["key"] == "https_wss_required")["status"] == "blocked"
    assert next(item for item in gates if item["key"] == "session_cookie_flags")["status"] == "blocked"


@pytest.mark.no_db
def test_restore_drill_is_not_blocking_until_required():
    from tech.snapshot import build_readiness_gates

    gates = build_readiness_gates(
        config_values={
            "APP_ENV": "pilot",
            "ENABLE_DB_PERSISTENCE": True,
            "PILOT_STAND_MODE": False,
            "AUTH_UI_CONFIG_FALLBACK_ENABLED": False,
            "AUTH_ALLOW_QUERY_TOKEN": False,
            "REQUIRE_HTTPS": True,
            "REQUIRE_WSS": True,
            "WEB_SESSION_COOKIE_SECURE": True,
            "WEB_SESSION_COOKIE_HTTPONLY": True,
            "WEB_SESSION_COOKIE_SAMESITE": "lax",
            "PILOT_MIN_AGENT_VERSION": "2.0.0",
            "REQUIRE_BACKUP_RESTORE_EVIDENCE": False,
        },
        database={"reachable": True, "migrations_status": "ok", "last_restore_drill": None},
        security={"agent_connection_policy": {"mode": "manual", "status": "ok"}},
        runtime={"schedulers": {"inventory_scheduler": "disabled"}},
        agents={"below_baseline": 0},
        smoke={"status": "ok", "last_business_smoke": {"status": "success"}},
    )

    gate = next(item for item in gates if item["key"] == "backup_restore_drill")
    assert gate["status"] == "ok"
    assert "required=false" in gate["evidence"]


@pytest.mark.no_db
def test_postgres_unreachable_becomes_controlled_blocker():
    from tech.snapshot import build_database_snapshot_from_overview, build_readiness_gates

    database = build_database_snapshot_from_overview(
        {
            "postgres_health": {
                "reachable": False,
                "latency_ms": None,
                "database": "pc_client",
                "pool_status": None,
                "error": "password secret-value failed",
            }
        }
    )
    gates = build_readiness_gates(
        config_values={"ENABLE_DB_PERSISTENCE": True, "PILOT_STAND_MODE": True},
        database=database,
        security={"agent_connection_policy": {"mode": "manual", "status": "ok"}},
        runtime={"schedulers": {"inventory_scheduler": "unknown"}},
        agents={"below_baseline": None},
        smoke={"status": "unknown", "last_business_smoke": None},
    )

    assert database["reachable"] is False
    assert "secret-value" not in str(database)
    assert next(item for item in gates if item["key"] == "postgres_reachable")["status"] == "blocked"


@pytest.mark.no_db
def test_missing_marker_files_are_unknown_without_crash(tmp_path):
    from tech.snapshot import build_release_snapshot, build_smoke_snapshot

    missing = str(tmp_path / "missing.json")
    release = build_release_snapshot({"TECH_RELEASE_STATUS_PATH": missing})
    smoke = build_smoke_snapshot({"TECH_BUSINESS_SMOKE_STATUS_PATH": missing})

    assert release["gate"] == "unknown"
    assert smoke["status"] == "unknown"
    assert smoke["last_business_smoke"] is None


@pytest.mark.no_db
def test_marker_and_snapshot_payloads_do_not_expose_raw_secrets(tmp_path):
    from tech.snapshot import build_release_snapshot

    marker = tmp_path / "release.json"
    marker.write_text(
        '{"branch":"main","commit":"abc","database_url":"postgresql://user:password@host/db","token":"raw-token"}',
        encoding="utf-8",
    )

    payload = build_release_snapshot({"TECH_RELEASE_STATUS_PATH": str(marker)})
    dumped = str(payload)
    assert "password" not in dumped
    assert "raw-token" not in dumped
    assert "database_url" not in dumped


@pytest.mark.no_db
def test_readiness_aggregation_warning_only_is_degraded_and_all_ok_is_ready():
    from tech.snapshot import aggregate_readiness

    warning = [
        {"key": "a", "status": "ok", "severity": "info"},
        {"key": "b", "status": "warning", "severity": "warning"},
    ]
    ok = [{"key": "a", "status": "ok", "severity": "info"}]

    assert aggregate_readiness(warning)["status"] == "degraded"
    assert aggregate_readiness(ok)["status"] == "ready"


@pytest.mark.no_db
def test_query_token_attempt_counter_tracks_rejected_attempts_without_token(monkeypatch):
    from types import SimpleNamespace

    import config
    import auth.middleware as middleware

    middleware.reset_query_token_auth_attempts()
    monkeypatch.setattr(config, "AUTH_ALLOW_QUERY_TOKEN", False)

    request = SimpleNamespace(query={"token": "raw-secret-token"}, headers={}, path="/api/web/admin/tech/snapshot")
    assert middleware.extract_token_from_header(request) is None

    assert middleware.get_query_token_auth_attempts(window_seconds=3600) == 1
    paths = middleware.get_recent_query_token_auth_paths(limit=5)
    assert paths == [
        {
            "path": "/api/web/admin/tech/snapshot",
            "rejected": True,
            "ts": paths[0]["ts"],
        }
    ]
    assert "raw-secret-token" not in str(paths)


@pytest.mark.no_db
async def test_security_snapshot_includes_query_token_attempt_count(monkeypatch):
    import auth.middleware as middleware
    from tech.snapshot import build_security_snapshot

    middleware.reset_query_token_auth_attempts()
    monkeypatch.setattr(middleware, "get_query_token_auth_attempts", lambda window_seconds=3600: 3)

    snapshot = await build_security_snapshot(
        {"audit_counters": {}, "agent_health": {}},
        {
            "AUTH_UI_DB_USERS_ENABLED": True,
            "AUTH_UI_CONFIG_FALLBACK_ENABLED": False,
            "AUTH_ALLOW_QUERY_TOKEN": False,
            "WEB_SESSION_COOKIE_SECURE": True,
            "WEB_SESSION_COOKIE_HTTPONLY": True,
            "WEB_SESSION_COOKIE_SAMESITE": "lax",
        },
        database_reachable=False,
    )

    assert snapshot["token_channels"]["query_token_attempts_recent"] == 3


@pytest.mark.no_db
def test_retired_inventory_scheduler_cannot_affect_readiness():
    from tech.snapshot import build_readiness_gates

    gates = build_readiness_gates(
        config_values={
            "ENABLE_DB_PERSISTENCE": True,
            "PILOT_STAND_MODE": True,
            "AUTH_UI_CONFIG_FALLBACK_ENABLED": False,
            "AUTH_ALLOW_QUERY_TOKEN": False,
            "REQUIRE_HTTPS": True,
            "REQUIRE_WSS": True,
            "WEB_SESSION_COOKIE_SECURE": True,
            "WEB_SESSION_COOKIE_HTTPONLY": True,
            "WEB_SESSION_COOKIE_SAMESITE": "lax",
            "PILOT_MIN_AGENT_VERSION": "3.1.50",
        },
        database={"reachable": True, "migrations_status": "ok", "last_restore_drill": {"status": "success"}},
        security={"agent_connection_policy": {"mode": "manual", "status": "ok"}},
        runtime={
            "schedulers": {"inventory_scheduler": "running"},
            "scheduler_details": {
                "inventory_scheduler": {
                    "enabled": True,
                    "running": True,
                    "active_task_count": 2,
                    "duplicate_task_detected": True,
                }
            },
        },
        agents={"below_baseline": 0},
        smoke={"status": "ok", "last_business_smoke": {"status": "success"}},
    )

    assert not any(item["key"] in {"inventory_scheduler_health", "agent_baseline", "agent_connection_policy_controlled"} for item in gates)
    assert any(item["key"] == "migrations_current" for item in gates)


@pytest.mark.no_db
@pytest.mark.parametrize(("outcome", "expected"), [("available", "ok"), ("unavailable", "degraded"), ("forbidden", "degraded"), ("invalid_projection", "degraded"), ("exception", "degraded"), ("timeout", "degraded"), ("retired", "degraded"), ("mismatch", "degraded")])
async def test_endpoint_dependency_is_bounded_and_does_not_change_core_health(monkeypatch, outcome, expected):
    from contextlib import asynccontextmanager
    from types import SimpleNamespace
    from domain_ports.endpoint import EndpointAvailability, EndpointDeviceRef, EndpointDeviceProjection, EndpointUnavailable, EndpointForbidden, EndpointInvalidProjection
    from tech import snapshot as module

    class Port:
        async def availability(self):
            return EndpointAvailability(status="available", code="endpoint_external")
        async def read_device(self, device):
            assert device.external_id == "verified-ref"
            if outcome == "timeout":
                raise TimeoutError("transport-details-must-not-escape")
            if outcome in {"retired", "mismatch"}:
                return EndpointDeviceProjection(device=EndpointDeviceRef(external_id="another-ref") if outcome == "mismatch" else device, display_name="private-hostname", retired=outcome == "retired", last_seen_at=None)
            if outcome == "exception":
                raise RuntimeError("credential=must-never-escape")
            return {"available": EndpointDeviceProjection(device=device, display_name="private-hostname", retired=False, last_seen_at=None),
                    "unavailable": EndpointUnavailable(), "forbidden": EndpointForbidden(), "invalid_projection": EndpointInvalidProjection()}[outcome]
    async def scalar(_query):
        return "verified-ref"
    @asynccontextmanager
    async def session():
        yield SimpleNamespace(scalar=scalar)
    monkeypatch.setattr(module, "get_session", session)
    result = await module.build_endpoint_dependency_snapshot(database_reachable=True, endpoint_port=Port())
    assert result["key"] == "endpoint_dependency" and result["status"] == expected
    assert "private-hostname" not in str(result) and "credential" not in str(result) and "verified-ref" not in str(result)
    assert module.build_database_snapshot_from_overview({"postgres_health": {"reachable": True}})["reachable"] is True


@pytest.mark.no_db
async def test_endpoint_configuration_is_not_proof_of_live_availability(monkeypatch):
    from contextlib import asynccontextmanager
    from types import SimpleNamespace
    from domain_ports.endpoint import EndpointAvailability
    from tech import snapshot as module
    class Port:
        async def availability(self):
            return EndpointAvailability(status="available", code="endpoint_external")
        async def read_device(self, _device):
            pytest.fail("No synthetic health target may be invented")
    async def scalar(_query):
        return None
    @asynccontextmanager
    async def session():
        yield SimpleNamespace(scalar=scalar)
    monkeypatch.setattr(module, "get_session", session)
    result = await module.build_endpoint_dependency_snapshot(database_reachable=True, endpoint_port=Port())
    assert result["status"] == "unknown"
    assert result["details"] == "Доступность не проверена: нет сохранённой привязки устройства."


@pytest.mark.no_db
async def test_endpoint_unconfigured_or_database_down_never_dispatches_device_read():
    from domain_ports.unavailable import UnavailableEndpointPort
    from tech.snapshot import build_endpoint_dependency_snapshot
    unconfigured = await build_endpoint_dependency_snapshot(database_reachable=True, endpoint_port=UnavailableEndpointPort())
    database_down = await build_endpoint_dependency_snapshot(database_reachable=False, endpoint_port=object())
    assert unconfigured["status"] == "degraded"
    assert database_down["status"] == "unknown"


@pytest.mark.no_db
def test_endpoint_dependency_failure_is_a_warning_not_core_blocker():
    from tech.snapshot import build_readiness_gates
    gates = build_readiness_gates(config_values={}, database={}, security={},
        runtime={"services": [{"key": "endpoint_dependency", "status": "degraded", "details": "safe unavailable"}]}, agents={}, smoke={})
    dependency = next(item for item in gates if item["key"] == "endpoint_dependency")
    assert dependency["status"] == "warning"
    assert dependency["severity"] == "warning"


@pytest.mark.no_db
@pytest.mark.parametrize("failed", [False, True])
async def test_tech_device_counts_use_one_bounded_provider_read(monkeypatch, failed):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from domain_ports.endpoint_context import EndpointDeviceFleet
    from domain_ports.endpoint import EndpointUnavailable
    from tech import snapshot as module
    def item(number, online, retired):
        return {"device": {"id": f"00000000-0000-0000-0000-{number:012d}", "device_identifier": str(number), "display_name": str(number), "online": online, "retired_at": "2026-01-01T00:00:00Z" if retired else None, "last_seen_at": None}, "profiles": [], "inventory_summary": None}
    fleet = EndpointDeviceFleet.model_validate({"items": [item(1, True, False), item(2, False, False), item(3, True, True)], "next_cursor": None})
    method = AsyncMock(return_value=EndpointUnavailable() if failed else fleet)
    monkeypatch.setattr(module.DomainPortContainer, "from_config", lambda: SimpleNamespace(endpoint=SimpleNamespace(list_device_fleet=method)))
    result = await module.build_agents_snapshot({"agent_health": {"online": 999}}, {}, True)
    method.assert_awaited_once_with(limit=250)
    if failed:
        assert result["status"] == "unknown"
        assert result["online"] is None and result["offline"] is None
    else:
        assert result["status"] == "available"
        assert result["online"] == 1 and result["offline"] == 1 and result["retired"] == 1
        assert result["total"] == 3
