# Observer layer

Helpdesk Observer projects ticket workflow, process evidence and browser-facing
integrity signals. Endpoint Platform owns all live agent transport, enrollment,
command delivery, rollout and device telemetry.

`agent_runtime_audit` and related pre-cutover tables are retained solely as
read-only historical evidence. Helpdesk must not write them or infer live agent
availability from them. Current operation diagnostics are linked through the
Endpoint operation contract in [ENDPOINT_OPERATION_CONTRACT.md](ENDPOINT_OPERATION_CONTRACT.md).

The active integrity checks are ticket operation lifecycle, account boundary,
module/toolset governance and browser-cabinet checks. UI realtime is served only
through `/ws_ui`.

The admin journal is at `/app/admin/settings/observer`. The journal lists
traces through `GET /api/web/admin/observer/traces` and opens their spans,
links and error occurrences through `GET /api/web/admin/observer/traces/{trace_id}`.
The list accepts a bounded lookback and row limit, status, root kind, correlation
IDs, free-text search and structured filters such as `source`, `event_type`,
`error_code` and `route`. An unavailable list returns HTTP 503 with
`OBSERVER_TRACES_UNAVAILABLE`. A successful empty list has `visible_count: 0`.

The `helpdesk-server-debug` MCP exposes `observer_trace_list`,
`observer_trace_detail` and `observer_debug_bundle`. These tools read existing
projections without updating them. The Observer refresh runtime maintains
the projections. The journal passes `stored_only=1` for its list, details and
diagnostic bundle. In this mode, free-text search matches identifiers,
ticket numbers and structured trace fields. The route filter matches only
recorded route fields. Existing admin HTTP clients can still request the
original on-demand projection mode.
Web and MCP trace serialization redact sensitive fields and ticket access codes.
