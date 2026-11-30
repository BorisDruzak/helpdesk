"""Write Bot API attachments into the canonical Studio session asset scope."""

import uuid

from app.db.request_scenario_models import RequestStudioAsset
from config import ARTIFACT_MAX_BYTES, UPLOAD_DIR
from tickets.request_scenario_assets import answer_asset_scope, asset_mime_type, safe_asset_name


async def upload_scenario_file(api, repo, row, runtime, payload, field_key, file_id):
    scope = await answer_asset_scope(repo, row, runtime, payload, field_key)
    asset_id = str(uuid.uuid4())
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    path = UPLOAD_DIR / ("studio_" + asset_id + ".bin")
    try:
        raw_name, size, digest = await api.download_file(file_id, path, limit=min(20 * 1024 * 1024, ARTIFACT_MAX_BYTES))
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
