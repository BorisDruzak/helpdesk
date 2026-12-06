"""Read-only correlation of Helpdesk runs with retained Endpoint delivery facts."""

import re
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import EndpointOperationLink, EndpointToolRun, ObserverTrace, Operation
from domain_ports.endpoint_module_contracts_generated import EndpointDiagnosticDeliveryV1, EndpointRecipeModuleSpecV1
from endpoint_adapter.modules_wire import validate_delivery_binding


_ERROR_CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")


def _uuid_ref(value: str | None) -> str | None:
    if value:
        try:
            if str(UUID(value)) == value:
                return value
        except ValueError:
            pass
    return None


def _delivery_item(row):
    delivery = None
    delivery_status = "not_observed"
    if row.delivery_snapshot_json is not None:
        try:
            candidate = EndpointDiagnosticDeliveryV1.model_validate(row.delivery_snapshot_json)
            recipe = EndpointRecipeModuleSpecV1.model_validate(row.safe_module_snapshot_json)
            validate_delivery_binding(candidate, row.endpoint_device_ref, row.endpoint_operation_ref, recipe)
        except ValueError:
            delivery_status = "invalid"
        else:
            delivery = candidate.model_dump(
                mode="json",
                include={
                    "state": True,
                    "observed_at": True,
                    "last_transition_at": True,
                    "reason": True,
                    "steps": {"__all__": {
                        "sequence", "step_id", "capability", "command_id", "state", "execution",
                        "last_transition_at", "reason", "evidence_state",
                    }},
                },
            )
            delivery_status = "available"
    expected_correlation = f"helpdesk-tool:{row.run_id}"
    return {
        "ticket_id": row.ticket_id,
        "run_id": row.run_id,
        "batch_id": row.batch_id,
        "trace_id": row.trace_id,
        "correlation_id": expected_correlation if row.correlation_ref == expected_correlation else None,
        "execution_kind": row.execution_kind,
        "endpoint_device_id": _uuid_ref(row.endpoint_device_ref),
        "endpoint_operation_id": _uuid_ref(row.endpoint_operation_ref),
        "endpoint_collection_id": _uuid_ref(row.endpoint_collection_ref),
        "link_state": row.remote_status,
        "helpdesk_error_code": row.last_error_code if _ERROR_CODE.fullmatch(row.last_error_code or "") else None,
        "created_at": row.created_at.isoformat(),
        "helpdesk_finished_at": row.finished_at.isoformat() if row.finished_at else None,
        "endpoint_last_synced_at": row.last_synced_at.isoformat() if row.last_synced_at else None,
        "delivery_status": delivery_status,
        "delivery": delivery,
    }


async def read_endpoint_deliveries(
    session: AsyncSession, *, ticket_id: str | None, trace_id: str | None,
    operation_id: str | None, device_id: str | None, limit: int,
):
    """Use only the requested ticket or trace, with all exact locators intersected."""
    if not (ticket_id or trace_id):
        return None
    query = select(
        EndpointToolRun.run_id, EndpointToolRun.ticket_id, EndpointToolRun.batch_id,
        EndpointToolRun.execution_kind, EndpointToolRun.created_at, EndpointToolRun.delivery_snapshot_json,
        Operation.trace_id, Operation.finished_at,
        EndpointOperationLink.endpoint_device_ref, EndpointOperationLink.endpoint_operation_ref,
        EndpointOperationLink.endpoint_collection_ref, EndpointOperationLink.correlation_ref,
        EndpointOperationLink.remote_status, EndpointOperationLink.last_error_code,
        EndpointOperationLink.last_synced_at, EndpointOperationLink.safe_module_snapshot_json,
    ).select_from(EndpointToolRun).join(
        Operation,
        (Operation.operation_id == EndpointToolRun.run_id) & (Operation.ticket_id == EndpointToolRun.ticket_id),
    ).join(EndpointOperationLink, EndpointOperationLink.operation_id == Operation.operation_id)
    if ticket_id:
        query = query.where(EndpointToolRun.ticket_id == ticket_id)
    if trace_id:
        projected_trace = select(ObserverTrace.trace_id).where(
            ObserverTrace.trace_id == trace_id, ObserverTrace.operation_id == Operation.operation_id,
            or_(ObserverTrace.ticket_id == Operation.ticket_id, ObserverTrace.ticket_id.is_(None)),
        ).exists()
        query = query.where(or_(Operation.trace_id == trace_id, projected_trace))
    if operation_id:
        query = query.where(Operation.operation_id == operation_id)
    if device_id:
        query = query.where(Operation.device_id == device_id)
    limit = min(limit, 20)
    rows = (await session.execute(
        query.order_by(EndpointToolRun.created_at.desc(), EndpointToolRun.run_id).limit(limit + 1),
    )).all()
    return {"items": [_delivery_item(row) for row in rows[:limit]], "truncated": len(rows) > limit}
