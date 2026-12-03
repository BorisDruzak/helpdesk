# helpdesk-server-debug MCP

Read-only stdio MCP server for `pc_client` diagnostics. It exposes Observer, Tech locator, DB health and runtime/presence snapshot tools without HTTP API proxying, `run_tool`, DeviceOutbox writes, approvals or observer rebuild.

Run from the repository root:

```powershell
pip install -r mcp_helpdesk_server/requirements.txt
python -m mcp_helpdesk_server.server
```

The process waits for MCP JSON-RPC on stdio. It should not print raw `DATABASE_URL`, tokens, cookies or credentials.

`observer_trace_list` reads persisted traces and accepts the same correlation
and event filters as the administrative journal. For example, use
`{"status":"failed","lookback_hours":24,"limit":25}` to list recent failures and
pass one result's `trace_id` to `observer_trace_detail`. An empty result has
`status: "ok"` and `visible_count: 0`. A failed read returns
`OBSERVER_TRACES_UNAVAILABLE`. MCP calls never refresh a trace projection.
