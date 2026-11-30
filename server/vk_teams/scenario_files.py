"""Exchange files within the current Studio session scope."""

import uuid

from sqlalchemy import select

from app.db.request_scenario_models import RequestStudioAsset, RequestStudioScenarioVersion
from config import ARTIFACT_MAX_BYTES, UPLOAD_DIR
from tickets.request_scenario_assets import answer_asset_scope, asset_metadata, asset_mime_type, safe_asset_name
from vk_teams.api import VkTeamsFile


MAX_FILE_BYTES = min(20 * 1024 * 1024, ARTIFACT_MAX_BYTES)


async def upload_scenario_file(api, repo, row, runtime, payload, field_key, file_id):
    scope = await answer_asset_scope(repo, row, runtime, payload, field_key)
    asset_id = str(uuid.uuid4())
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    path = UPLOAD_DIR / ("studio_" + asset_id + ".bin")
    try:
        raw_name, size, digest = await api.download_file(file_id, path, limit=MAX_FILE_BYTES)
        name = safe_asset_name(raw_name)
        repo.session.add(RequestStudioAsset(
            id=asset_id, owner_actor_id=repo.owner, storage_path=path.name, name=name,
            mime_type=asset_mime_type(name), size_bytes=size, sha256=digest, **scope,
        ))
        await repo.session.flush()
        await repo._audit(row, "attachment_upload")
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return name


async def scenario_materials(session, version_id: str, references: list[dict]) -> tuple[VkTeamsFile, ...]:
    """Resolve only references from the caller's fresh, authorized step projection."""
    version = await session.get(RequestStudioScenarioVersion, version_id)
    refs = {ref["asset_id"]: ref for ref in references}
    rows = await session.scalars(select(RequestStudioAsset).where(
        RequestStudioAsset.id.in_(refs),
        RequestStudioAsset.scenario_id == version.scenario_id,
        RequestStudioAsset.removed_at.is_(None),
        RequestStudioAsset.size_bytes <= MAX_FILE_BYTES,
    ))
    assets = {asset.id: asset for asset in rows}
    root = UPLOAD_DIR.resolve()
    files = []
    for identifier, ref in refs.items():
        asset = assets.get(identifier)
        if asset is None or asset_metadata(asset) != ref:
            continue
        try:
            path = (root / asset.storage_path).resolve()
            if not path.is_relative_to(root) or not path.is_file() or path.stat().st_size != asset.size_bytes:
                continue
        except (OSError, RuntimeError):
            continue
        name = safe_asset_name(asset.name)
        files.append(VkTeamsFile(path, name, asset_mime_type(name), "Материал к шагу обращения"))
    return tuple(files)
