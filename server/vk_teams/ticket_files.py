"""Ticket-scoped files exchanged in a requester's private VK Teams chat."""

import uuid
from datetime import datetime, timezone

from app.repos.artifacts_repo import ArtifactsRepo
from app.services.artifact_service import active_requester_account_created_at
from config import ARTIFACT_MAX_BYTES, UPLOAD_DIR
from mail_service.models import MailInboundTicket
from tickets.request_scenario_assets import asset_mime_type, safe_asset_name
from vk_teams.api import VkTeamsFile


MAX_FILE_BYTES = min(20 * 1024 * 1024, ARTIFACT_MAX_BYTES)


async def save_reply_file(session, ticket, api, provider_file_id, *, requester_login: str):
    requester_created_at = None
    if await session.get(MailInboundTicket, ticket.ticket_id) is not None:
        requester_created_at = await active_requester_account_created_at(session, requester_login)
    identifier = str(uuid.uuid4())
    path = UPLOAD_DIR / ("vk_reply_" + identifier + ".bin")
    try:
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        raw_name, size, digest = await api.download_file(provider_file_id, path, limit=MAX_FILE_BYTES)
        name = safe_asset_name(raw_name)
        mime_type = asset_mime_type(name)
        await ArtifactsRepo(session).create(
            identifier, path.name, name, mime_type, size, digest,
            ticket.device_id, kind="screenshot" if mime_type.startswith("image/") else "file",
            ticket_id=ticket.ticket_id,
            mail_requester_upload_login=requester_login if requester_created_at is not None else None,
            mail_requester_upload_created_at=requester_created_at,
        )
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return identifier, path


async def public_message_files(session, ticket, message: dict) -> tuple[VkTeamsFile, ...]:
    """The caller must resolve the requester and the public event on this ticket."""
    refs = message.get("attachment_refs")
    ids = [value for value in refs[:10] if isinstance(value, str)] if isinstance(refs, list) else []
    attachments = message.get("attachments")
    if isinstance(attachments, list):
        ids.extend(item["artifact_id"] for item in attachments[:10]
                   if isinstance(item, dict) and isinstance(item.get("artifact_id"), str))
    root = UPLOAD_DIR.resolve()
    repo = ArtifactsRepo(session)
    now = datetime.now(timezone.utc)
    files = []
    for identifier in list(dict.fromkeys(ids))[:10]:
        artifact = await repo.get_by_id(identifier)
        if (artifact is None or artifact.ticket_id != ticket.ticket_id or artifact.size_bytes > MAX_FILE_BYTES
                or (artifact.expires_at is not None and artifact.expires_at <= now)):
            continue
        try:
            path = (root / artifact.storage_path).resolve()
            if not path.is_relative_to(root) or not path.is_file() or path.stat().st_size != artifact.size_bytes:
                continue
        except (OSError, RuntimeError):
            continue
        name = safe_asset_name(artifact.original_name)
        code = ticket.ticket_code or ticket.ticket_id
        files.append(VkTeamsFile(path, name, asset_mime_type(name), f"Вложение к обращению {code}"))
    return tuple(files)
