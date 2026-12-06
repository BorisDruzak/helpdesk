"""Export an allowlisted snapshot and serve it on a separate UI_VPN listener."""

import asyncio
import hashlib
import hmac
import ipaddress
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
from contextlib import closing
from urllib.parse import urlsplit


_KIND = "helpdesk_ui_vpn_observations_v1"
_SERVICE_PATH = "/api/v1/network/infrastructure"
_WEBSITE_PATH = "/api/v1/network/websites"
_VIPNET_ROUTE_PATH = "/api/v1/network/vipnet-route"
_SERVICE_QUERIES = {b"view=services&service_offset=0", b"service_offset=0&view=services"}
_SERVICE_STATES = {"ok", "warn", "critical", "unknown"}
_WEBSITE_STATES = {
    "ok", "challenge", "login_redirect", "dns_error", "tls_error", "connect_error", "timeout",
    "auth_required", "forbidden", "http_error", "pending",
}
_FILES = Path("/var/lib/helpdesk-ui-vpn-observations")
_ROUTES = Path("/var/lib/helpdesk-ui-vpn-routes/routes.json")
_ROUTE_KIND = "helpdesk_ui_vpn_routes_v1"
_MAX_FEED = 32768


def project_observations(infrastructure, websites, service_ids, website_hosts):
    observed_services = []
    for row in infrastructure.get("serviceAudit", {}).get("services", []):
        if row.get("id") in service_ids:
            status = row.get("status")
            observed_services.append({"id": row["id"], "status": status if status in _SERVICE_STATES else "unknown"})
    observed_websites = []
    if websites.get("origin") == "vpn-server":
        for row in websites.get("sites", []):
            url = urlsplit(row.get("url", ""))
            if url.scheme not in {"https", "http"} or url.hostname not in website_hosts:
                continue
            status, code = row.get("status"), row.get("http_status")
            observed_websites.append({
                "url": f"{url.scheme}://{url.hostname}/",
                "status": status if status in _WEBSITE_STATES else "pending",
                "http_status": code if type(code) is int and 100 <= code <= 599 else None,
                **({"checked_at": row["checked_at"]} if isinstance(row.get("checked_at"), str) else {}),
            })
    return {
        "schema_version": _KIND,
        "infrastructure": {
            "availability": infrastructure.get("availability"),
            "snapshotAt": infrastructure.get("snapshotAt"),
            "serviceAudit": {"nextOffset": None, "services": observed_services},
        },
        "websites": {
            "origin": "vpn-server",
            "checked_at": websites.get("checked_at"),
            "stale": websites.get("stale") is not False,
            "sites": observed_websites,
        },
    }


def project_vipnet_routes(database):
    with closing(sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True, timeout=2)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        sources = db.execute(
            "SELECT id, last_status, last_collect_at FROM network_sources WHERE name=? AND enabled=1",
            ("mikrotik-main",),
        ).fetchall()
        if len(sources) != 1 or sources[0][1] not in {"ok", "success"} or not sources[0][2]:
            raise ValueError("central route observation unavailable")
        source_id, _, stamp = sources[0]
        rows = db.execute(
            "SELECT dst_address, gateway, last_seen_at FROM network_routes "
            "WHERE source_id=? AND routing_table='main' AND active=1 AND disabled=0 LIMIT 513",
            (source_id,),
        ).fetchall()
    if not rows or len(rows) > 512 or any(seen != stamp for _, _, seen in rows):
        raise ValueError("central route observation incomplete")
    active = {(ipaddress.IPv4Network(prefix), gateway == "192.168.100.20")
              for prefix, gateway, _ in rows if ":" not in prefix}
    protected = {prefix for prefix, via in active if via and prefix.prefixlen > 0}
    scoped = sorted((prefix, via) for prefix, via in active
                    if any(prefix.subnet_of(allowed) for allowed in protected))
    return {"schema_version": _ROUTE_KIND, "checked_at": stamp,
            "routes": [{"prefix": str(prefix), "via_vipnet": via} for prefix, via in scoped]}


def _vipnet_route(feed, target):
    matches = [(prefix, row["via_vipnet"]) for row in feed["routes"]
               if target in (prefix := ipaddress.IPv4Network(row["prefix"]))]
    result = {"target": str(target), "checked_at": feed["checked_at"], "state": "not_observed"}
    if matches:
        longest = max(prefix.prefixlen for prefix, _ in matches)
        candidates = [(prefix, via) for prefix, via in matches if prefix.prefixlen == longest]
        directions = {via for _, via in candidates}
        result.update(prefix=str(candidates[0][0]),
                      state="via_vipnet" if directions == {True} else "other_route" if directions == {False} else "ambiguous")
    return result


def _read_feed(path, kind=_KIND):
    with path.open("rb") as handle:
        raw = handle.read(_MAX_FEED + 1)
    if len(raw) > _MAX_FEED:
        raise ValueError("observation snapshot too large")
    feed = json.loads(raw)
    if feed.get("schema_version") != kind:
        raise ValueError("unknown observation snapshot")
    return feed


async def _reply(send, status, payload):
    raw = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    await send({"type": "http.response.start", "status": status, "headers": [
        (b"content-type", b"application/json"), (b"cache-control", b"no-store"),
        (b"content-length", str(len(raw)).encode("ascii")),
    ]})
    await send({"type": "http.response.body", "body": raw})


def create_app(source=None, peer=None, digest=None, *, route_source=None):
    """ASGI3 factory for Uvicorn with proxy headers and WebSocket disabled."""
    source = source if source is not None else _FILES / "observations.json"
    route_source = route_source if route_source is not None else _ROUTES
    peer = str(ipaddress.IPv4Address(peer if peer is not None else os.environ["HELPDESK_OBSERVATIONS_PEER"]))
    if digest is None:
        cred = Path(os.environ["CREDENTIALS_DIRECTORY"]) / "token.sha256"
        digest = cred.read_text(encoding="ascii").strip()
    if re.fullmatch(r"[a-f0-9]{64}", digest) is None:
        raise ValueError("invalid observer credential")

    async def app(scope, _receive, send):
        path, query = scope["path"], scope["query_string"]
        if path not in {_SERVICE_PATH, _WEBSITE_PATH, _VIPNET_ROUTE_PATH}:
            return await _reply(send, 404, {"status": "not_found"})
        if scope["method"] != "GET":
            return await _reply(send, 405, {"status": "method_not_allowed"})
        if (scope.get("client") or (None,))[0] != peer:
            return await _reply(send, 403, {"status": "forbidden"})
        values = [value for key, value in scope["headers"] if key.lower() == b"authorization"]
        token = values[0].removeprefix(b"Bearer ") if len(values) == 1 and values[0].startswith(b"Bearer ") else b""
        if not 32 <= len(token) <= 4096 or not hmac.compare_digest(hashlib.sha256(token).hexdigest(), digest):
            return await _reply(send, 401, {"status": "unauthorized"})
        if (path == _SERVICE_PATH and query not in _SERVICE_QUERIES) or (path == _WEBSITE_PATH and query):
            return await _reply(send, 404, {"status": "not_found"})
        if path == _VIPNET_ROUTE_PATH:
            match = re.fullmatch(rb"target=([0-9.]{7,15})", query)
            try:
                target = ipaddress.IPv4Address(match[1].decode("ascii")) if match else None
            except ValueError:
                target = None
            if target is None:
                return await _reply(send, 404, {"status": "not_found"})
            try:
                routes = await asyncio.to_thread(_read_feed, route_source, _ROUTE_KIND)
                result = _vipnet_route(routes, target)
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                return await _reply(send, 503, {"status": "unavailable"})
            return await _reply(send, 200, {"status": "ok", "data": result})
        try:
            feed = await asyncio.to_thread(_read_feed, source)
            data = ({"infrastructure": feed["infrastructure"]} if path == _SERVICE_PATH
                    else {"data": feed["websites"]})
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            return await _reply(send, 503, {"status": "unavailable"})
        return await _reply(send, 200, {"status": "ok", **data})
    return app


def publish_observations():
    sys.path.insert(0, "/opt/openvpn-web")
    from app.config import get_settings
    from app.infrastructure_map import load_infrastructure_map, summarize_services
    from app.website_checks import report

    config = json.loads(Path("/etc/openvpn-web/helpdesk-observations/profiles.json").read_text(encoding="utf-8"))
    service_ids, website_hosts = set(config["service_ids"]), set(config["website_hosts"])
    if not 1 <= len(service_ids) <= 64 or not 1 <= len(website_hosts) <= 32:
        raise ValueError("invalid observation profile scope")
    infrastructure = summarize_services(
        load_infrastructure_map(get_settings().infrastructure_map_snapshot_path),
        service_ids=service_ids,
    )
    payload = project_observations(infrastructure, report(), service_ids, website_hosts)
    _publish(payload, _FILES / "observations.json")


def _publish(payload, path):
    raw = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    if len(raw) > _MAX_FEED:
        raise ValueError("observation projection too large")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(raw)
        temporary.chmod(0o640)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["vipnet-routes"]:
        _publish(project_vipnet_routes(Path("/var/lib/netctl/netctl.sqlite")), _ROUTES)
    else:
        publish_observations()
