"""
Сервис проверки доступа к артефактам (скриншоты, запись экрана).

Проверка прав: агент — по device_id; UI — по привязке артефакта к тикету.
"""

from datetime import datetime, timezone
from typing import Optional, Tuple

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.context import AuthContext, AuthType
from app.db.models import Artifact, UiUser
from app.repos.artifacts_repo import ArtifactsRepo
from app.repos.ticket_events_repo import TicketEventsRepo
from mail_service.models import MailInboundTicket


# Коды причины недоступности артефакта (для выбора 404/410/403)
NOT_FOUND = "not_found"
EXPIRED = "expired"
FORBIDDEN = "forbidden"


async def active_requester_account_created_at(session: AsyncSession, login: str) -> datetime | None:
    return await session.scalar(select(UiUser.created_at).where(
        UiUser.user_login == login, UiUser.is_active.is_(True), UiUser.actor_role == "user",
    ))


class ArtifactService:
    """
    Проверка доступа к артефактам для скачивания.

    - Агент (AGENT_TOKEN): базово только свои артефакты (artifact.device_id == actor_id);
      ticket-bound downloads are additionally scoped by active device binding in uploads.handlers.
    - Staff UI: доступ к артефактам в пределах канонической видимости тикета.
    - User UI / public ticket token: только свой тикет.
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self._artifacts_repo = ArtifactsRepo(session)
        self._ticket_repo = TicketEventsRepo(session)

    async def requester_can_use_mail_attachment(self, ticket_id: str, artifact: Artifact, login: str) -> bool:
        """Check attachment provenance after the requester ticket access check."""
        if artifact.ticket_id not in (None, ticket_id):
            return False
        if (
            artifact.ticket_id == ticket_id
            and artifact.mail_requester_upload_login == login
            and artifact.mail_requester_upload_created_at is not None
            and artifact.mail_requester_upload_created_at == await active_requester_account_created_at(self.session, login)
        ):
            return True
        return await self._ticket_repo.has_requester_chat_artifact(ticket_id, artifact.artifact_id)

    async def get_artifact_for_download(
        self,
        artifact_id: str,
        auth_context: AuthContext,
        ticket_id_from_request: Optional[str] = None,
        *,
        require_exact_ticket: bool = False,
    ) -> Tuple[Optional[Artifact], Optional[str]]:
        """
        Возвращает артефакт и причину отказа (если доступ запрещён).

        ticket_id_from_request: опционально переданный из запроса ticket_id (для артефактов без ticket_id в БД — проверка по событиям тикета).

        Returns:
            (artifact, None) — доступ разрешён.
            (None, NOT_FOUND) — артефакт не найден (404).
            (None, EXPIRED) — TTL истёк (410).
            (None, FORBIDDEN) — нет прав (403).
        """
        artifact = await self._artifacts_repo.get_by_id(artifact_id)
        if not artifact:
            return None, NOT_FOUND

        now = datetime.now(timezone.utc)
        expired = artifact.expires_at is not None and artifact.expires_at < now
        if expired and not require_exact_ticket:
            return None, EXPIRED

        if auth_context.auth_type == AuthType.AGENT_TOKEN:
            if artifact.device_id != auth_context.actor_id:
                return None, FORBIDDEN
            return artifact, None

        if auth_context.auth_type in {AuthType.UI_TOKEN, AuthType.PUBLIC_TICKET_TOKEN, AuthType.OPERATOR_TOKEN}:
            if require_exact_ticket and (
                not ticket_id_from_request or (artifact.ticket_id and artifact.ticket_id != ticket_id_from_request)
            ):
                return None, FORBIDDEN
            target_ticket_id = artifact.ticket_id or ticket_id_from_request
            if not target_ticket_id:
                logger.warning(
                    f"[ArtifactService] FORBIDDEN: UI/public access to artifact {artifact_id} without ticket binding"
                )
                return None, FORBIDDEN
            ticket = await self._ticket_repo.get_ticket(target_ticket_id)
            if not ticket:
                logger.warning(
                    f"[ArtifactService] FORBIDDEN: artifact {artifact_id} ticket_id={target_ticket_id} not found"
                )
                return None, FORBIDDEN
            if artifact.ticket_id != target_ticket_id:
                contains = await self._ticket_repo.ticket_contains_artifact(target_ticket_id, artifact_id)
                if not contains:
                    logger.warning(
                        f"[ArtifactService] FORBIDDEN: artifact {artifact_id} not found in ticket_events for ticket_id={target_ticket_id!r}"
                    )
                    return None, FORBIDDEN
            if auth_context.auth_type == AuthType.PUBLIC_TICKET_TOKEN:
                if auth_context.ticket_scope != target_ticket_id:
                    return None, FORBIDDEN
                return (None, EXPIRED) if expired else (artifact, None)
            if auth_context.auth_type == AuthType.OPERATOR_TOKEN:
                from access_control.service import can

                if not require_exact_ticket or not await can(self.session, auth_context, "ticket.detail.view"):
                    return None, FORBIDDEN
                if auth_context.actor_role != "admin" and not await self._ticket_repo.is_actor_in_queue(
                    ticket.queue_id, auth_context.actor_id,
                ):
                    return None, FORBIDDEN
            if auth_context.actor_role == "manager":
                from tickets.management_visibility import is_management_ticket_visible

                if (
                    not is_management_ticket_visible(ticket)
                    or artifact.operation_id is not None
                    or not await self._ticket_repo.ticket_contains_artifact(target_ticket_id, artifact_id, chat_only=True)
                ):
                    return None, FORBIDDEN
                return (None, EXPIRED) if expired else (artifact, None)
            if auth_context.actor_role in {"admin", "support", "auditor"}:
                from tickets.handlers import can_read_ui_ticket

                if await can_read_ui_ticket(self._ticket_repo, ticket, auth_context):
                    return (None, EXPIRED) if expired else (artifact, None)
            if auth_context.actor_role == "user":
                from requester.identity_service import RequesterIdentityResolver

                owned_ticket = await RequesterIdentityResolver(self.session).get_ticket(
                    actor_id=auth_context.actor_id, ticket_id=target_ticket_id,
                )
                if owned_ticket is not None:
                    if (
                        await self.session.get(MailInboundTicket, target_ticket_id) is not None
                        and not await self.requester_can_use_mail_attachment(target_ticket_id, artifact, auth_context.actor_id)
                    ):
                        return None, FORBIDDEN
                    return (None, EXPIRED) if expired else (artifact, None)
            logger.warning(
                f"[ArtifactService] FORBIDDEN: actor_role={auth_context.actor_role} cannot download artifact {artifact_id}"
            )
            return None, FORBIDDEN

        return None, FORBIDDEN
