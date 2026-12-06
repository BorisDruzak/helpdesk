"""Fail-closed contracts for the Endpoint diagnostic canary orchestrator."""

from __future__ import annotations

import copy
import hashlib
from urllib.error import HTTPError

import pytest

from scripts.canary.endpoint_diagnostic_canary import (
    CanaryHttpAdapter,
    CanaryManifestError,
    _parser,
    run_command,
    validate_manifest,
    write_redacted_report,
)
import scripts.canary.endpoint_diagnostic_canary as canary_module


pytestmark = pytest.mark.no_db


class _HttpResponse:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self) -> bytes:
        return self._payload


def test_default_canary_http_adapter_uses_explicit_ca_and_rejects_redirects(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class _Opener:
        def open(self, request, *, timeout: int):
            captured["url"] = request.full_url
            captured["timeout"] = timeout
            return _HttpResponse(b'{"status": "ok"}')

    def _create_default_context(*, cafile: str | None = None):
        captured["ca_file"] = cafile
        return object()

    def _https_handler(*, context: object):
        captured["ssl_context"] = context
        return "https-handler"

    def _build_opener(*handlers: object):
        captured["handlers"] = handlers
        return _Opener()

    monkeypatch.setattr(canary_module.ssl, "create_default_context", _create_default_context)
    monkeypatch.setattr(canary_module, "HTTPSHandler", _https_handler)
    monkeypatch.setattr(canary_module, "build_opener", _build_opener)

    result = CanaryHttpAdapter(
        authorization="Bearer test",
        ca_file="/trusted/staging-ca.pem",
    ).call(
        method="GET",
        url="https://helpdesk-staging.sosnadmin.local/api/health",
        payload=None,
        headers={},
    )

    assert result == {"status": "ok"}
    assert captured["ca_file"] == "/trusted/staging-ca.pem"
    assert captured["url"] == "https://helpdesk-staging.sosnadmin.local/api/health"
    assert captured["timeout"] == 15
    assert any(type(handler).__name__ == "_NoRedirectHandler" for handler in captured["handlers"])


def test_default_canary_http_adapter_fails_closed_on_redirect(monkeypatch) -> None:
    class _RedirectingOpener:
        def open(self, _request, *, timeout: int):
            raise HTTPError("https://helpdesk-staging.sosnadmin.local/redirect", 302, "Found", {}, None)

    monkeypatch.setattr(canary_module, "build_opener", lambda *_handlers: _RedirectingOpener())

    with pytest.raises(CanaryManifestError, match="HTTPError"):
        CanaryHttpAdapter(authorization="Bearer test").call(
            method="GET",
            url="https://helpdesk-staging.sosnadmin.local/api/health",
            payload=None,
            headers={},
        )


def test_run_command_passes_helpdesk_ca_file_to_default_adapter(monkeypatch) -> None:
    captured: dict[str, str | None] = {}

    class _Adapter:
        def __init__(self, *, authorization: str | None, ca_file: str | None) -> None:
            captured["authorization"] = authorization
            captured["ca_file"] = ca_file

        def call(self, **_request: object) -> dict[str, object]:
            return {"status": "success", "data": _succeeded_overview()}

    monkeypatch.setattr(canary_module, "CanaryHttpAdapter", _Adapter)
    environment = _apply_environment()
    environment.update(
        {
            "CANARY_HELPDESK_AUTHORIZATION": "Bearer test",
            "CANARY_HELPDESK_CA_FILE": "/trusted/staging-ca.pem",
        }
    )

    assert run_command(
        "observe",
        manifest=_windows_manifest(),
        apply=False,
        env=environment,
        windows_preflight=_windows_preflight_proof(),
    )["status"] == "observed"
    assert captured == {
        "authorization": "Bearer test",
        "ca_file": "/trusted/staging-ca.pem",
    }


def _manifest() -> dict[str, object]:
    return {
        "schema_version": "endpoint_diagnostic_canary_v1",
        "environment": {
            "environment_id": "endpoint-helpdesk-staging",
            "environment_class": "staging",
            "change_id": "CHG-ALT-101",
            "observation_owner": "staging-owner",
        },
        "revisions": {
            "endpoint_repository": "BorisDruzak/endpoint_platform",
            "endpoint_commit": "a" * 40,
            "helpdesk_repository": "BorisDruzak/helpdesk",
            "helpdesk_commit": "b" * 40,
            "endpoint_database_revision": "0011_gateway_wss",
            "helpdesk_database_revision": "137",
            "agent_source_revision": "a" * 40,
            "agent_version": "3.1.99",
        },
        "targets": {
            "endpoint_origin": "https://endpoint-staging.sosnadmin.local",
            "helpdesk_origin": "https://helpdesk-staging.sosnadmin.local",
            "agent_host_safe_label": "alt-canary-70",
            "endpoint_device_id": "00000000-0000-4000-8000-000000000701",
            "helpdesk_ticket_id": "ticket-staging-701",
        },
        "baseline": {"ticket_status": "open", "helpdesk_operation_count": 0, "endpoint_operation_count": 0, "evidence_count": 0, "device_outbox_count": 0, "recorded_at": "2026-08-23T00:00:00Z"},
        "execution": {"canary_id": "canary-701", "caller_idempotency_key_hash": "c" * 64, "local_operation_id": None, "remote_operation_id": None, "started_at": None, "completed_at": None, "final_status": "not_started"},
        "rollback": {"started_at": None, "completed_at": None, "final_endpoint_api_mode": "disabled", "final_helpdesk_port_mode": "unavailable", "final_helpdesk_execution_mode": "legacy"},
        "result": {"success": False, "stop_reason": None, "production_changed": False},
    }


def test_manifest_accepts_staging_dry_run_without_any_mutation_authority() -> None:
    result = validate_manifest(_manifest(), environment="staging", apply=False, env={})

    assert result["environment_class"] == "staging"
    assert result["apply"] is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        (("environment", "environment_class"), "production"),
        (("execution", "caller_idempotency_key_hash"), "not-a-hash"),
        (("result", "production_changed"), True),
    ],
)
def test_manifest_rejects_unsafe_environment_or_execution_values(
    field: tuple[str, str], value: object
) -> None:
    manifest = copy.deepcopy(_manifest())
    manifest[field[0]][field[1]] = value  # type: ignore[index]

    with pytest.raises(CanaryManifestError):
        validate_manifest(manifest, environment="staging", apply=False, env={})


def test_apply_requires_exact_environment_approval_and_does_not_accept_secrets() -> None:
    manifest = _windows_manifest()
    env = _apply_environment()

    assert validate_manifest(
        manifest, environment="staging", apply=True, env=env, staging_proof=_staging_proof()
    )["apply"] is True

    manifest["service_token"] = "forbidden"
    with pytest.raises(CanaryManifestError, match="forbidden"):
        validate_manifest(manifest, environment="staging", apply=False, env={})


def test_windows_v2_manifest_accepts_only_the_strict_schema() -> None:
    manifest = _manifest()
    manifest["schema_version"] = "endpoint_diagnostic_canary_v2"
    manifest["agent"] = {
        "platform": "windows_amd64",
        "host_safe_label": "alt-canary-70",
        "device_id": "00000000-0000-4000-8000-000000000701",
        "service_name": "EndpointAgent",
        "updater_service_name": "EndpointAgentUpdater",
        "source_revision": "a" * 40,
        "version": "3.2.16",
        "package_name": "endpoint-agent-3.2.16.msi",
        "package_sha256": "d" * 64,
    }
    manifest["environment"]["production_changed"] = False

    result = validate_manifest(manifest, environment="staging", apply=False, env={})

    assert result["platform"] == "windows_amd64"


def test_windows_v2_manifest_rejects_unknown_agent_field() -> None:
    manifest = _manifest()
    manifest["schema_version"] = "endpoint_diagnostic_canary_v2"
    manifest["agent"] = {
        "platform": "windows_amd64",
        "host_safe_label": "alt-canary-70",
        "device_id": "00000000-0000-4000-8000-000000000701",
        "service_name": "EndpointAgent",
        "updater_service_name": "EndpointAgentUpdater",
        "source_revision": "a" * 40,
        "version": "3.2.16",
        "package_name": "endpoint-agent-3.2.16.msi",
        "package_sha256": "d" * 64,
        "credential": "forbidden",
    }
    manifest["environment"]["production_changed"] = False

    with pytest.raises(CanaryManifestError, match="forbidden|schema"):
        validate_manifest(manifest, environment="staging", apply=False, env={})


def test_canary_parser_registers_all_commands_with_dry_run_default() -> None:
    parser = _parser()

    for command in ("preflight", "map", "execute", "observe", "verify", "rollback-check", "report"):
        args = parser.parse_args([command, "--manifest", "fixture.json", "--environment", "staging"])

        assert args.command == command
        assert args.apply is False


def _windows_manifest() -> dict[str, object]:
    manifest = _manifest()
    manifest["schema_version"] = "endpoint_diagnostic_canary_v2"
    manifest["environment"]["production_changed"] = False
    manifest["agent"] = {
        "platform": "windows_amd64",
        "host_safe_label": "alt-canary-70",
        "device_id": "00000000-0000-4000-8000-000000000701",
        "service_name": "EndpointAgent",
        "updater_service_name": "EndpointAgentUpdater",
        "source_revision": "a" * 40,
        "version": "3.2.16",
        "package_name": "endpoint-agent-3.2.16.msi",
        "package_sha256": "d" * 64,
    }
    return manifest


def _apply_environment() -> dict[str, str]:
    caller_key = "canary-key-without-ticket-reference"
    return {
        "CANARY_APPROVED": "true",
        "CANARY_ENVIRONMENT": "staging",
        "CANARY_CHANGE_ID": "CHG-ALT-101",
        "CANARY_ENDPOINT_HOST": "endpoint-staging.sosnadmin.local",
        "CANARY_HELPDESK_HOST": "helpdesk-staging.sosnadmin.local",
        "CANARY_AGENT_HOST": "alt-canary-70",
        "CANARY_ENDPOINT_DEVICE_ID": "00000000-0000-4000-8000-000000000701",
        "CANARY_HELPDESK_TICKET_ID": "ticket-staging-701",
        "CANARY_EVIDENCE_ROOT": "/var/lib/helpdesk/canary-evidence",
        "CANARY_AGENT_PLATFORM": "windows_amd64",
        "CANARY_WINDOWS_SERVICE": "EndpointAgent",
        "CANARY_WINDOWS_UPDATER_SERVICE": "EndpointAgentUpdater",
        "CANARY_WINDOWS_MSI_VERSION": "3.2.16",
        "CANARY_WINDOWS_MSI_SHA256": "d" * 64,
        "CANARY_WINDOWS_SOURCE_REVISION": "a" * 40,
        "CANARY_CALLER_IDEMPOTENCY_KEY": caller_key,
    }


def _staging_proof() -> dict[str, object]:
    return {
        "schema_version": "windows_canary_staging_proof_v1",
        "environment_class": "staging",
        "endpoint_host": "endpoint-staging.sosnadmin.local",
        "helpdesk_host": "helpdesk-staging.sosnadmin.local",
        "agent_host_safe_label": "alt-canary-70",
        "dedicated_windows_vm": True,
        "snapshot_or_recovery_point": "snapshot-staging-701",
        "production_identifiers": [],
        "endpoint_database_revision": "0011_gateway_wss",
        "helpdesk_database_revision": "137",
    }


def test_apply_requires_matching_windows_identity_and_technical_staging_proof() -> None:
    manifest = _windows_manifest()
    environment = _apply_environment()

    result = validate_manifest(
        manifest,
        environment="staging",
        apply=True,
        env=environment,
        staging_proof=_staging_proof(),
    )

    assert result["platform"] == "windows_amd64"
    proof = _staging_proof()
    proof["dedicated_windows_vm"] = False
    with pytest.raises(CanaryManifestError, match="dedicated"):
        validate_manifest(manifest, environment="staging", apply=True, env=environment, staging_proof=proof)


def test_apply_accepts_staging_proof_without_snapshot() -> None:
    proof = _staging_proof()
    proof.pop("snapshot_or_recovery_point")

    assert validate_manifest(
        _windows_manifest(), environment="staging", apply=True, env=_apply_environment(), staging_proof=proof
    )["apply"] is True


def test_map_dry_run_does_not_call_route_and_apply_uses_only_existing_admin_route() -> None:
    manifest = _windows_manifest()
    calls: list[dict[str, object]] = []
    adapter = CanaryHttpAdapter(
        request=lambda **request: calls.append(request) or {"status": "ok", "verified": True}
    )

    dry_run = run_command("map", manifest=manifest, apply=False, env={}, adapter=adapter)
    applied = run_command(
        "map",
        manifest=manifest,
        apply=True,
        env=_apply_environment(),
        staging_proof=_staging_proof(),
        windows_preflight=_windows_preflight_proof(),
        adapter=adapter,
    )

    assert dry_run["status"] == "dry_run"
    assert calls == [{
        "method": "PUT",
        "url": "https://helpdesk-staging.sosnadmin.local/api/admin/tickets/ticket-staging-701/endpoint-device-mapping",
        "payload": {
            "schema_version": "endpoint_device_mapping_request_v1",
            "endpoint_device_ref": "00000000-0000-4000-8000-000000000701",
            "replace": False,
            "expected_previous_ref": None,
            "reason": None,
        },
        "headers": {"X-Correlation-ID": "canary-701"},
    }]
    assert applied["status"] == "mapped"


def test_execute_uses_one_hashed_idempotency_key_and_never_includes_ticket_in_payload() -> None:
    manifest = _windows_manifest()
    key = _apply_environment()["CANARY_CALLER_IDEMPOTENCY_KEY"]
    manifest["execution"]["caller_idempotency_key_hash"] = hashlib.sha256(key.encode()).hexdigest()
    calls: list[dict[str, object]] = []
    adapter = CanaryHttpAdapter(
        request=lambda **request: calls.append(request) or {"status": "queued", "operation_id": "local-701", "execution_target": "endpoint_operation"}
    )

    result = run_command(
        "execute",
        manifest=manifest,
        apply=True,
        env=_apply_environment(),
        staging_proof=_staging_proof(),
        windows_preflight=_windows_preflight_proof(),
        adapter=adapter,
    )

    assert result == {"status": "queued", "local_operation_id": "local-701"}
    assert calls[0]["method"] == "POST"
    assert calls[0]["url"].endswith("/api/web/support/tickets/ticket-staging-701/diagnostics/capabilities/endpoint.context.diagnostic.collect/run")
    assert calls[0]["payload"] == {"params": {}}
    assert calls[0]["headers"] == {"X-Idempotency-Key": key, "X-Correlation-ID": "canary-701"}


def _succeeded_overview() -> dict[str, object]:
    return {
        "latest_operations": [{"operation_id": "local-701", "kind": "endpoint_operation", "status": "succeeded"}],
        "endpoint_operations": [{"operation_id": "local-701", "status": "succeeded", "result_available": True}],
        "latest_evidence": [{"id": "evidence-701", "source_type": "endpoint_platform", "status": "succeeded"}],
    }


def _rollback_proof() -> dict[str, object]:
    return {
        "schema_version": "endpoint_diagnostic_rollback_proof_v1",
        "environment_class": "staging",
        "endpoint_operations_api_enabled": False,
        "helpdesk_port_mode": "unavailable",
        "helpdesk_execution_mode": "legacy",
        "new_operations_blocked": True,
        "terminal_evidence_preserved": True,
        "database_downgrade_performed": False,
    }


def _windows_preflight_proof() -> dict[str, object]:
    return {
        "schema_version": "windows_agent_preflight_v1",
        "agent": {
            "platform": "windows_amd64",
            "source_revision": "a" * 40,
            "version": "3.2.16",
        },
        "services": {
            "agent": {
                "name": "EndpointAgent",
                "start_mode": "Automatic",
                "state": "Running",
                "account": "NT AUTHORITY\\LocalService",
                "pid_present": True,
            },
            "updater": {
                "name": "EndpointAgentUpdater",
                "start_mode": "Manual",
                "state": "Stopped",
                "account": "LocalSystem",
            },
        },
        "runtime": {
            "selector_version": "3.2.16",
            "selector_source_revision": "a" * 40,
            "http_fallback": False,
            "helpdesk_reference": False,
        },
        "msi": {"version": "3.2.16", "sha256": "d" * 64},
        "acl": {
            "data_root_protected": True,
            "ordinary_user_read": False,
            "protected_file_reparse": False,
        },
        "network": {
            "strict_tls": True,
            "hostname_valid": True,
            "gateway_wss": True,
            "redirected": False,
            "capability": "context.diagnostic.collect",
        },
        "safe_status": {},
        "completion_proof": {},
    }


@pytest.mark.no_db
def test_preflight_requires_matching_windows_agent_proof() -> None:
    manifest = _windows_manifest()

    result = run_command(
        "preflight",
        manifest=manifest,
        apply=False,
        env={},
        windows_preflight=_windows_preflight_proof(),
    )

    assert result["windows_preflight"] == "READY"
    invalid = _windows_preflight_proof()
    invalid["runtime"]["selector_source_revision"] = "b" * 40  # type: ignore[index]
    with pytest.raises(CanaryManifestError, match="Windows preflight"):
        run_command(
            "preflight",
            manifest=manifest,
            apply=False,
            env={},
            windows_preflight=invalid,
        )


@pytest.mark.no_db
def test_windows_ota_preflight_keeps_core_and_msi_versions_separate() -> None:
    manifest = _windows_manifest()
    manifest["schema_version"] = "endpoint_diagnostic_canary_v3"
    manifest["agent"]["package_version"] = "3.2.16"
    manifest["agent"]["version"] = "3.2.17"
    proof = _windows_preflight_proof()
    proof["agent"]["version"] = "3.2.17"
    proof["runtime"]["selector_version"] = "3.2.17"

    assert validate_manifest(
        manifest, environment="staging", apply=True, env=_apply_environment(),
        staging_proof=_staging_proof(),
    )["apply"] is True
    assert run_command(
        "preflight", manifest=manifest, apply=False, env={}, windows_preflight=proof,
    )["windows_preflight"] == "READY"

    proof["msi"]["version"] = "3.2.17"
    with pytest.raises(CanaryManifestError, match="MSI identity"):
        run_command("preflight", manifest=manifest, apply=False, env={}, windows_preflight=proof)


def test_observe_returns_only_safe_summary_and_verify_requires_exactly_once_terminal_projection() -> None:
    manifest = _windows_manifest()
    calls: list[dict[str, object]] = []
    adapter = CanaryHttpAdapter(
        request=lambda **request: calls.append(request) or {"status": "success", "data": _succeeded_overview()}
    )

    observed = run_command(
        "observe", manifest=manifest, apply=False, env={},
        windows_preflight=_windows_preflight_proof(), adapter=adapter,
    )
    verified = run_command(
        "verify", manifest=manifest, apply=False, env={},
        windows_preflight=_windows_preflight_proof(), adapter=adapter,
    )

    assert observed == {
        "status": "observed",
        "local_operation_count": 1,
        "endpoint_operation_count": 1,
        "evidence_count": 1,
    }
    assert verified == {"status": "verified", "local_operation_id": "local-701", "evidence_id": "evidence-701"}
    assert calls[0]["method"] == "GET"
    assert calls[0]["url"].endswith("/api/web/support/tickets/ticket-staging-701/diagnostics/overview")


@pytest.mark.parametrize(
    "mutate",
    [
        lambda value: value["latest_operations"].append({"operation_id": "duplicate", "kind": "endpoint_operation", "status": "succeeded"}),
        lambda value: value["endpoint_operations"][0].update(status="running"),
        lambda value: value["endpoint_operations"][0].update(result_available=False),
        lambda value: value["latest_evidence"].append({"id": "duplicate", "source_type": "endpoint_platform", "status": "succeeded"}),
        lambda value: value["latest_evidence"][0].update(source_type="legacy_agent"),
    ],
)
def test_verify_rejects_duplicate_or_nonterminal_overview(mutate) -> None:
    overview = _succeeded_overview()
    mutate(overview)
    adapter = CanaryHttpAdapter(request=lambda **_: overview)

    with pytest.raises(CanaryManifestError):
        run_command(
            "verify", manifest=_windows_manifest(), apply=False, env={},
            windows_preflight=_windows_preflight_proof(), adapter=adapter,
        )


def test_rollback_check_requires_an_exact_read_only_proof() -> None:
    result = run_command(
        "rollback-check",
        manifest=_windows_manifest(),
        apply=False,
        env={},
        rollback_proof=_rollback_proof(),
    )

    assert result == {"status": "rollback_verified"}
    proof = _rollback_proof()
    proof["endpoint_operations_api_enabled"] = True
    with pytest.raises(CanaryManifestError, match="rollback"):
        run_command("rollback-check", manifest=_windows_manifest(), apply=False, env={}, rollback_proof=proof)


def _complete_evidence_input() -> dict[str, object]:
    return {
        name: {"status": "recorded"}
        for name in (
            "preflight-environment", "preflight-endpoint", "preflight-helpdesk",
            "preflight-windows-agent", "msi-build", "msi-installation",
            "service-state-before", "mapping", "execution", "endpoint-operation",
            "gateway-delivery", "agent-completion", "helpdesk-operation",
            "diagnostic-evidence", "invariants", "repeat-reconciliation", "rollback",
            "post-rollback-smoke",
        )
    }


def test_report_writer_creates_a_complete_redacted_evidence_package(tmp_path) -> None:
    package = write_redacted_report(
        manifest=_windows_manifest(),
        verification={"status": "verified", "local_operation_id": "local-701", "evidence_id": "evidence-701"},
        evidence_root=tmp_path,
        evidence_input=_complete_evidence_input(),
    )

    package_path = tmp_path / "canary-report-canary-701"
    checksums = (package_path / "SHA256SUMS").read_text(encoding="utf-8")
    expected_files = {
        "manifest.json", "preflight-environment.json", "preflight-endpoint.json",
        "preflight-helpdesk.json", "preflight-windows-agent.json", "msi-build.json",
        "msi-installation.json", "service-state-before.json", "mapping.json",
        "execution.json", "endpoint-operation.json", "gateway-delivery.json",
        "agent-completion.json", "helpdesk-operation.json", "diagnostic-evidence.json",
        "invariants.json", "repeat-reconciliation.json", "rollback.json",
        "post-rollback-smoke.json", "summary.json", "SHA256SUMS",
    }
    assert package == {"package": "canary-report-canary-701", "files": sorted(expected_files)}
    assert {path.name for path in package_path.iterdir()} == expected_files
    assert len(checksums.splitlines()) == len(expected_files) - 1
    recorded = {name: digest for digest, name in (line.split("  ", 1) for line in checksums.splitlines())}
    for path in package_path.glob("*.json"):
        assert recorded[path.name] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert "ticket-staging-701" not in (package_path / "summary.json").read_text(encoding="utf-8")


def test_report_writer_rejects_missing_or_sensitive_evidence_input(tmp_path) -> None:
    arguments = {
        "manifest": _windows_manifest(),
        "verification": {"status": "verified", "local_operation_id": "local-701", "evidence_id": "evidence-701"},
        "evidence_root": tmp_path,
    }

    with pytest.raises(CanaryManifestError, match="evidence input"):
        write_redacted_report(**arguments, evidence_input={})
    evidence = _complete_evidence_input()
    evidence["gateway-delivery"] = {"raw_log": "forbidden"}
    with pytest.raises(CanaryManifestError, match="forbidden"):
        write_redacted_report(**arguments, evidence_input=evidence)
