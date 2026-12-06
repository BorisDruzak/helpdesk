# Endpoint tools workspace

The device-scoped published Endpoint catalog is consumed through the frozen
module DTOs and the read/execute-only `EndpointModulesPort`. No authoring scopes
or provider runtime imports belong to Helpdesk.

`app/repos/endpoint_tool_runs_repo.py` persists immutable module, safe context
collection and diagnostic intents. `endpoint_tool_runs` marks ownership of the
existing Operation / EndpointOperationLink lifecycle. Marker-less historical
module links are never eligible for the new worker. Browser replay keys are
scoped by actor and ticket; changed inputs or device identity produce a conflict.
Remote keys separate modules and context collections while preserving the
diagnostic prefix. Leases use unique claim tokens and short transactions; HTTP
calls occur outside them. Accepted snapshots remain local after remote expiry.

Migration 148 reuses the module columns already introduced by 142 and only adds
context linkage and the ownership table. The combined staging preview follows Guided Request Studio147 in a single
146→147→148 chain. The standalone implementation remains isolated from main;
production integration still requires the accepted upstream migration chain.
The marker table is classified with operation runtime rows in the cleanup catalog;
static test profiles reset it alongside operation links. The physical migrated
schema audit must pass before a release can proceed.

The `web_api/endpoint_tool_handlers.py` BFF provides ticket-scoped catalog, run
history/detail, module batch and six-profile collection routes under
`/api/web/support/tickets/{ticket_id}/endpoint-tools`. Existing authenticated
ticket/queue access and permissions apply, with read access for auditors and
execution for support/admin. Cookie mutations retain the shared same-origin CSRF
middleware. Responses are no-store and bounded to 1 MiB. Provider auth failures
are 502 errors, preserving the human session. Endpoint and upstream proxy 5xx
responses produce Endpoint unavailability. Helpdesk can still read results and
delivery snapshots already stored with the ticket. The default-off
`ENDPOINT_TOOLS_WORKSPACE_ENABLED` controls admission, never worker resumption.
Catalog primitives cache for 60 seconds and exact-device pages for 5 seconds;
mutations bypass both caches and validate the exact published version afresh.
Create requests require `expected_device_ref` from the displayed catalog as a
freshness precondition. It is compared with the verified mapping before provider
admission, and the authoritative device is checked again under the ticket lock.
The worker checks the confirmed binding again before creating a remote operation.
Run detail, history and group status can be read using the ticket when the
Endpoint catalog is unavailable. A retry of an already stored browser intent
uses the original key, device, recipe versions and inputs.
Forms carry intersected numeric/enum and
semantic restrictions for every bound step, including plain-text software names.
Batch session finalization locks the shared parent before aggregating child states,
so concurrent final children cannot leave the persisted session unfinished.

POST `.../runs/{run_id}/passport-evidence` accepts only a selected step sequence.
The server validates the closed result and immutable provenance, creates one
deterministic DiagnosticEvidence and copies the safe payload into the passport's
own metadata snapshot. Ticket locks serialize repeated attachments. Queued or
missing results cannot be attached; a negative safe result keeps its failure
status. Neither evidence nor passports depend on Endpoint's result retention.

The support bootstrap advertises `endpoint_tools_workspace` only when enabled.
`webapp/src/features/endpoint-tools` replaces the diagnostic panel composition
for that feature. Its forms consume server-derived input controls; readonly
result types are generated from the accepted public operation schema. The catalog
includes `https.head` and `peripheral.summary` when the provider offers them.
The HTTPS and display checks use fixed recipe values. The HTTPS target is an
absolute DNS hostname and the timeout is 100–5000 ms. Helpdesk accepts fixed
`audio`, `camera`, `display`, `imaging`, and `usb` kinds for `peripheral.summary`.
The service-path recipe uses a fixed destination key from the published recipe.
Its result shows DNS, route, TCP, TLS and HTTP observations in order. Other
published workstation checks show resource samples, printer queue counts and
structured event metadata when the selected PC supports them.
HTTPS results show certificate verification and the HTTP status. Display results
show detected devices and reported Windows device problems. Unsupported controls
are disabled. A named
container switches parameters/result to two columns at640px. Query identity
includes account, ticket, device, exact module/version and selected run; older
responses cannot replace a newer selection. Results display their own collection
time and request parameters. A retained delivery snapshot shows the run and
command identifiers, timestamps and stage outcomes even after the result expires.
Browser intent keys survive an uncertain response
and must be saved before dispatch; storage failure prevents the launch.

An incomplete process-name scan displays an unknown outcome and a lower bound
when matches were observed. A complete scan can confirm absence even when the
result list has no entries. Collection time and a stable reason accompany the
persisted observation. Unavailable process metrics leave the name scan intact.

The general collection shows six independent child statuses and a partial outcome
when only some succeed. It polls active runs every two seconds and stops on
terminal state, logout, hidden page or unmount. Passport mutations capture the
selected run/step identity; response identity is checked before updating its UI.
Persisted `attached_steps` restores “В паспорте” after reload. Capturing completed
evidence requires `ticket.passport.manage` and remains possible when new-run
admission is disabled; that action issues no Endpoint command.

`POST .../module-batches` persists two to six individually admitted published
recipes with exact inputs and a shared batch ID. `GET .../module-batches/{batch_id}`
reads their stored statuses. The operator can reopen the batch from a child
in run history and select a child to view its collection and passport evidence.
A terminal failure in one child leaves successful sibling results available.

Ticket context composition orders the requester/account projection, canonical
Endpoint computer context, agent connection facts and collapsed Observer details.
For a confirmed device, Helpdesk reads the closed diagnostic-session projection
separately from inventory. Gateway presence includes last contact, observed time,
agent version and current-session capabilities. User-session and per-browser facts
show their own sources, observation times and stale or unavailable states.
The provider credential requires `devices.read` and `context.read` for this read.
During a diagnostic-session outage, dated facts from the device context and
a matching ticket snapshot stay visible with their source labels.
The Observer error summary remains visible. Registry asset identity stays a business fact and
is not used to infer Endpoint technical facts. Navigation and ticket-list collapse
are independent account/workspace preferences; hidden list controls unmount and
selection/search remain intact. The list remains visible without a selected
ticket. Storage errors preserve navigation usability. At mobile width the selected
ticket uses the full column and the existing queue action opens the list.
