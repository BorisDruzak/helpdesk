"""Read registered UI_VPN observations with a separate read-only credential."""

import json
import os
import ssl
from datetime import datetime, timedelta, timezone
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path
from urllib.parse import urlsplit

import aiohttp


_UNAVAILABLE = ("unavailable", "UI_VPN недоступен.")
_MISSING = ("not_configured", "Для выбранного входа нет подтверждённого наблюдения UI_VPN.")
_SERVICE_STATUS = {
    "ok": ("ok", "UI_VPN: проверки сервиса проходят."),
    "warn": ("warning", "UI_VPN: часть проверок сервиса требует внимания."),
    "critical": ("failed", "UI_VPN: обязательная проверка сервиса не проходит."),
    "unknown": ("unknown", "UI_VPN: состояние сервиса не подтверждено."),
}
_WEBSITE_STATUS = {
    "ok": ("ok", "UI_VPN: сайт ответил."),
    "challenge": ("warning", "UI_VPN: сайт показал защитную страницу."),
    "login_redirect": ("ok", "UI_VPN: сайт перенаправил на вход."),
    "dns_error": ("failed", "UI_VPN: имя сайта не разрешилось."),
    "tls_error": ("failed", "UI_VPN: не удалось установить TLS сайта."),
    "connect_error": ("failed", "UI_VPN: не удалось подключиться к сайту."),
    "timeout": ("failed", "UI_VPN: сайт не ответил вовремя."),
    "auth_required": ("warning", "UI_VPN: сайт требует авторизацию."),
    "forbidden": ("warning", "UI_VPN: сайт отклонил запрос."),
    "http_error": ("failed", "UI_VPN: сайт вернул ошибку HTTP."),
}


def _observation(status, checked_at, *, stale=False):
    if not isinstance(checked_at, str) or len(checked_at) > 40:
        return ("unknown", "UI_VPN: время проверки не подтверждено.")
    stamp = datetime.fromisoformat(checked_at)
    if stamp.tzinfo is None:
        return ("unknown", "UI_VPN: часовой пояс проверки не подтверждён.")
    age = datetime.now(timezone.utc) - stamp
    if stale or age > timedelta(minutes=15) or age < -timedelta(minutes=1):
        return ("stale", f"UI_VPN: актуального наблюдения нет. Время наблюдения {stamp.isoformat()}.")
    code, summary = status
    return code, f"{summary} Время наблюдения {stamp.isoformat()}."


def _website(report, host):
    if report.get("origin") != "vpn-server":
        return _UNAVAILABLE
    rows = [row for row in report.get("sites", []) if urlsplit(row.get("url", "")).hostname == host]
    if len(rows) != 1:
        return _MISSING
    row, = rows
    http_status = row.get("http_status")
    if row.get("status") not in {"challenge", "login_redirect"} and http_status in (401, 403):
        outcome = _WEBSITE_STATUS["auth_required" if http_status == 401 else "forbidden"]
    else:
        outcome = _WEBSITE_STATUS.get(row.get("status"), ("unknown", "UI_VPN: проверка сайта не завершена."))
    status, summary = _observation(
        outcome, row.get("checked_at") or report.get("checked_at"), stale=report.get("stale") is not False,
    )
    target = f"Сайт {host}"
    if status not in {"stale", "unknown"} and type(http_status) is int and 100 <= http_status <= 599:
        target += f", HTTP {http_status}"
    return status, f"{summary} {target}."


async def _fetch(client, origin, path, *, params=None):
    async with client.get(origin + path, params=params, allow_redirects=False) as response:
        if response.status in {401, 403}:
            raise PermissionError
        if response.status != 200 or response.content_type != "application/json":
            raise ValueError
        body = bytearray()
        async for chunk in response.content.iter_chunked(16_384):
            body.extend(chunk)
            if len(body) > 1_048_576:
                raise ValueError
    return json.loads(body)


async def _services(client, origin, targets):
    offset = 0
    stamp = None
    results = {}
    for _ in range(5):
        response = await _fetch(client, origin, "/api/v1/network/infrastructure",
                                params={"view": "services", "service_offset": offset})
        snapshot = response["infrastructure"]
        if snapshot.get("availability") in {"missing", "invalid"}:
            return dict.fromkeys(targets, _UNAVAILABLE)
        if stamp is not None and snapshot.get("snapshotAt") != stamp:
            outcome = ("unknown", "UI_VPN: набор наблюдений обновился во время чтения.")
            return {target: outcome for target in targets}
        stamp = snapshot.get("snapshotAt")
        audit = snapshot["serviceAudit"]
        for row in audit["services"]:
            key = row.get("id")
            if key in targets:
                results[key] = _observation(
                    _SERVICE_STATUS.get(row.get("status"), _SERVICE_STATUS["unknown"]),
                    row.get("lastCheckedAt") or stamp,
                    stale=bool(row.get("stale")) or snapshot.get("availability") in {"stale", "snapshot_delayed"},
                )
        if targets <= results.keys():
            break
        next_offset = audit.get("nextOffset")
        if type(next_offset) is not int or not offset < next_offset <= 600:
            break
        offset = next_offset
    return {target: results.get(target, _MISSING) for target in targets}


async def _central_wan(client, origin):
    channels = {"wan:rtk": "Ростелеком", "wan:is74": "Интерсвязь"}
    observations = await _services(client, origin, channels.keys())
    statuses = {value[0] for value in observations.values()}
    status = "ok" if statuses == {"ok"} else "warning"
    text = " ".join(f"{label}. {observations[key][1]}" for key, label in channels.items())
    return status, text


async def _vipnet_route(client, origin, target):
    try:
        response = await _fetch(client, origin, "/api/v1/network/vipnet-route", params={"target": target})
        row = response["data"]
        if row["target"] != target:
            raise ValueError("unexpected route target")
        status = row["state"]
        if status != "not_observed" and IPv4Address(target) not in IPv4Network(row["prefix"]):
            raise ValueError("unexpected route prefix")
        outcome = {
            "via_vipnet": ("ok", f"Центральный MikroTik: для {target} наблюдается маршрут через ViPNet."),
            "other_route": ("warning", f"Центральный MikroTik: для {target} наблюдается другой маршрут."),
            "ambiguous": ("warning", f"Центральный MikroTik: для {target} наблюдаются разные маршруты."),
            "not_observed": ("unknown", f"Центральный MikroTik: маршрут ViPNet для {target} не подтверждён."),
        }[status]
        return _observation(outcome, row["checked_at"])
    except (OSError, aiohttp.ClientError, TimeoutError, ValueError, TypeError, KeyError, AttributeError):
        state, summary = (await _services(client, origin, {"vipnet-routing"}))["vipnet-routing"]
        if state == "ok":
            state = "unknown"
        return state, f"UI_VPN: адресное наблюдение для {target} недоступно. {summary}"


async def read_ui_vpn_monitor(monitor):
    if monitor is None:
        return _MISSING
    origin = os.getenv("HELPDESK_UI_VPN_READ_BASE_URL", "").strip().rstrip("/")
    token_path = os.getenv("HELPDESK_UI_VPN_READ_TOKEN_FILE", "").strip()
    if not origin or not token_path:
        return ("not_configured", "Чтение наблюдений UI_VPN не настроено.")
    try:
        parsed = urlsplit(origin)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
                or parsed.path or parsed.query or parsed.fragment or parsed.port == 0
                or any(c.isspace() for c in origin) or chr(92) in origin):
            return _UNAVAILABLE
        with Path(token_path).open(encoding="ascii") as source:
            token = source.read(4097).strip()
        if not 32 <= len(token) <= 4096 or not token.isprintable() or any(c.isspace() for c in token):
            return _UNAVAILABLE
        tls = ssl.create_default_context(cafile=os.getenv("HELPDESK_UI_VPN_READ_CA_FILE") or None)
        connector = aiohttp.TCPConnector(ssl=tls)
        async with aiohttp.ClientSession(
            connector=connector, timeout=aiohttp.ClientTimeout(total=4),
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        ) as client:
            kind, target = monitor
            if kind == "websites":
                response = await _fetch(client, origin, "/api/v1/network/websites")
                return _website(response["data"], target)
            if kind == "services":
                return (await _services(client, origin, {target}))[target]
            if kind == "vipnet_route":
                return await _vipnet_route(client, origin, target)
            if monitor == ("wan", "central"):
                return await _central_wan(client, origin)
            return _MISSING
    except PermissionError:
        return ("unavailable", "UI_VPN отклонил запрос на чтение наблюдений.")
    except (OSError, aiohttp.ClientError, TimeoutError, ValueError, TypeError, KeyError, AttributeError):
        return _UNAVAILABLE
