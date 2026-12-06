# helpdesk-server-debug MCP Server

`helpdesk-server-debug` is a standalone stdio MCP server for Codex read-only diagnostics in `pc_client`.

It exposes Observer, the Tech locator, DB health and persisted runtime snapshots through project Python services and DB sessions. It reads device context from Endpoint Platform. It does not proxy the HTTP API or start the aiohttp server.

## Safety Model

- Mode: `debug_readonly`.
- No business mutation tools.
- No `run_tool`.
- No DeviceOutbox writes.
- No approvals or consent decisions.
- No WS RPC or live agent commands.
- No trace projection rebuild or refresh through MCP.
- No raw tokens, cookies, auth headers, consent tokens, API keys, private keys or raw connection strings in output.
- Every tool response is JSON text and passes recursive redaction.

## Tools

- `helpdesk_db_health`: checks PostgreSQL reachability through project DB bootstrap with redacted error output.
- `helpdesk_locate`: locates tickets, devices, operations and traces from DB evidence.
- `observer_debug_bundle`: returns a bounded observer diagnostics bundle for one locator input.
  With an exact `ticket_id` or `trace_id`, `endpoint_deliveries` lists up to 20
  owned Endpoint tool runs. It correlates the Helpdesk run and the Endpoint
  operation or collection with command IDs from validated delivery snapshots.
  It reports when a delivery snapshot was unavailable or invalid and excludes
  command inputs and raw results. Multiple exact filters must match the same run.
- `observer_trace_list`: lists projected traces using the journal's time, status, flow, correlation and event filters. A failed read returns `OBSERVER_TRACES_UNAVAILABLE`.
- `observer_trace_detail`: returns trace, spans, span links and error occurrences.
- `observer_ticket_summary`: returns compact ticket-scoped observer summary.
- `observer_runtime_status`: returns a fresh persisted `server_runtime_snapshots` row written by the live aiohttp server; if no fresh row exists it returns a controlled partial.
- `observer_presence_snapshot`: reads safe device context or fleet status through the Endpoint Platform port. For device context, it resolves the Helpdesk registry mapping first.
- `helpdesk_mcp_manifest`: returns the server manifest.

## Admin UI

The React admin route `/app/admin/settings/integrations/mcp` shows the MCP server status, DB health, latest persisted runtime snapshot and the reload-after-deploy instruction. The read-only backing endpoint is `GET /api/web/admin/ai-integration/mcp`.

When the admin status endpoint invokes MCP DB health inside the already running aiohttp process, the MCP bootstrap reuses the existing app DB engine. The standalone stdio MCP process starts and owns its DB engine, so shutdown only closes engines started by that bootstrap path.

After deploy, restart or reload the Codex MCP connection so the stdio process imports the new server code instead of keeping an old Python import graph.

The administrative journal at `/app/admin/settings/observer` queries the same
persisted Observer overlay through the admin HTTP API with `stored_only=1`.
The web service and the standalone
MCP process have independent connection configuration. On any SSH launcher,
verify both its host and working directory. Running the historical checkout
`/var/chat_bot/pc_client` on `192.168.100.17` does not inspect the current
production Helpdesk process at `/opt/helpdesk/current` on `192.168.100.19`.
Compare the database returned by `helpdesk_db_health` with the approved target
database, confirm the revision of the imported MCP code, and check
`observer_runtime_status` for fresh evidence. A reachable DB alone does not
identify the corresponding deployment. Keep credentials outside repository files.

## Codex Config Example

Run Codex from the repository root, or set the MCP server working directory to:

```text
C:\Users\admin-2\CodexProjects\pc_client
```

Example `C:\Users\admin-2\.codex\config.toml` entry:

```toml
[mcp_servers.helpdesk-server-debug]
command = "python"
args = ["-m", "mcp_helpdesk_server.server"]

[mcp_servers.helpdesk-server-debug.env]
MCP_HELPDESK_MODE = "debug_readonly"
```

If `DATABASE_URL` is needed, use a placeholder in docs and put the real value only in local environment/config:

```toml
DATABASE_URL = "postgresql+asyncpg://<user>:<password>@<host>:<port>/<db>"
```

## Manual Smoke

Install dependencies:

```powershell
pip install -r mcp_helpdesk_server/requirements.txt
```

Import/config smoke:

```powershell
python scripts/mcp_helpdesk_server_doctor.py
```

DB health smoke:

```powershell
python scripts/mcp_helpdesk_server_doctor.py --db-health
```

Stdio MCP smoke:

```powershell
python -m mcp_helpdesk_server.server
```

The stdio process should start and wait for MCP input without import errors.
