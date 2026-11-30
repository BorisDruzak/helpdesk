"""Submit one owner-scoped Studio session through the canonical requester gates."""

import json

from aiohttp import web

from requester.create_idempotency import CreateRequestKey
from tickets.request_scenario_runtime import ScenarioInputError


async def submit_scenario(request, repo, identifier, payload, *, preview=False) -> dict | web.Response:
    from web_api.requester_handlers import create_requester_ticket_in_session, preview_requester_ticket_in_session

    row, runtime, data, snapshot = await repo.prepare_submission(identifier, payload.revision)
    if data is None:
        return await repo._view(row, runtime)
    if data.get("device_id") and (payload.device_scope or payload.device_id and payload.device_id != data["device_id"]):
        raise ScenarioInputError({"device": "Device selection differs from the scenario answer"})
    data.update(payload.model_dump(mode="json", include={"device_id", "device_scope"}, exclude_none=True))
    checked = await preview_requester_ticket_in_session(request, data, repo.session, scenario_snapshot=snapshot)
    if preview or checked.status >= 400:
        return checked
    if not json.loads(checked.body)["data"]["ok"]:
        return web.json_response({"status": "error", "error_code": "PROCESSING_UNAVAILABLE"}, status=409)
    key = CreateRequestKey.parse(repo.owner, "scenario:" + identifier, data)
    response = await create_requester_ticket_in_session(
        request, data, repo.session, request_key=key, scenario_snapshot=snapshot,
    )
    if response.status >= 400:
        return response
    ticket_id = json.loads(response.body)["data"]["ticket_id"]
    await repo.complete_submission(row, ticket_id)
    return await repo._view(row, runtime)
