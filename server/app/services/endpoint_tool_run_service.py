"""Ticket-facing tool orchestration; admission precedes durable intent creation."""
from uuid import uuid5, NAMESPACE_URL
from app.repos.endpoint_tool_runs_repo import (
    EndpointToolRunsRepo, TERMINAL, ToolRunConflict, canonical_json, tool_run_id, validate_tool_caller_key,
)
from auth.context import AuthType
from domain_ports.endpoint import EndpointDeviceRef, EndpointDevicePresenceProjection
from domain_ports.endpoint_context import SAFE_CONTEXT_PROFILES
from domain_ports.endpoint_modules import EndpointDeviceModulesPageV1, ModuleCapabilityCatalogV1, ModuleVersionViewV1
from domain_ports.endpoint_tools import ToolRunRequestV1
from diagnostics.endpoint_tool_parameters import derive_recipe_inputs, validate_tool_inputs


class ToolAdmissionError(ValueError):
    def __init__(self, code, status=409): self.code, self.status = code, status


def collection_requests():
    return tuple(ToolRunRequestV1(kind="context_collection", profile=p) for p in SAFE_CONTEXT_PROFILES) + (ToolRunRequestV1(kind="diagnostic"),)


def batch_status(statuses):
    if not statuses or any(s not in TERMINAL for s in statuses): return "running"
    if all(s == "succeeded" for s in statuses): return "succeeded"
    return "partial" if "succeeded" in statuses else "failed"


def require_projection(outcome, expected):
    if isinstance(outcome, expected): return outcome
    status = getattr(outcome, "status", "invalid_projection")
    # Provider authentication is distinct from the browser session.
    raise ToolAdmissionError(getattr(outcome, "code", "endpoint_invalid_projection"), 503 if status == "unavailable" else 502)


class EndpointToolRunService:
    def __init__(self, *, access_service, device_resolver, endpoint_port, modules_port, session_factory):
        self.access, self.resolver, self.endpoint, self.modules, self.sessions = access_service, device_resolver, endpoint_port, modules_port, session_factory

    async def _device(self, actor, ticket_id, expected_device_ref):
        await self.access.require_ticket_operation_access(actor=actor, ticket_id=ticket_id)
        result = await self.resolver.resolve_ticket(ticket_id)
        if result.status != "resolved" or not result.device_ref: raise ToolAdmissionError("endpoint_device_mapping_missing")
        # A freshness precondition, never an authority to choose a different target.
        if result.device_ref != str(expected_device_ref): raise ToolAdmissionError("endpoint_device_changed")
        return EndpointDeviceRef(external_id=result.device_ref)

    async def create_module(self, actor, ticket_id, request, caller_key):
        device = await self._device(actor, ticket_id, request.expected_device_ref)
        run, = await self._create_module_runs(actor, ticket_id, device, (request,), (caller_key,))
        return run

    async def create_module_batch(self, actor, ticket_id, request):
        device = await self._device(actor, ticket_id, request.expected_device_ref)
        batch_id = str(uuid5(NAMESPACE_URL, canonical_json(
            ["helpdesk-module-batch-v1", str(actor.actor_id), ticket_id, request.caller_key],
        )))
        child_keys = tuple(f"batch:{batch_id}:{index}" for index in range(len(request.recipes)))
        runs = await self._create_module_runs(actor, ticket_id, device, request.recipes, child_keys, batch_id=batch_id)
        return batch_id, runs

    async def _device_modules(self, device, wanted):
        found, cursor, seen = {}, None, set()
        for _ in range(20):
            page = require_projection(
                await self.modules.list_device_modules(device, limit=100, cursor=cursor), EndpointDeviceModulesPageV1,
            )
            if str(page.device_id) != device.external_id:
                raise ToolAdmissionError("endpoint_invalid_projection", 502)
            for item in page.items:
                key = (item.module_key, item.version)
                if key in wanted:
                    found.setdefault(key, item)
            if found.keys() == wanted or page.next_cursor is None:
                break
            if page.next_cursor in seen:
                raise ToolAdmissionError("endpoint_invalid_projection", 502)
            seen.add(page.next_cursor)
            cursor = page.next_cursor
        if found.keys() != wanted:
            raise ToolAdmissionError("endpoint_module_not_published")
        return found

    async def _module_intents(self, device, selections):
        found = await self._device_modules(device, {(selected.module_key, selected.version) for selected in selections})
        versions = {}
        for key, item in found.items():
            if item.availability != "available":
                raise ToolAdmissionError(item.reason_code or "endpoint_module_unavailable")
            version = require_projection(await self.modules.read_module_version(*key), ModuleVersionViewV1)
            if (version.module_key, version.version) != key or version.state != "published" or version.recipe != item.recipe:
                raise ToolAdmissionError("endpoint_module_changed")
            versions[key] = version

        primitives = require_projection(await self.modules.list_primitives(), ModuleCapabilityCatalogV1)
        schemas = {key: derive_recipe_inputs(version.recipe, primitives) for key, version in versions.items()}
        intents = []
        for selected in selections:
            key = (selected.module_key, selected.version)
            inputs = validate_tool_inputs(schemas[key], selected.inputs).inputs
            intents.append(ToolRunRequestV1(
                kind="module", module_key=selected.module_key, version=selected.version,
                inputs=inputs, recipe=versions[key].recipe,
            ))
        return intents

    async def _create_module_runs(self, actor, ticket_id, device, selections, caller_keys, *, batch_id=None):
        actor_id, device_ref = str(actor.actor_id), device.external_id
        via_operator_mcp = getattr(actor, "auth_type", None) == AuthType.OPERATOR_TOKEN
        for key in caller_keys:
            validate_tool_caller_key(key)
        run_ids = tuple(tool_run_id(actor_id, ticket_id, key) for key in caller_keys)

        async def replay_locked(repo):
            await repo.lock_ticket_for_create(ticket_id, device_ref, actor_id, actor.actor_role,
                                              via_operator_mcp=via_operator_mcp)
            if batch_id:
                runs = await repo.list_module_batch_runs(ticket_id, batch_id)
            else:
                run = await repo.get_authorized_run(run_ids[0], ticket_id)
                runs = [run] if run is not None else []
            if not runs:
                return None
            if tuple(run.run_id for run in runs) != run_ids or any(
                run.device_ref != device_ref or run.batch_id != batch_id or run.request.kind != "module"
                or (run.request.module_key, run.request.version, run.request.inputs)
                != (selected.module_key, selected.version, selected.inputs)
                for run, selected in zip(runs, selections, strict=True)
            ):
                raise ToolRunConflict("idempotency key belongs to another immutable request")
            return runs

        # A committed request is replayable even when Endpoint's catalog cannot be read.
        async with self.sessions() as session, session.begin():
            existing = await replay_locked(EndpointToolRunsRepo(session))
            if existing is not None:
                return existing

        intents = await self._module_intents(device, selections)
        if len({canonical_json(intent.model_dump(mode="json")) for intent in intents}) != len(intents):
            raise ValueError("duplicate module request")

        async with self.sessions() as session, session.begin():
            repo = EndpointToolRunsRepo(session)
            existing = await replay_locked(repo)
            if existing is not None:
                return existing
            return [
                await repo.create_pending(intent, actor_id=actor_id, actor_role=actor.actor_role,
                                          ticket_id=ticket_id, device_ref=device_ref, caller_key=key,
                                          batch_id=batch_id, via_operator_mcp=via_operator_mcp)
                for intent, key in zip(intents, caller_keys, strict=True)
            ]

    async def create_context_batch(self, actor, ticket_id, caller_key, *, expected_device_ref):
        device = await self._device(actor, ticket_id, expected_device_ref)
        validate_tool_caller_key(caller_key)
        presence = require_projection(await self.endpoint.read_device_presence(device), EndpointDevicePresenceProjection)
        if presence.retired or not presence.online: raise ToolAdmissionError("device_offline")
        batch_id = str(uuid5(NAMESPACE_URL, canonical_json(["helpdesk-context-batch-v1", actor.actor_id, ticket_id, caller_key])))
        async with self.sessions() as session:
            async with session.begin():
                repo = EndpointToolRunsRepo(session)
                runs = []
                for intent in collection_requests():
                    key = f"batch:{batch_id}:{intent.profile or 'diagnostic_v1'}"
                    runs.append(await repo.create_pending(intent, actor_id=str(actor.actor_id), actor_role=actor.actor_role,
                        ticket_id=ticket_id, device_ref=device.external_id, caller_key=key, batch_id=batch_id))
                return batch_id, runs
