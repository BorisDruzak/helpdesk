"""Server-side UI_VPN route inspection for Helpdesk playbooks."""

import json
import os
import ssl
from dataclasses import dataclass
from datetime import datetime
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlsplit

import aiohttp

from diagnostics.capability_models import CapabilityDescriptor, DiagnosticEvidencePreview

CAPABILITY_ID = "ui_vpn.linux_route"
CHECK_PATH = "/api/v1/network/diagnostics/checks"
MAX_RESPONSE_BYTES = 16_384
ROUTE_SUMMARIES = {
    "route_found": "На сервере UI_VPN найден маршрут до настроенной цели.",
    "no_route": "На сервере UI_VPN отсутствует маршрут до настроенной цели.",
}

ROUTE_CAPABILITY = CapabilityDescriptor(
    id=CAPABILITY_ID,
    title="UI_VPN: проверить маршрут",
    description="Проверяет маршрут с сервера UI_VPN до цели, заданной в настройках Helpdesk.",
    provider_id="ui_vpn",
    provider_type="server_connector",
    execution_target="server_connector",
    integration_key="ui_vpn",
    requires_integration=True,
    requires_credentials=True,
    required_permission="ticket.playbook.run",
    platforms=["any"],
    params_schema={"type": "object", "additionalProperties": False},
    output_schema={
        "type": "object",
        "properties": {"route_status": {"type": "string", "enum": list(ROUTE_SUMMARIES)}},
    },
    evidence={"produces_evidence": True, "kind": "network.route", "domain": "network", "perspective": "ui_vpn"},
    source="server_connector",
)


@dataclass(frozen=True)
class RouteConfiguration:
    base_url: str
    destination: str
    token_file: Path
    ca_file: str | None


def route_configuration() -> tuple[RouteConfiguration | None, str | None]:
    base_url = os.getenv("HELPDESK_UI_VPN_BASE_URL", "").strip()
    destination = os.getenv("HELPDESK_UI_VPN_ROUTE_DESTINATION", "").strip()
    ca_file = os.getenv("HELPDESK_UI_VPN_CA_FILE", "").strip() or None
    try:
        origin = urlsplit(base_url)
        port = origin.port
        if (origin.scheme != "https" or not origin.hostname or origin.username is not None
                or origin.path not in {"", "/"} or origin.query or origin.fragment or port == 0
                or any(character.isspace() for character in base_url) or "\\" in base_url
                or "%" in destination or (ca_file and not Path(ca_file).is_file())):
            return None, "INTEGRATION_NOT_CONFIGURED"
        address = str(ip_address(destination))
    except (ValueError, OSError):
        return None, "INTEGRATION_NOT_CONFIGURED"
    token_path = os.getenv("HELPDESK_UI_VPN_TOKEN_FILE", "").strip()
    if not token_path or not Path(token_path).is_file():
        return None, "CREDENTIALS_MISSING"
    return RouteConfiguration(base_url.rstrip("/"), address, Path(token_path), ca_file), None


def _failure(code: str, message: str) -> dict:
    return {"status": "error", "error_code": code, "message": message}


async def run_route_check(params: dict) -> dict:
    if params:
        return _failure("UI_VPN_PARAMS_INVALID", "Цель проверки задаётся в настройках Helpdesk.")
    configuration, error = route_configuration()
    if configuration is None:
        return _failure(error or "INTEGRATION_NOT_CONFIGURED", "Проверка маршрута UI_VPN не настроена.")
    try:
        with configuration.token_file.open(encoding="ascii") as source:
            token = source.read(4097).strip()
        if not 32 <= len(token) <= 4096 or not token.isprintable() or any(ch.isspace() for ch in token):
            return _failure("CREDENTIALS_MISSING", "Учётные данные UI_VPN недоступны.")
    except (OSError, ValueError):
        return _failure("CREDENTIALS_MISSING", "Учётные данные UI_VPN недоступны.")
    try:
        tls = ssl.create_default_context(cafile=configuration.ca_file)
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=7)) as http:
            async with http.post(
                configuration.base_url + CHECK_PATH,
                json={"check": "linux_route", "destination": configuration.destination},
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                ssl=tls,
                allow_redirects=False,
            ) as response:
                if response.status in {401, 403}:
                    return _failure("UI_VPN_ACCESS_DENIED", "UI_VPN отклонил запрос Helpdesk.")
                if response.status != 200 or response.content_type != "application/json":
                    return _failure("UI_VPN_UNAVAILABLE", "Сетевой API UI_VPN недоступен.")
                raw = bytearray()
                async for chunk in response.content.iter_chunked(4096):
                    raw.extend(chunk)
                    if len(raw) > MAX_RESPONSE_BYTES:
                        return _failure("UI_VPN_INVALID_RESPONSE", "UI_VPN вернул слишком большой ответ.")
        payload = json.loads(raw)
    except (OSError, TimeoutError, aiohttp.ClientError):
        return _failure("UI_VPN_UNAVAILABLE", "Сетевой API UI_VPN недоступен.")
    except ValueError:
        return _failure("UI_VPN_INVALID_RESPONSE", "UI_VPN вернул некорректный ответ.")

    data = payload.get("data") if isinstance(payload, dict) and payload.get("status") == "ok" else None
    if not isinstance(data, dict) or data.get("check") != "linux_route" or data.get("target") != configuration.destination:
        return _failure("UI_VPN_INVALID_RESPONSE", "Ответ UI_VPN не соответствует проверке.")
    status = data.get("status")
    if not isinstance(status, str) or status not in ROUTE_SUMMARIES:
        return _failure("UI_VPN_CHECK_FAILED", "UI_VPN не завершил проверку маршрута.")
    try:
        checked_at = datetime.fromisoformat(data["checked_at"])
        if checked_at.tzinfo is None:
            raise ValueError("missing offset")
    except (KeyError, TypeError, ValueError):
        return _failure("UI_VPN_INVALID_RESPONSE", "Ответ UI_VPN не содержит времени проверки.")

    summary = ROUTE_SUMMARIES[status]
    source_id = f"{CAPABILITY_ID}:{checked_at.isoformat()}"
    return {
        "status": "success",
        "diagnostic_status": "warning" if status == "no_route" else "ok",
        "route_status": status,
        "checked_at": checked_at.isoformat(),
        "output": {"route_status": status, "checked_at": checked_at.isoformat()},
        "source_id": source_id,
        "summary": summary,
        "evidence_preview": DiagnosticEvidencePreview(
            kind="network.route",
            domain="network",
            perspective="ui_vpn",
            title=ROUTE_CAPABILITY.title,
            summary=summary,
            status="success",
            source_type="server_connector",
            source_id=source_id,
            artifact_refs=[],
        ).to_dict(),
    }
