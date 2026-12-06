"""Plan or provision Request Studio diagnostics on the selected Helpdesk database."""

import argparse
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

from sqlalchemy import select, text

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "server"), str(ROOT)]

from app.db import get_session, init_db, shutdown_db
from app.db.engine import get_session_maker
from app.db.models import Playbook, PlaybookStep, PlaybookVersion
from app.repos.playbook_repo import PlaybookRepo
from auth.context import AuthContext, AuthType
from playbooks.catalog_diagnostics import PLAYBOOK_KEY, PLAYBOOK_VERSION, catalog_diagnostic_playbook, matches_catalog_diagnostic_steps
from scripts.helpdesk_monitored_services import (
    PRODUCTION_DATABASES, publish_monitored_services, require_catalog_diagnostics_target,
)
from scripts.helpdesk_phase1_catalog import STAGING_DATABASE


async def provision_playbook(session, *, apply, expected_database=STAGING_DATABASE):
    await require_catalog_diagnostics_target(session, expected_database=expected_database, apply=apply)
    if apply:
        await session.execute(text("SELECT pg_advisory_xact_lock(20261203, 2)"))
    expected = catalog_diagnostic_playbook()
    playbook = await session.scalar(select(Playbook).where(Playbook.key == PLAYBOOK_KEY))
    if playbook is not None:
        if playbook.archived or playbook.owner != expected["playbook"]["owner"]:
            raise ValueError("Reserved diagnostics playbook is in use")
        version = await session.scalar(select(PlaybookVersion).where(
            PlaybookVersion.playbook_id == playbook.id, PlaybookVersion.version == PLAYBOOK_VERSION,
        ))
        if version is not None:
            persisted = await PlaybookRepo(session).get_version_with_steps(version.id)
            if (version.status != "published" or version.manifest_json != expected["manifest"]
                    or persisted is None or not matches_catalog_diagnostic_steps(persisted[1])):
                raise ValueError("Reserved diagnostics playbook differs from prepared definition")
            return {"playbook": PLAYBOOK_KEY, "published": True, "changed": False}
    if not apply:
        return {"playbook": PLAYBOOK_KEY, "published": False, "changed": False}
    if playbook is None:
        playbook = Playbook(**expected["playbook"])
        session.add(playbook)
        await session.flush()
    version = PlaybookVersion(playbook_id=playbook.id, version=PLAYBOOK_VERSION, manifest_json=expected["manifest"],
                              status="published", published_at=datetime.now(timezone.utc))
    session.add(version)
    await session.flush()
    session.add_all(PlaybookStep(playbook_version_id=version.id, **step) for step in expected["steps"])
    await session.flush()
    return {"playbook": PLAYBOOK_KEY, "published": True, "changed": True}


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("component", choices=("playbook", "services"))
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--fingerprint")
    parser.add_argument("--expected-database", choices=(STAGING_DATABASE, *sorted(PRODUCTION_DATABASES)),
                        default=STAGING_DATABASE)
    opts = parser.parse_args()
    if opts.apply and opts.component == "services" and not opts.fingerprint:
        parser.error("--apply services requires the fingerprint from a fresh plan")
    await init_db()
    try:
        if opts.component == "playbook":
            async with get_session() as session:
                result = await provision_playbook(session, apply=opts.apply, expected_database=opts.expected_database)
                if opts.apply:
                    await session.commit()
        else:
            auth = AuthContext("catalog-diagnostics-provision", "admin", AuthType.SYSTEM)
            result = await publish_monitored_services(
                get_session_maker(), auth, apply=opts.apply, expected_fingerprint=opts.fingerprint,
                expected_database=opts.expected_database,
            )
            result.pop("definitions", None)
        print(json.dumps({**result, "database": opts.expected_database}, ensure_ascii=False))
    finally:
        await shutdown_db()


if __name__ == "__main__":
    asyncio.run(main())
