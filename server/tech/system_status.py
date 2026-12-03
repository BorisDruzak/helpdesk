"""Lightweight host and dependency status for the administration landing page."""

import asyncio
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

from aiohttp import web
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db import get_session
from auth.middleware import require_auth


def _read_memory() -> dict[str, int] | None:
    try:
        fields = {}
        with Path("/proc/meminfo").open(encoding="ascii") as source:
            for line in source:
                name, _, value = line.partition(":")
                if name in {"MemTotal", "MemAvailable"}:
                    fields[name] = int(value.split()[0]) * 1024
        total, available = fields["MemTotal"], fields["MemAvailable"]
    except (OSError, KeyError, IndexError, ValueError):
        return None
    if not 0 <= available <= total or total == 0:
        return None
    return {"used_bytes": total - available, "total_bytes": total}


def _read_resources() -> dict:
    try:
        load = os.getloadavg()
    except (AttributeError, OSError):
        load = None
    try:
        disk = shutil.disk_usage(Path(__file__).parent)
        volume = {"used_bytes": disk.used, "total_bytes": disk.total}
    except OSError:
        volume = None
    return {"cpu_count": os.cpu_count(), "load": load, "memory": _read_memory(), "disk": volume}


async def _postgresql_status() -> str:
    try:
        async with asyncio.timeout(2):
            async with get_session() as session:
                await session.execute(text("SELECT 1"))
    except (OSError, RuntimeError, SQLAlchemyError, TimeoutError):
        return "unavailable"
    return "ok"


@require_auth("admin")
async def handle_tech_system_status(request: web.Request) -> web.Response:
    resources, postgresql = await asyncio.gather(asyncio.to_thread(_read_resources), _postgresql_status())
    observer_runtime = request.app.get("observer_refresh_runtime")
    observer = "unknown"
    if observer_runtime is not None:
        runtime = observer_runtime.status_snapshot()
        observer = runtime.get("health", {}).get("status") or "unknown"
        if not runtime.get("running"):
            observer = "down"
    return web.json_response(
        {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "resources": resources,
            "services": {"helpdesk": "ok", "postgresql": postgresql, "observer": observer},
        },
        headers={"Cache-Control": "no-store"},
    )
