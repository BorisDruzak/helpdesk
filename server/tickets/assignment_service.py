"""
Сервис назначения исполнителей по лимиту активной нагрузки.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

from loguru import logger

from config import TICKET_MAX_ACTIVE_PER_OPERATOR
from tickets.statuses import is_active_operator_status
from tickets.queue_mode import unified_queue_enabled, unified_queue_code


MAX_ACTIVE_TICKETS_PER_OPERATOR = TICKET_MAX_ACTIVE_PER_OPERATOR or None


class TicketAssignmentError(ValueError):
    """Ошибка назначения тикета."""

    def __init__(self, message: str, *, code: str = "ASSIGNMENT_CONFLICT"):
        super().__init__(message)
        self.code = code


class TicketAssignmentService:
    def __init__(self, ticket_repo):
        self.ticket_repo = ticket_repo

    async def get_operator_loads(self, queue_id: Optional[int] = None) -> list[Dict[str, Any]]:
        return await self.ticket_repo.list_assignable_users_with_load(queue_id=queue_id)

    async def _get_queue_policy(self, queue_id: Optional[int]) -> Optional[Any]:
        if queue_id is None:
            return None
        return await self.ticket_repo.get_queue(queue_id)

    async def _ensure_actor_in_queue(self, queue_id: Optional[int], actor_id: Optional[str]) -> None:
        if (queue_id is None and not unified_queue_enabled()) or not actor_id:
            return
        is_member = await self.ticket_repo.is_actor_in_queue(queue_id, actor_id)
        if not is_member:
            raise TicketAssignmentError(
                f"Пользователь {actor_id} не состоит в очереди и не может работать с этим тикетом",
                code="ASSIGNEE_NOT_IN_QUEUE",
            )

    async def validate_manual_assignment(
        self, ticket: Any, assignee_id: Optional[str], *, activating: bool = False, lock_capacity: bool = True
    ) -> None:
        if not assignee_id:
            return
        await self._ensure_actor_in_queue(getattr(ticket, "queue_id", None), assignee_id)
        await self.validate_capacity(ticket, assignee_id, activating=activating, lock_capacity=lock_capacity)

    async def validate_capacity(
        self, ticket: Any, assignee_id: Optional[str], *, activating: bool = False, lock_capacity: bool = True
    ) -> None:
        if not assignee_id:
            return
        if not activating and not is_active_operator_status(getattr(ticket, "status", None)):
            return
        if getattr(ticket, "assignee_id", None) == assignee_id and is_active_operator_status(getattr(ticket, "status", None)):
            return
        # Command callers already hold the ticket lock; hold the target user's
        # row through commit as auto-assignment does, then count committed load.
        # The read-only UI projection explicitly opts out of transaction locks.
        if lock_capacity and not await self.ticket_repo.lock_assignee_for_update(assignee_id):
            raise TicketAssignmentError("Исполнитель недоступен для назначения")
        active_count = await self.ticket_repo.count_active_tickets_for_assignee(assignee_id)
        if MAX_ACTIVE_TICKETS_PER_OPERATOR is not None and active_count >= MAX_ACTIVE_TICKETS_PER_OPERATOR:
            raise TicketAssignmentError(
                f"Оператор {assignee_id} уже достиг лимита {MAX_ACTIVE_TICKETS_PER_OPERATOR} активных тикетов",
                code="ASSIGNEE_CAPACITY_REACHED",
            )

    async def resolve_assignee(
        self,
        ticket: Any,
        *,
        requested_assignee_id: Optional[str],
        auto_assign: bool,
    ) -> Dict[str, Any]:
        # Lock order is ticket, then target user, for manual and auto paths.
        # Refresh first: a concurrent status/assignment change affects capacity.
        ticket = await self.ticket_repo.get_ticket(ticket.ticket_id, for_update=True)
        if ticket is None:
            raise TicketAssignmentError("Обращение не найдено")
        queue_id = None if unified_queue_enabled() else getattr(ticket, "queue_id", None)
        if auto_assign:
            queue = await self.ticket_repo.get_queue_by_code(unified_queue_code()) if unified_queue_enabled() else await self._get_queue_policy(queue_id)
            if (queue_id is not None or unified_queue_enabled()) and queue is None:
                raise TicketAssignmentError("Очередь тикета не найдена")
            if queue is not None and not getattr(queue, "auto_assign_enabled", True):
                raise TicketAssignmentError("В этой очереди автоназначение отключено")
            user_login = await self.ticket_repo.select_assignee_for_update(
                MAX_ACTIVE_TICKETS_PER_OPERATOR,
                queue_id=queue_id,
            )
            if not user_login:
                raise TicketAssignmentError(
                    "Нет доступных операторов в составе очереди для автоназначения"
                    if queue_id is not None
                    else "Нет доступных операторов для назначения"
                )
            actual_count = await self.ticket_repo.count_active_tickets_for_assignee(user_login)
            return {
                "assignee_id": user_login,
                "active_count": actual_count,
                "auto_assigned": True,
            }
        await self.validate_manual_assignment(ticket, requested_assignee_id)
        return {
            "assignee_id": requested_assignee_id,
            "active_count": await self.ticket_repo.count_active_tickets_for_assignee(requested_assignee_id)
            if requested_assignee_id and is_active_operator_status(getattr(ticket, "status", None))
            else 0,
            "auto_assigned": False,
        }

    async def mark_assigned(self, assignee_id: Optional[str]) -> None:
        if not assignee_id:
            return
        await self.ticket_repo.touch_user_last_assignment(
            assignee_id,
            datetime.now(timezone.utc),
        )

    async def assign_ticket(
        self,
        ticket_id: str,
        ticket_device_id: str | None,
        assignee_id: Optional[str],
        *,
        actor_id: str,
        actor_role: str,
        reason: Optional[str],
        comment: Optional[str],
        old_assignee: Optional[str] = None,
        auto_assigned: bool = False,
        active_count: int = 0,
        limit: int | None = MAX_ACTIVE_TICKETS_PER_OPERATOR,
        db_session: Any,
        close_ola: bool = True,
    ) -> Tuple[Optional[Any], Optional[Any]]:
        """Единый поток назначения: update_ticket + событие + mark_assigned + OLA.

        Возвращает (ev_id, ev_created_at) для последующего push в WebSocket.
        """
        await self.ticket_repo.update_ticket(ticket_id, assignee_id=assignee_id)

        payload: Dict[str, Any] = {
            "field_name": "assignee_id",
            "old_value": old_assignee,
            "new_value": assignee_id,
            "actor_id": actor_id,
            "actor_role": actor_role,
            "reason": reason or "",
            "comment": comment or "",
            "assignee_id": assignee_id,
            "previous_assignee_id": old_assignee,
            "auto_assigned": auto_assigned,
            "target_active_count": active_count,
            "limit": limit,
        }

        ev_id, ev_created_at = await self.ticket_repo.add_event(
            ticket_id=ticket_id,
            device_id=ticket_device_id,
            agent_seq=None,
            event_type="assignee_changed",
            payload=payload,
            trace_id=str(uuid.uuid4()),
        )

        await self.mark_assigned(assignee_id)

        if close_ola and assignee_id:
            try:
                from tickets.ola_service import close_ola_ack
                await close_ola_ack(db_session, ticket_id)
            except Exception as ola_err:
                logger.warning(f"[assign_ticket] OLA close_ola_ack failed: {ola_err}")

        return ev_id, ev_created_at
