# Helpdesk server code map

## Helpdesk operator MCP

- `auth/operator_tokens.py` checks the revocable grant file, live staff identity
  and exact HTTP route scope. `tickets/handlers.py` checks queue membership
  for operator credentials in the shared ticket authorization path.
- `web_api/operator_handlers.py` projects ticket actions and confirmed requester
  devices, reads ordered event pages, and persists verified diagnostic targets.
  `uploads/handlers.py` delegates ticket-scoped attachments to the shared artifact
  authorization service.
- `web_api/support_handlers.py` handles exact ticket lookup, replies and status
  commands. `tickets/transition_idempotency.py` persists replay receipts in the
  same transaction and reads archived receipts. `tickets/operator_feed.py` defines
  the events serialized per ticket before ID allocation.
- `mcp_helpdesk_operator/server.py` is the stdio HTTP client. See the
  [operator MCP setup and HTTP contract](../../mcp_helpdesk_operator/README.md).

## Credential-safe HTTP diagnostics

- `observability/access_log.py` provides the path-only JSON logger wired by
  `server.py`. Its exact OIDC callback error boundary sits inside request-ID
  middleware and retains status/type without query/header/exception values.
- `deploy/helpdesk/helpdesk.nginx.conf` assigns a service-specific safe format
  on HTTP and HTTPS and suppresses raw nginx errors only for the OIDC callback.
  Authentication and observer audit semantics are unchanged. See `SSO_IDENTITY.md`.

## UI_VPN playbook checks

- `playbooks/catalog_diagnostics.py` selects fixed plans by the confirmed Studio
  offering and entry, while `playbooks/form_triggers.py` queues the reserved
  deferred run. Designated site answers can select an existing probe by an
  exact hostname match. Unknown targets use the control profiles and WAN status.
  An answer naming the canonical Helpdesk host selects the Helpdesk service
  health observation and its own recipe for that target.
  Direct website entries schedule a separate Helpdesk control probe alongside
  the site probe.
  The ViPNet resource entry accepts one IPv4 from the confirmed problem answer.
  The provider checks it against the configured protected route prefixes and
  dispatches an exact pinned `route.get` recipe with one declared input.
  `diagnostics/providers/catalog_diagnostics.py` verifies the
  Registry binding and creates Endpoint tool intents independently of UI_VPN
  monitor reads. The optional `HELPDESK_CATALOG_DIAGNOSTIC_AGENT_PLATFORM`
  setting accepts a comma-separated list of platforms and checks the device's
  stored Endpoint platform before enqueue and dispatch.
  `diagnostics/catalog_endpoint_evidence.py` projects terminal
  automatic Endpoint results onto the operating ticket. The webapp diagnostics
  panel renders scenario summaries and terminal results from the ticket overview.
  Printing evidence reports a missing service separately from a stopped one and
  retains any printer and queue counts returned by the agent.
  The tool reconciler can use an unchanged provider snapshot only when its
  device and profile match and the observation time equals collection completion.
  `scripts/plan_catalog_agent_network_recipes.py` prepares bounded network,
  print, peripheral inventory and known software recipes for Endpoint release and pinned
  Helpdesk profile bindings.
  The ACTI and Registry Engine production profiles pin a literal TCP/443 target and
  retain an independent Helpdesk control probe. The Endpoint Platform profile pins its
  DNS, TCP/443 and HTTPS origin and retains the same independent control probe. The staging
  plan keeps its own target. UI_VPN warnings retain warning severity in ticket evidence.
  `deploy/helpdesk_ui_vpn_observations/` packages the separate UI_VPN-side
  snapshot exporter and scoped HTTPS listener. The Helpdesk monitor connector
  reads the fixed service and website views and the scoped ViPNet route lookup.
  A separate exporter reads the central MikroTik snapshot through netctl and
  the HTTPS listener can return the longest matching route for one IPv4.
  Directum combines a fixed DNS and TCP/80
  probe with its UI_VPN observation, and network printing reaches the registered CUPS
  server on TCP/631. Scan-to-folder uses a separate, optional share profile. Budget
  login and incident entries use a registered host from the initial address in the
  description. The fixed DNS/TCP recipe and UI_VPN website observation share that target.
  EIS, MAX and VK Teams pin their public origins and read the central WAN observation
  separately. Exact public portal addresses can also select those recipes in generic
  website intake. ESED74 runs independent Helpdesk and public network controls,
  reads WAN observations, and keeps available local checks while its service-specific
  target is pending confirmation. OnlyOffice and Nextcloud use fixed DNS/TCP and
  optional HTTPS probes with separate UI_VPN service observations. OnlyOffice applies to explicit editor entries. General office
  file and data problems retain control connectivity until a resource profile is known.
  Telephony entries combine a fixed TCP/5060 probe of the PBX and local audio inventory
  with the independent UI_VPN SIP status.
  ViPNet uses a fixed `route.get` source-address inference, independent Helpdesk
  connectivity and the UI_VPN routing observation. Protected resource availability
  remains a separate check that requires a confirmed service target.
  Published scan, office and share fields may select an allowlisted SMB server by
  UNC path or SMB URL. Only the server profile reaches the fixed TCP/445 recipe
  and corresponding UI_VPN observation. Share names and paths remain in the ticket.

- `diagnostics/providers/ui_vpn.py` registers a playbook-only connector for a
  fixed IPv4 destination over HTTPS. It projects the route status and timestamp
  as internal ticket evidence. See [UI_VPN playbook actions](../../docs/UI_VPN_PLAYBOOK_ACTIONS.md).
- `playbooks/vpn_diagnostics.py` and `playbooks/form_triggers.py` restrict the
  route-only playbook to tickets from the published `vpn` entrance.
  `scripts/provision_vpn_diagnostics.py` publishes the playbook and its catalog
  policy. The scheduler executes the route check after ticket commit.
- `diagnostics/service.py` projects the VPN workflow into the ticket overview.
  `latest_evidence` holds the eight most recent facts. `automatic_evidence`
  includes every scenario summary and automatic Endpoint result for the ticket,
  ordered from newest to oldest, for the operator's automatic checks panel.
  `diagnostics/handlers.py` checks ticket access, operator permission, and
  Endpoint presence before submitting a separate operator-initiated operation
  for the verified device. The reconciler persists the Endpoint result.

## Review hardening (2026-10-26)

- `auth/service.py` resolves token privileges from the current active UI user.
  Database cooldown and memory-token paths require the explicit development
  fallback policy. Token fragments are excluded from authentication logs.
- `websocket/ui_handler.py` guards internal room subscriptions/delivery with
  current session and canonical ticket visibility checks; user/auditor roles
  cannot consume raw internal room payloads. Idle heartbeat does not query DB.
- `tickets/assignment_service.py` and `workflow_service.py` check increasing
  active load under the operator row lock. `ticket_events_repo.py` shares that
  lock with auto-assignment; existing-ticket commands lock ticket before operator.
  Bulk assignment prelocks all requested tickets in sorted order. Availability
  projection explicitly uses a nonlocking read and commands revalidate it.
- `app/services/artifact_service.py` and `uploads/handlers.py` reuse canonical
  ticket read/write authorization. Precommit rejections/cancellation remove
  temporary blobs. Files survive an uncertain commit result for reconciliation;
  successful commit is recorded before session-close cleanup can fail.
  Requester downloads resolve the same identity as uploads. Browser tickets
  without a device retain `ticket_id` with nullable `artifacts.device_id`
  (migration `154` and `ck_artifacts_device_or_ticket`); upload failures return
  safe `UPLOAD_FAILED` errors, and operation duplicates retain ticket/device scope.
- Retired module-administration helpers/handlers were removed from
  `web_api/admin_handlers.py`; their routes were already absent. Endpoint
  module ownership and external HTTP contracts are unchanged.

See [review evidence](../../docs/PROJECT_REVIEW_2026_10_26.md).

## Reversible unified support queue

- `tickets/queue_mode.py` reads `config.TICKET_QUEUE_MODE` (`partitioned|unified`).
  `app/repos/ticket_events_repo.py` applies staff scope to queue access, assignment
  candidates and notifications; role/active checks remain server-side.
- `tickets/routing_service.py` routes new unified work to the configured common
  queue and preserves existing routing history/OLA. `assignment_service.py`
  retains its auto-assign policy and global load limit.
  Non-queue routing actions remain authoritative; policy-only updates are
  persisted even when the historical queue stays unchanged. Covered by
  `test_unified_queue_routing.py` and the no-DB policy regression.
- `web_api/support_handlers.py` projects `queue_mode`, suppresses partitions and
  rejects partition commands; legacy handlers use the same guard. Settings
  report the mode; no migration or Endpoint contract change is required.
- Simple ticket layout reuses the retained inspector and existing persisted
  column sizes; compact queue adds explicit full-list navigation. Regression
  coverage: `test_unified_queue.py`, `test_unified_queue_no_db.py`, and
  `webapp/tests/support-simple.spec.ts`.

## Everyday support workspace (UI-SUPPORT-001)

- `webapp/src/pages/tickets/list-page.tsx` keeps the existing support queries,
  realtime and mutations; `components/simple-support-*` compose the default
  queue, compact ticket and three conversation tabs. `/app/support` redirects to
  this queue, with one canonical navigation item; the command center remains at
  `/app/support/advanced`. Ordinary facts/SLA stay plain; the full inspector is
  available through explicit advanced functions. Terminal public conversations
  omit the unusable editor while authorized internal notes retain drafts.
- `tickets/smart_views.py` adds server-side operational views before queue limits.
- Support queue rows expose `sla_timer` for the outstanding first response or
  resolution. The queue and ticket detail use `tickets/timer_projection.py`
  so the remaining time includes earlier pauses and stays frozen while paused.
  An independent next-action deadline retains precedence in the workspace.
- The SLA watchdog rechecks an eligible ticket under its row lock and evaluates
  unfinished timers at the pause timestamp while SLA is frozen.
- `web_api/support_handlers.py` locks status/ownership before take-in-work and
  public reply. Rejected replies write no event and do not finish first-response
  SLA. `web_api/dto/support.py` projects `actions.can_send_public_message`.
  A waiting-on-user status change with an explicit `public_comment` saves a
  public chat message in the status transaction and broadcasts it after commit.
  `tickets/visibility_policy.py` keeps its internal status reason out of the
  requester/public ticket projection.
  Support resolution requires the current assignee even for administrators.
  Legacy active/waiting work exposes status-preserving self-claim through the
  existing assign route with `claim`/`expected_assignee_id`, rechecked under lock.
  Explicit admin start assigns to the caller. Queue membership/capacity remain
  canonical; a waiting claim checks assignment separately from later activation.
- `app/repos/ticket_events_repo.py:get_recent_timeline_events` selects a newest
  bounded chronological UI window. Public/private chat filters precede LIMIT;
  compact Dialog/notes use separate reads and History retains diagnostics.
  The older `get_events` replay order is unchanged. Regression coverage includes
  `test_support_live_regressions.py` for noisy history and concurrent self-claim.
- Queue rows and ticket actions also project `take_in_work` through a
  request-local read cache of canonical assignment/workflow checks. The command
  revalidates membership and destination load and returns specific safe denial
  codes. The Messenger conversation anchors its composer, preserves scroll and
  separate audience drafts. Description/answers/public result occupy the right
  inspector's Context block. Shared `webapp/src/components/chat-attachment.tsx` shows lazy raster
  thumbnails and a native in-page image dialog with explicit download, using
  the existing authenticated artifact route, including the historical `ticket_id`
  ownership fallback; external URLs and unknown query parameters are not embedded.
  Requester `pages/requester/ticket-conversation.tsx` reuses this viewer for both
  message senders; its standalone CSS works on direct requester navigation, with
  existing cookie authentication and canonical requester ownership unchanged.
  Shared `components/chat-file-draft.tsx` adds file-drop/draft grouping, handles
  Ctrl+V images from the paste event while retaining native text insertion, and
  `components/use-chat-uploads.ts` scopes serial uploads to ticket/audience and
  capabilities, preserving partial success and discarding stale callbacks.
  Requester `use-ticket-chat.ts` and support `list-page.tsx` send the existing
  single message with text + attachment refs. No upload/message contract change.
- `test_support_work.py` covers PostgreSQL competing operators, persisted
  ownership, SLA and administrator access; the no-DB companion covers error
  ordering. Existing FSM, assignment, closure, audit and internal visibility stay
  authoritative. See [support workflow](../../docs/SUPPORT_WORKSPACE.md).
- `actions.can_resolve_and_close` projects the atomic status command
  `close_after_resolve`: both canonical transitions share one transaction and
  events are emitted after commit. Explicit confirmation, approval, evidence and
  other workflow guards remain enforced. Missing resolution-code prerequisites
  are retired, including historical snapshots and effective transition gates;
  optional stored classification metadata is preserved.
- Required requester acceptance filters staff `closed` status actions and is
  checked again by `TicketWorkflowService` under the ticket lock. Direct staff
  closure returns HTTP 409 with `REQUESTER_CONFIRMATION_REQUIRED`. The owner may confirm
  immediately and `app/services/ticket_auto_close_watchdog.py` closes pending
  confirmations once their configured deadline passes (24 hours by default).
  It locks expired rows, uses the ordinary workflow transition, and clears
  pending state with an audited system decision. `requester_confirmation_required`
  explains the waiting step in the support UI; resolved requester handling points
  the next action to the requester while confirmation is pending. The support
  observer records the presence of the hour-based timeout as a boolean.
  The reviewed `scripts/helpdesk_requester_confirmation.py` publishes ordinary 1.0.3 with a
  content-bound plan, audited policy version, and reconciliation
  of newly affected resolved tickets to pending confirmation. Existing decisions
  and special policies are preserved. Support queue and detail suppress the
  active SLA deadline while waiting for confirmation. Rejection and rating are
  separate actions. See the support workspace procedure.
- Requester message/confirm/feedback/reopen reuse requester identity scope for
  users and administrators, rereading ownership under the ticket lock. Public
  result views use `requester_resolution_summary`; internal results stay private.
- `requester/ticket_handling.py` projects the owner-only authenticated detail
  `handling` sibling: public status/next step, verified specialist, SLA and device.
  `tickets/timer_projection.py` shares the existing support timer rules without
  changing its DTO. Device presence requires current requester ownership and exact
  Registry/Endpoint references; failure is unavailable, never inferred offline.
  The detail response is no-store and template-hidden fields remain excluded.
- `app/services/user_display_names.py` batches verified `ui_login` Registry names
  for requester specialists and admin `access/summary`'s optional
  `users[].display_name`, with login fallback. This is display-only. Access user
  search includes the name; its initial status filter/tab count shows active
  accounts and retains disabled accounts through an explicit filter. The guarded
  maintenance script `scripts/helpdesk_staging_user_cleanup.py` disables only
  recognized staging fixtures with a frozen plan, fresh backup, token revocation
  and audit, preserving identities/history. See
  [display and cleanup procedure](../../docs/ACCESS_USER_DISPLAY_AND_STAGING_CLEANUP.md).
- Requester detail unions separate newest200 public-message and200 raw-progress
  windows through `get_recent_timeline_events`, deduplicates chronologically and
  applies canonical requester visibility. Internal noise cannot evict replies;
  older progress can fall outside the bounded history. `ticket-conversation.tsx`
  renders safe progress and role-correct messages; `ticket-context-panel.tsx`
  keeps SLA/device visible on desktop and in an expandable mobile summary.
  Existing10s polling preserves drafts and cached chat on transient failures;
  authorization failures hide cached ticket content. See
  [requester chat contract](CHAT_MESSAGE_CONTRACT.md#authenticated-requester-detail).
- `requester/scenario-session.tsx` automatically obtains the processing preview
  on the submission step and opens the created ticket directly. Terminal preview
  responses use the session generation/abort guard. Acknowledged successful
  terminal sessions retire only their matching resume handle; uncertain commands
  keep recovery. Step actions flow below fields/saved answers. Conditional projections
  follow the latest control values, cancel superseded timers/requests and reject
  stale sequence/lifecycle responses before updating visible fields.
- `scripts/helpdesk_phase1_catalog.py` adds four versioned Studio maps through
  canonical publication, retaining Other's question/SLA branches. Its reviewed
  staging wrapper owns host/release verification, backup and readback; see
  [catalog procedure](../../docs/HELPDESK_PHASE1_CATALOG.md).

## Endpoint module discovery and inputs

- `domain_ports/endpoint_modules.py` declares read-only primitive/published-module
  discovery and caller-owned module execution. There are no authoring methods.
  `endpoint_module_contracts_generated.py` contains frozen, extra-forbid DTOs and
  the closed 21-result union generated from published provider JSON Schemas.
- `scripts/generate_endpoint_tool_contracts.py --provider-root <clean-checkout>`
  regenerates these DTOs and `integration/endpoint_tool_schema_digests.json`;
  `--check` detects schema drift. Provider runtime imports are test-only.
- `endpoint_adapter/modules_http.py` reuses the existing TLS/correlation transport
  with redirects disabled and a 1 MiB response limit. Exact device/module/version/
  operation identity checks and typed failures prevent empty-success fallback.
  `modules_wire.py` adds recipe/metadata/lifecycle and safe-result semantic checks.
- `diagnostics/endpoint_tool_parameters.py` derives recipe-only controls by
  intersecting metadata and independently accepted bounds across every binding.
  Literal-only fields remain fixed; unsupported schemas, conflicting bounds,
  undeclared/extra inputs, URLs and out-of-bound values fail closed.
  This foundation does not yet expose ticket BFF routes or enable the workspace.

## Entry points

- `auth/identity.py` owns explicit confirmed RegistryPerson / existing UiUser /
  AD GUID / exact OIDC issuer-sub binding, operator migration and revocation.
  `auth/identity_handlers.py` exposes the narrow service-only v1 resolve contract
  and administrator confirmation operations. `auth/oidc.py` uses Authlib PKCE
  with one-use PostgreSQL flow state and encrypted upstream tokens, issuing the
  existing opaque cookie authority. Migration 151 preserves legacy ownership;
  auth verifies current account, identity and upstream session on every SSO
  operation. All Helpdesk roles use password-level AD SSO without requesting or
  enforcing MFA ACR; provider client policy is configured separately.
  Browser login/callback failures return to the fixed login page with a whitelisted
  local category and Russian recovery guidance; JSON API errors keep their status.
  Recovery never binds identities or grants roles.
  Refresh ID tokens may omit nonce; initial login requires it and a nonce present
  during refresh must match. See `docs/OIDC_REFRESH_NONCE.md`.
  Configuration/contracts/pilot limits: `docs/SSO_IDENTITY.md`.
  `scripts/configure_helpdesk_sso_password.py` plans/applies the fixed staging
  provider client's password assurance with private backup and exact readback.
  `web_api/session_handlers.py` projects safe SSO capabilities and verified
  login-method metadata; `WORKTIME_PORTAL_URL` must match the fixed production
  or staging pair for configured `SERVER_PUBLIC_BASE_URL`. This is employee
  navigation, never identity authority. `webapp/src/features/auth/`
  owns the conditional SSO entry, actor-cache logout boundary and shared
  WorkTime link used by requester desktop/mobile navigation.

- `vk_teams/` owns the opt-in cloud bot. `web_api/vk_teams_handlers.py` exposes
  the browser handoff at `/api/web/session/vk-teams` and the administrator
  snapshot at `/api/web/admin/vk-teams`. One-use proofs expire after five
  minutes. The opt-in `/api/web/session/vk-teams/open` redirects to
  `/app/login?vk_teams=1` without claiming the proof. A short-lived HttpOnly
  cookie carries the proof through requester registration, password sign-in,
  or a successful domain sign-in. Registration and OIDC accept this fixed
  return path so the employee can confirm the link on the login page. An
  already signed-in employee sees confirmation before opening the cabinet. The proxy
  and HTTP error boundary omit credential-bearing request parameters. A
  private-chat code remains available in the legacy fragment flow.
  With the browser handoff enabled, the unlinked menu's «Войти в Helpdesk»
  button opens the fresh private link directly. Old callback buttons and
  `/login` replace the tracked prompt at the bottom of the chat.
  `auth/service.py`
  revalidates the linked requester on VK-issued
  browser sessions. The requester home shows the connected or disconnected
  VK Teams status alongside computer status and links to the profile settings.
  `login_chat.py` tracks one confirmation message per private
  chat and schedules the main menu when the browser confirms a link or login.
  The web login screen reads VK Teams availability from the session capabilities
  response. Its VK Teams button offers web messenger instructions and a separate
  desktop app link. The requester cabinet checks the account link only when the
  authenticated session advertises VK Teams. The requester home and profile
  tests cover this through the session provider. The linked chat menu shows the
  verified Helpdesk login, offers a direct web link and requests a fresh
  browser sign-in link on demand. The `/login` command follows the same flow.
  Incoming chat messages move the interactive screen below the user's message
  and replace the old screen. Free-form messages outside search, creation or
  reply input show the main menu. Studio buttons use the current field options.
  `presentation.py` supplies menu and draft cancellation controls for screens,
  notifications and file captions.
  The poller stores its cursor, private account links and conversation state in
  PostgreSQL. `scenario_chat.py` runs the same pinned Studio sessions and
  `web_api/request_scenario_submit.py` submission as the web cabinet.
  The menu labels the active draft from its pinned topic and current step.
  Catalog navigation uses `service_catalog_search` and the published Studio
  guide for optional area and symptom refinements. `conversation.py` groups
  catalog navigation below the choices in the same inline keyboard. Selecting
  a published topic starts a Studio draft.
  `scenario_files.py` serves published materials from the current authorized
  step and stores uploads within the current Studio session scope. Existing
  tickets and replies use canonical requester scope. The ticket list opens on
  the first page, with closed tickets excluded before search and pagination.
  Ticket history and notifications link to the authenticated requester detail
  page through `presentation.py`.
  `notifications.py` delivers public updates from a transactional outbox governed
  by notification rules.
  Public support replies and requester-visible status changes are sent as
  separate VK Teams messages with ticket actions, without replacing the open
  chat screen. Pending resolutions expose
  confirmation and reopen actions in chat history and notifications.
  `web_api/requester_handlers.py` shares the requester closure and reopen
  workflow with the web cabinet. The chat action checks the resolution version
  under the same ticket lock used for the transition.
  See `docs/HELPDESK_VK_TEAMS.md` for runtime configuration and acceptance.

- `server/observability/browser_runtime.py` validates the independent public
  browser DSN/rate and reuses backend environment/release identity. Its fixed
  schema is safely serialized into dynamic HTML by
  `server/static_pages/webapp_assets.py`; immutable assets contain no runtime
  DSN. Asset handlers refuse source maps.
- `webapp/src/observability/` owns runtime parsing, route-template matching,
  positive event/span projection and minimal SDK initialization. `main.tsx`
  installs React 19 root callbacks and the supported Router wrapper before
  rendering only when configuration is valid. SDK 11 uses explicit static
  trace lifecycle so the transaction privacy hook runs.

- `server/server.py` builds the Helpdesk aiohttp application.
- `server/observability/sentry.py` owns optional process Sentry initialization
  after `create_app()` and before `web.run_app()`, plus bounded shutdown after
  the serving loop stops. `config.py` supplies the existing environment contract;
  migrations/control/factory imports never initialize the SDK.
- `server/observability/privacy.py` projects error and transaction events onto
  safe fields: registered route templates, type/source locations, structural
  messages and timing/trace identifiers. Headers/bodies/queries/users/extra data,
  attachments, frame locals/source excerpts and free text never leave through
  these hooks. See the host runbook for runtime configuration and verification.
- `server/web_api/` provides authenticated Helpdesk browser and support APIs.
- `server/tech/snapshot.py` builds the read-only Tech Panel readiness model;
  the `endpoint_platform` connection-policy state is valid after the legacy
  Helpdesk agent runtime is retired.
- `server/tech/system_status.py` serves the admin landing page at
  `GET /api/web/admin/tech/status` with host load (1/5/15 minutes), memory, the
  Helpdesk installation volume, a bounded PostgreSQL ping and Observer runtime
  status. Unsupported measurements are null.
- The manager role opens the shared support workspace and uses the existing
  ticket queue, detail, workflow and service settings in `server/web_api/`.
  Studio access reuses `request_scenario_admin_handlers.py` and the canonical
  `/app/admin/request-template-studio` routes with a scoped authoring grant.
  `management_handlers.py` retains compatibility for older browser bundles.
  Reports use `/api/web/reports/summary` and return `REPORTS_UNAVAILABLE`
  (HTTP 503) when the data read fails.
- The Observer log at `/app/admin/settings/observer` uses
  `GET /api/web/admin/observer/traces` and shared Observer service filters.
  The server-debug MCP tool `observer_trace_list` reads the persisted
  projection. Ticket workspace responses skip Observer summary projection.
- `server/control_plane.py` controls the independent Helpdesk server lifecycle.
- `server/runtime_control.py` manages only the Helpdesk server and control
  plane units.

## Dynamic request forms

- Scenario publication/readiness: `tickets/request_scenario_publication.py`
  and `tickets/request_scenario_readiness.py` reuse the canonical evaluator,
  form/catalog processing dry-run and existing signed confirmation storage,
  with explicit atomic promotion of a bound public draft offering through the
  existing Service Catalog validator/repository. `publish_offering` defaults
  false; internal candidate simulation never takes authority from public JSON.
  The wizard's `scenario-offering-form.tsx` reuses catalog draft creation and the
  published template registry; software-install profile maps to `service_request`
  with existing offering metadata, leaving canonical ticket/policy runtime intact.
  Readiness includes all four simulation-only diagnostic failure outcomes
  (bounded coverage); imported unsupported pre-ticket attachments block publication.
  Graph-only numeric/text predicates use truth-equivalent representatives;
  multi-select policy inputs enumerate ordered subsets. Explicit unknown and
  omitted optional answers are distinct; unbounded policy inputs fail closed.
  Admin `readiness`, `publish-preview`, `publish` and `rollback-draft` routes
  require revision checks; publication validates locked canonical sources,
  creates an immutable version, changes the active pointer and consumes the
  actor/scope-bound token in one audited transaction. Business calendars are
  part of source binding. A rollback copies history into a new draft revision.
  Every routed branch must reference an active queue in the canonical source
  snapshot; nonempty routing IDs/codes alone cannot establish readiness.
- `tickets/request_scenario_processing.py` applies admin-saved, server-loaded
  published policy references via `HelpdeskPolicyRepo.resolve_policy_ref` after
  inherited registry overlays. Canonical create and dry-run share this bridge;
  requester commands cannot inject references. SLA row activity and explicit
  deadline readiness are fail-closed. No separate processing engine is added.
- `tickets/service_catalog_preview.py::simulate_service_catalog_processing`
  passes the already validated canonical submission to Policy Health via a
  trusted internal keyword. Request JSON cannot inject that context. Requester
  preview and admin scenario simulation share this path without ticket writes.
  Scenario requester preview additionally refreshes/share-locks the current
  queue; submit repeats preview and refuses a removed or inactive target.
  `tickets/create_flow.py` additionally checks actual scenario routing before
  SLA/OLA, approvals and playbooks through an internal `require_active_queue`
  parameter. `web_api/requester_handlers.py` rolls back the typed queue failure
  as `PROCESSING_UNAVAILABLE`; legacy creation keeps its default behavior.
  Frontend publication, simulation and version history live in the corresponding
  `webapp/src/features/request-template-studio/scenario-*.tsx` modules.
- Guided scenario contracts/storage: `web_api/dto/request_scenario.py`,
  `app/db/request_scenario_models.py`, additive migration 147. See
  `GUIDED_REQUEST_SCENARIOS.md` for limits, immutable version/session pins,
  cleanup classification and the 147 → 146 rollback boundary.
  `web_api/request_scenario_admin_handlers.py` returns bounded `issues`
  (`code`, Pydantic `path`, safe Russian `message`) on DTO validation failures,
  without submitted values or exception details. Frontend `scenario-issues.ts`
  resolves indexed/graph paths to step/field labels and explains the required
  explicit Else route separately from configured conditional branches.
- Studio materials and answer files: migration155 adds `RequestStudioAsset`;
  `tickets/request_scenario_assets.py` validates scenario material refs, projects
  owned session files and claims retained visible answers into canonical ticket
  Artifacts/initial chat/context in the submission transaction. Authenticated
  `web_api/request_scenario_asset_handlers.py` owns scoped streaming/upload/remove
  and safe download using published category ancestry or pinned session access.
  `request_scenario_session_repo` integrates projection/back/
  submit; scalar answer DTOs/policy semantics remain unchanged. Frontend
  `scenario-author-attachments.tsx` and requester `scenario-attachments.tsx`
  add picker/drop/paste and reuse the safe in-page raster viewer.
  `use-scenario-editor.ts` carries explicit copy provenance to service creation;
  source material is rebased to fresh scenario-owned descriptors with idempotent
  retries and async local-text preservation. Generic foreign refs remain invalid.
  Bounded
  `server/scripts/cleanup_request_scenario_assets.py` defaults to dry-run for
  expired unsubmitted files; reset preserves author materials. Ticket purge
  removes claimed ownership transactionally and unlinks only after confirmed
  caller commit, retaining shared blobs/unknown outcomes. Contracts and limits:
  [guided scenarios](GUIDED_REQUEST_SCENARIOS.md#diagnostic-and-attachment-boundary-p9).
- Studio v3 entrances: the strict scenario DTO adds `entry_points` and
  `editor_layout.positions` to existing immutable definition JSONB. Session start
  and simulation accept `entry_point_key`; requester catalog projects safe
  `catalog_items`. `request_scenario_session_repo` pins server-resolved context in
  `results._entry_point`, preserving it on Back; submission `reported_context`
  cannot supply facts. Validation/readiness cover all entrances under one bounded
  coverage budget. No new migration or external Endpoint contract is introduced.
- Unified service Studio: `webapp/src/pages/admin/request-template-studio-page.tsx`
  opens the catalog and creates an empty v3 map directly. The palette and a
  unique Start node use `scenario-map-*`; dashed Start edges create named catalog
  entrances, never executable transitions. `scenario-purpose` owns placement;
  `scenario-processing-facts` sends typed facts to existing server policies.
  `request_scenario_submission.derive_scenario_form` projects visited visible map
  fields into canonical validation; `request_template_submission` keeps processing
  bindings but ignores independent template questions for v2. V1 pinned sessions
  and historic definitions remain compatible; layout edits preserve their schema.
  `request_scenario_conversion` safely creates drafts from supported old forms;
  existing/archived maps are never overwritten and conversion never publishes.
  `request_scenario_document` validates/export JSON/YAML against the same DTO;
  `scenario-document-panel` applies imports through existing revision/CAS saving.
  Admin routes add POST `/request-studio/services`, `/convert-forms`,
  `/documents/validate`, GET `/scenarios/{id}/document`. Migration 149 permits
  version 1/2 without rewriting rows; downgrade refuses persisted v2 versions.
  See `docs/UNIFIED_SERVICE_SCENARIOS.md` for current click-by-click authoring.
  Existing session, policy, audit and confirmed-publication owners remain canonical.
  Schema v3 adds map-owned `processing.sla_profiles/routes/defaults` and transition
  selections. `request_scenario_submission` derives defaults and branch assignments
  from revalidated retained history; `request_scenario_processing` adapts them to
  canonical routing/SLA contexts after registry overlays in preview and create.
  Map selection survives lifecycle policy resolution; no separate SLA engine or
  global per-profile policy is introduced. Migration150 permits immutable1/2/3
  and refuses downgrade with v3 rows. Document import validates configured active
  queues/calendars without saving or publishing. `service_catalog_search` ranks
  only the authorized published catalog exposed by `/api/service-catalog/current?q=`;
  explicit Russian symptom families retain device/system anchors, and symptom-only
  queries interleave offerings before repeating one; `offering_title` labels results.
  requester catalog search opens a selected offering/entry without authority input.
  `approval_policy` resolves a missing requester-manager snapshot through trusted
  Registry/UI identity; policy health and actual creation share canonical approver
  fallback resolution. Requester preview supplies authenticated requester context,
  never manager authority from form answers. The generated machine contract lives
  at `docs/contracts/request-scenario.schema.json`; regenerate/check it with
  `scripts/export_request_scenario_schema.py` after DTO changes.
  Catalog metadata uses the immutable version referenced by the active pointer
  (not the greatest historical version), and the latest scenario/draft timestamp.
  `app/repos/request_scenario_repo.py` searches offering request types and Studio
  profiles by machine codes and Russian labels for scenarios and legacy forms
  before sorting and paginating offering cards. `tickets/request_studio_catalog_projection.py`
  groups scenarios/history into one card per offering and separates requester mode
  from editing status using the shared public-ancestor guard. Admin catalog query
  adds bounded `service_code` and exact `offering_code` selectors. `offering-card`
  and `catalog-services-workbench`/`catalog-offering-inspector` render the
  tree/list with inline selected-service settings. `catalog-service-model` projects named entrances
  separately from their canonical Offering, preserving active published labels
  and draft differences. `catalog-geometry` owns pointer/keyboard resizing.
  `catalog-structure-data` assembles unfiltered catalog pages for service leaves
  in the hierarchy; inspector heading actions open linked maps without a separate
  map catalog tab. Form/new-map/shared-entrance creation uses one service action.
  Admin catalog adds draft/published entrance summaries and public entry keys,
  plus `available`/`hidden` filters; existing offering pagination stays compatible.
  `ServiceCatalogRepo.upsert_offering_draft` validates bounded ordinary-form
  grouping/search metadata and locks category membership. Category archive also
  checks ordinary offerings using the folder. No migration or requester policy
  override is introduced. The offering-scoped route selects the same inspector;
  expert settings have a separate offering route with collapsed groups.
  `scenario-publication-summary` reuses requester block preview controls and
  links the immutable publication result to `/app/requester/new?offering=...`.
  Requester selection is validated against its existing public catalog; keyed
  request-page content keeps draft restoration isolated per intent/offering.
- Local Studio v4 implementation (not deployed): explicit CAS POST
  `/api/web/admin/request-studio/scenarios/{identifier}/upgrade-v4` preserves the
  prior `execution_semantics` and checks normalized source equivalence; ordinary
  saves cannot silently upgrade a persisted draft. Immutable versions and pinned
  legacy sessions remain unchanged. `request_scenario_runtime` and session/processing
  replay server-validated `action_key` history; form step-preview projects conditional
  actions. `request_scenario_conversion`, DTO, readiness and canonical schema own
  the v4 rules. Navigation and SLA nodes are separate; legacy SLA settings remain
  represented. Rich documents and scoped author assets use `scenario-rich-*` and
  `request_scenario_assets`, with asset rebinding on copy.
  v4 `sla_attachment`/`routing_attachment` add one setting of each kind per
  ordinary `attached_to` target. Their strict DTOs have no transitions; graph
  validation excludes them from employee flow and reports invalid/duplicate
  targets. Submission replays settings only for retained targets before selected
  edge assignments; terminal attachments precede explicit final overrides.
  `submit_ticket.route/routing_policy_ref` adds the analogous final route choice;
  inherited fields remain omitted on the wire. `request_scenario_processing`
  validates SLA and routing policy availability for save/import/publication.
  Scoped admin simulation retains settings attached to reachable targets;
  readiness uses the unchanged canonical employee traversal. Fragment extraction
  reports external `attachment_target` dependencies (`mappings.blocks`) and
  remaps internal targets plus routes/profiles/policies without schema migration.
  Policy fragment dependencies are kind-specific (`sla_policy_ref` and
  `routing_policy_ref`) with separate `sla_policy_refs`/`routing_policy_refs`
  maps. Legacy `policy_refs` remains a fallback for SLA and unambiguous routing-
  only codes; an identical code in both registries requires a distinct route map.
  `test_request_scenario_attachments.py` covers retained branches, backtracking,
  precedence, validation, legacy semantics, interchange and readiness.
  Optional v4 `submit_ticket.sla_profile/policy_ref` selects a final SLA after the
  retained path; omission preserves inheritance and the prior wire format.
  Graph/source checks, publication/import policy availability and fragment remapping
  share existing validators. `service_catalog_preview` returns trusted SLA source
  metadata and canonical simulation time basis. `scenario-terminal-sla-model`
  bounds structural route alternatives; `scenario-terminal-sla` shows inherited
  choices and the actual tested path/queue/SLA, without evaluating policy durations
  or claiming conditional paths feasible. Finish creates no ticket/SLA obligation.
  `request_scenario_fragment_handlers`, `request_scenario_fragment_library` and
  `request_scenario_fragments` provide list/create/detail/archive and CAS insert;
  explicit dependency and fact mappings, copied asset claims and destination v4
  checks protect reuse. `scenario-fragments` owns the author UI. Migration 157
  follows 156 and permits v4; 158 follows 157 and adds retained fragment tables.
  Downgrades refuse persisted v4 drafts/versions or saved fragments respectively.
  `scenario-map-workbench`/canvas now render the selected editor within a node,
  with viewport-relative insertion and context actions; contextual controls are
  temporary. `scenario-save-recovery` rechecks the same admin identity after login
  in a separate tab without remounting the draft. See
  `docs/STUDIO_INLINE_V4_IMPLEMENTATION_2026_11_06.md` for verification and limits.
- Studio v3 `scenario-wizard` composes map/testing/publication/version panels.
  Processing readiness remediation opens the separate `scenario-processing`
  inspector with the requested policy first and focused; `Обработка услуги`
  opens the same draft-bound controls without selecting a runtime block.
  `scenario-policy-editor` reuses Forms Builder closure/visibility controls and
  the existing policy publish API. New copies have `request_template` scope with
  no scope target, so inherited policies stay unchanged; only explicit map refs
  activate them. Apply changes the draft only and retains normal publication gates.
  Forms Builder `policy-field-options` supplies Russian field/result labels and
  descriptions for Studio's friendly controls; canonical keys and unknown values
  are preserved. No policy evaluator or second configuration store is introduced.
  `scenario-map-workbench`, `scenario-map-canvas` and `scenario-map-model` own
  React Flow geometry, bounded undo/redo, atomic insertion/reconnection/deletion
  and cycle guards. `scenario-delete-dialog` keeps destructive draft edits and errors
  visible; `scenario-block-routes` exposes decision/check conditions and fallback routes
  and `scenario-answer-branches-editor` offers typed incoming-question answers before
  any target exists. `scenario-answer-branches` discovers the nearest answer source
  and creates/reconnects canonical conditional transitions atomically with a new step;
  canvas answer handles share these mutations. Existing transition metadata and
  missing-answer semantics remain unchanged. Advanced rules remain
  in independently collapsible cards with accessible summaries supplied by
  `scenario-condition-summary` (labels only, no client evaluator). A decision can
  be inserted into a transition, preserving its original condition, priority and
  processing facts; its previous continuation becomes the new decision fallback.
  `scenario-template-questions` imports
  mandatory canonical form answers before a selected ticket result. Admin
  `RequestScenarioRepo.simulate` retains the reached route on form/policy preview
  failure, returning optional `processing_error` and null `processing`; this never
  changes requester creation or publication guards. Stable geometry keeps entrances
  independent of their targets. `scenario-pending-entrances` persists unfinished Start-connected entry cards in bounded optional editor_layout.pending_entrances and atomically completes entry_points. `scenario-connection-menu`/`scenario-map-connections` add steps from dropped native handles, preserving typed branches/continuations; `scenario-catalog-entrance` edits pending card names without a target form; `scenario-entry-inspector` edits entrance names and destinations. Canvas connect/reconnect guards prevent route links into entrance cards;
  `scenario-edge-inspector` edits canonical transitions using the existing typed
  condition editor. Настройки карты is visual metadata, never a runtime node. Seven visual
  types reuse the eight existing runtime kinds. `scenario-approvals` reuses the
  policy registry and ticket approval lifecycle; no client SLA/workflow evaluator.
- `tickets/request_scenario_validation.py` validates reachable acyclic graphs,
  field dependencies, typed conditions, terminal/fallback safety and role mapping.
  `request_scenario_conditions.py` owns the canonical condition evaluator and
  priority-ordered transition selection, including explicit instruction escape
  permission (`request_ticket` to review) shared by projection and advance.
  `request_scenario_runtime.py` executes that graph for simulation and sessions,
  normalizes visible answers through existing codecs and clears downstream state
  on Back. It has no DB, ticket creation or Endpoint dispatch side effects.
  `request_scenario_simulation.py` can isolate a complete reachable draft portion
  for admin testing only, retaining broken edges/conditions for strict validation
  and returning a visible limited-scope disclosure. Publication and sessions still
  validate the full definition. Category archive guards include entrance-bound
  drafts/current versions and usable pinned sessions; archived maps release guards.
  Admin simulation's explicit `author_preview` mode uses
  `request_scenario_author_preview.py` to walk unfinished draft prefixes with the
  same canonical answer/condition engine. Only missing continuations, unset
  processing defaults and disconnected draft blocks may remain unfinished;
  unknown targets, ambiguous fallbacks, cycles and unsafe inputs still fail.
  It returns `preview_stop` at unfinished routes and guarded incomplete-processing
  results, never synthetic ticket success/SLA. Normal sessions, publication and
  the default simulation path remain strict. The employee full-page preview
  prepares the current draft automatically and uses this read-only replay API.
    Admin catalogue rows expose `has_draft_changes` from normalized complete draft
    versus published definitions; `request_studio_catalog_projection.py` includes
    both unpublished maps and edited published maps in the draft filter.
  `web_api/request_scenario_admin_handlers.py` exposes authenticated admin CRUD,
  catalog/search/version reads and simulation; `dto/request_scenario_admin.py`
  defines strict bodies and bounded inputs. `app/repos/request_scenario_repo.py`
  binds existing catalog/template records, serializes edits by service/draft
  revision and writes the existing catalog audit in the same transaction.
  Requester form/bootstrap/profile/device reads and ticket creation/detail routes
  also admit the admin role already granted the requester workspace. Scenario
  commands accept that role while retaining the authenticated actor as owner;
  admin requester routes have no cross-owner bypass. Ticket pages can read the
  owner's consent list/detail. Device binding, consent
  decisions and unrelated ticket actions retain their previous role boundaries.
  Persistent requester sessions and safe publication are documented above and
  in `GUIDED_REQUEST_SCENARIOS.md`.

- `server/tickets/form_catalog.py` is the compatibility facade and catalog
  persistence/augmentation boundary. Existing import names and callable
  signatures are retained.
- `form_defaults.py` owns default packs, constant vocabularies and priority
  compatibility defaults. `form_field_values.py` owns codecs, visibility and
  submission validation; it depends on defaults. `form_schema_validation.py`
  owns field/schema/role/template normalization and imports the shared pattern
  validator from values. Neither module imports the facade.
  Explicit empty `priority_policy` survives repeated normalization; setup-help
  forms keep the same questions in the source, conversion and requester projection.
  Missing legacy policies still receive compatibility fields/default processing.
- Checkbox values use explicit aliases; ordinary text conditions remain case
  sensitive. Hidden values/errors are excluded without masking invalid visible
  dependencies. Required numeric zero is valid subject to min/max. Invalid regex
  is rejected at publication and fails closed on submission of legacy packs.
  Python conditional/comment groups are outside the shared browser syntax;
  escaped group-like literals and character classes remain valid.
- `webapp/src/features/requester/dynamic-form/index.tsx` mirrors these boundary
  cases. Invalid checkbox state remains editable but blocks submission; render
  helpers do not turn a bad string into true or crash the requester form.
  Text-like controls render the raw editing string so trailing spaces and textarea
  line breaks survive keystrokes. Normalization remains in required/validation
  and payload helpers. Scenario answer state and dynamic preview keep live values.

## Compatibility ticket detail UI

- `webapp/src/pages/tickets/detail-page.tsx` composes
  `hooks/use-ticket-detail-controller.ts` and `detail-workspace.tsx`, retaining
  its exported component/label facade. `detail-formatting.tsx` contains shared
  display helpers; `sections/` owns the existing dialog, status, passport,
  automation, diagnostics, context and sidebar presentation.
- Controller state holds the message draft independently of fetched detail,
  preserving it across refetch. Query keys, invalidation and permission checks
  remain those of the original page.
- The active router's `lazy-pages.tsx` ticket-detail export renders
  `TicketListPage` from `list-page.tsx`. The split page is a compatibility surface,
  exercised directly by component tests and `tests/detail-compatibility.spec.ts`.
  Its Vite fixture is built automatically by Playwright before the Python fixture
  server starts; it is not a production route or asset bundle.

## Problem scheduler shutdown

- `server/app/services/problem_candidate_scheduler.py::stop` shields the
  cancelled child task while its cleanup runs and preserves cancellation of
  the calling task, including repeated cancellation. The child reference is
  cleared only after termination. Event-barrier regressions live in
  `test_scheduler_stop_cancellation_no_db.py`.

## UI-user creation conflicts

- `server/app/repos/ui_users_repo.py` rolls back failed user creation and emits
  a constant conflict message. The reported `ValueError` suppresses the SQL
  exception chain so password hashes cannot appear in its formatted traceback.
  Regression coverage lives in `server/tests/test_ui_users_repo_no_db.py`.
- `server/app/db/engine.py` hides bound SQL parameter values in runtime engine
  logs and statement errors. `server/tests/test_db_engine_pool_config.py`
  verifies this against the configured SQLAlchemy engine without a DB connection.

## Requester consent decisions

- `server/consent/service.py` requires the operation lifecycle transition to
  succeed before a browser consent decision can be committed. A failed
  compare-and-set raises `ConsentAccessError` with
  `OPERATION_STATE_CONFLICT`/409; the requester handler rolls back the decision
  and its ticket event. Missing or no-longer-waiting operation subjects also
  return this conflict. Endpoint dispatch remains outside this service.
- Approval also requires an `endpoint_operation` with a persisted, unsubmitted
  `EndpointOperationLink` for `context.diagnostic.collect`. Missing or retired
  delivery returns `OPERATION_DELIVERY_UNAVAILABLE`/409 and rolls back the
  decision and event; denial remains available for legacy subjects.
  `endpoint_operation_reconciler.py` claims only queued/sent/accepted/running
  operations and cancellation monitoring, never local consent holds.
  `test_consent_endpoint_delivery_persistence.py` covers the PostgreSQL hold,
  durable retry after a transport failure and orphan approval rollback.

## Ticket creation

- `server/tickets/create_flow.py` preserves the keyword-only public create
  adapter and groups internal inputs in `TicketCreateInput`. Trusted
  `VerifiedRequesterBinding` remains a separate argument. The identity helper
  retains the original claimed-binding flag even when verification rejects it,
  preventing fallback to an unrelated active binding. `TicketCreateContext`
  carries registry/requester snapshots into `_prepare_ticket_custom_fields`
  and `_persist_and_initialize_ticket`; the caller still owns the transaction.

- `server/tickets/create_flow.py` verifies `browser_no_device` requester identity
  against `RequesterIdentityResolver.resolve_person_for_web_user` before
  assigning any requester/person/context fields. A client account dictionary
  is not an authorization claim. Mismatch raises `RequesterIdentityMismatch`;
  both create handlers roll back and return `REQUESTER_IDENTITY_FORBIDDEN`/403.
  Resolver failure raises `TicketInitializationError("requester_identity")`
  and returns the existing safe 503 after rollback. Verified binding and
  public-create composition retain their existing boundaries.
  Authorized emergency/profile-optional forms also support authenticated actors
  with no Registry identity and no person claim; these tickets remain unlinked.

- `server/requester/create_idempotency.py` owns durable requester-create
  reservations. `POST /api/web/requester/tickets` requires an 8–128-character
  ASCII `Idempotency-Key`; actor/key/payload hashes and the ticket link live in
  `requester_ticket_create_requests` (forward migration 144). Reservation,
  ticket side effects and response construction share one transaction. A
  concurrent duplicate waits for the first commit or rollback; a changed body
  or deleted-ticket tombstone returns `CREATE_REQUEST_CONFLICT`/409.
- A replay uses `RequesterIdentityResolver.get_ticket` with current actor
  scope. It reads an existing public-access event only after authorization
  and returns its code only if it still matches the ticket's current hash.
  The ledger never stores response bodies or codes and does not reissue tokens.
- `webapp/src/features/requester/create-intent.ts` retains the pending key in
  actor/intent-scoped sessionStorage. The requester form reuses it after a
  failure or refresh and clears it after success. A conflict offers ticket
  review and an explicit separate intent; unavailable storage stops submission.

- `server/tickets/create_flow.py` initializes ticket routing, SLA and OLA in
  the caller's transaction. A required stage failure raises
  `TicketInitializationError`; requester and ticket-create HTTP handlers
  roll back before returning `TICKET_INITIALIZATION_UNAVAILABLE`/503.
  A policy service's normal no-policy result is not a failure.
- `server/tickets/public_ticket_handlers.py` keeps public ticket creation,
  required routing/SLA/OLA and public-session issuance in one transaction.
  It constructs the response before committing. `AuthService` accepts the
  caller's session; `AuthTokensRepo` flushes without committing in that mode.
  Standalone public authorization retains its owned transaction.
- `server/web_api/requester_handlers.py::_has_contact_for_emergency` is shared
  by preview/create. A display name alone does not satisfy `contact_required`;
  profile phone/e-mail and explicitly supplied contact fields remain accepted.

## Requester ticket authorization

- `server/requester/identity_service.py` shares one access predicate between
  recent-ticket lists and direct ticket lookup. `get_ticket` queries the exact
  ID or code rather than searching a bounded list of 300 recent tickets.
  Legacy actor/person/active-binding scopes and strict neutral requester
  reference/snapshot validation are preserved. Policy annotation runs only
  for the authorized result. Regression checks are in
  `server/tests/test_requester_ticket_lookup.py` and its no-DB companion.

## Workflow transaction failures

- `quality/reopen_message.py` builds the stable public chat payload for explicit
  requester/user reopens. `quality/reopen_service.py` persists it atomically with
  reopen/quality facts; requester and quality/public routes publish the captured
  event only after commit. Operator notes remain private. The exact T-000077
  staging recovery helper is documented in `QUALITY_LOOP.md`; no history rewrite.

- `server/tickets/workflow_service.py` separates pure status/timestamp builders
  from waiting effects, gate actions and persistence/finalization. Timestamp
  resets retain their original precedence over explicit resolution metadata.
  All stages run under the same row lock and caller transaction; required
  effects still fail closed before commit.
  Closing preserves an already stopped `resolution_at`; `closed_at` records
  independent acceptance/closure. With no stopped SLA, the close-time fallback
  remains. Reopening clears the prior cycle timestamps. Regression coverage is in
  `test_workflow_update_builder_no_db.py`; `scripts/helpdesk_repair_t75_sla.py`
  provides an admin-only, fingerprinted, staging-only T-000075 repair from its
  verified SLA stop event, with an atomic internal audit and no bulk migration.

- `server/tickets/workflow_service.py` locks and refreshes the ticket before
  policies or lifecycle side effects. A stale `from_status` raises
  `WorkflowTransitionConflict`; status/confirmation/reopen HTTP handlers return
  `WORKFLOW_CONFLICT`/409 after rollback. `TicketEventsRepo.get_ticket` keeps
  ordinary reads unchanged; `for_update=True` flushes pending writes before
  refreshing because production sessions disable autoflush. The caller owns
  commit/rollback and therefore the lifetime of the row lock.
- Automatic reply transitions choose their target under the same row lock.
  An unavailable or duplicate fallback is a no-op instead of restoring a stale
  status. Concurrency and pending-assignment checks live in
  `server/tests/test_workflow_concurrency.py` and its no-DB companion.
- Support take-in-work keeps the status transition and self-assignment in one
  transaction. Assignment rejection rolls back before `ASSIGNMENT_CONFLICT`/409;
  unexpected failures roll back through the session context and return 503.
- Legacy and support queue-change/reroute handlers require both OLA close and
  restart to succeed. Failure rolls back queue, timers and events before a safe
  503 response and before broadcasting. Mass queue changes retain per-item
  transactions: a failed item rolls back and reports an error, while previously
  committed successful items remain applied.
- `server/tests/test_workflow_atomicity_no_db.py` checks HTTP error/broadcast
  ordering; `server/tests/test_workflow_atomicity.py` checks persisted state,
  events and mixed-result mass actions with isolated PostgreSQL.

## Support reads

- `server/web_api/support_handlers.py` returns `DB_UNAVAILABLE`/503 when
  command-center or workspace-summary reads fail, without a successful empty
  payload or internal exception details. Queue and summary malformed `limit`
  values return `VALIDATION_ERROR`/400 before database access.
- `webapp/src/pages/support/command-center-page.tsx` shows explicit errors and
  unavailable summary counts on first-load failure. A refetch failure keeps
  previously loaded tasks visible together with the error warning.

## Ticket event retries

- `server/tests/test_ticket_event_idempotency_concurrency.py` checks real
  PostgreSQL server-event deduplication after two concurrent retries have both
  passed their preliminary SELECT, for both event IDs and message IDs.
  Migration `132` owns the partial unique indexes; the test does not substitute
  for actual browser/WSS acceptance.

## Requester inventory projection

- `web_api/inventory_handlers.py`: administrator search, confirmation/removal and a
  requester-only inventory read; `registry_inventory_links` stores the
  approval and last accepted inventory snapshot (migration 159).
- `POST /api/web/admin/registry/inventory-people/search` exposes selectable
  inventory employee records only to administrators. The profile form
  `features/inventory/inventory-link-form.tsx` confirms the selected record
  through the existing audited `PUT .../people/{person_id}/inventory-link`.
- `registry/inventory_directory.py`: bounded verified HTTPS consumer of the
  web_ovpn employee and assignment contract. No Endpoint control calls.
- `GET /api/web/support/tickets/{ticket_id}/inventory-devices` and
  `GET /api/web/admin/registry/people/{person_id}/inventory-devices` serve
  operator views of confirmed assignments from `web_api/inventory_handlers.py`.
  The ticket read uses the standard queue ACL and ticket requester identity.
  The administrator read is scoped to the selected Registry person. Both
  recheck account approval after the provider read and return stale presence
  as unknown. The shared `features/inventory/operator-inventory-devices.tsx`
  component uses the ticket capability readiness API for the exact Endpoint
  target and links to the operator-facing inventory origin.
- `web_api/inventory_status.py` serves the dedicated bearer-authenticated
  `POST /api/internal/inventory/v1/helpdesk-account-status` for web_ovpn.
  The batch query projects only explicitly requested inventory UUIDs whose
  active account and verified alias still match their approval.
- `registry/inventory_binding_refresh.py` refreshes linked employee assignments
  at requester bootstrap and every two minutes when the worker is running.
  `registry/inventory_device_binding.py` reconciles confirmed assignments
  from UI VPN with exact Endpoint references and records changes to managed
  bindings. This reconciliation does not query AD.
  `app/repos/inventory_binding_authority.py` limits their effective scope to a
  current employee approval and a five-minute lease (migration 161).
- `auth/inventory_invitation.py`: one-time employee invitations tied to
  registry department and inventory ID (migration 160). Registration
  commits the new profile, link and invitation consumption together.
  Valid invitations preview and confirm one employee. The separate optional
  registration search in `web_api/inventory_handlers.py` reads bounded
  suggestions through `registry/inventory_directory.py` and grants no access.
  `registry/registration_account_status.py` marks suggestions with existing
  accounts using verified login aliases and inventory IDs or name/department;
  the public response hides the private IDs. Registration lists up to five
  matches and disables already registered employees.
- Signup records an explicit employee selection as a profile declaration.
  `web_api/inventory_handlers.py` resolves it only in staff inventory views,
  displays fresh confirmed UI VPN assignments for a unique exact match, and
  skips employees already linked to a confirmed account. The `suggested`
  projection cannot grant requester device access or select a diagnostic target.
- The requester profile uses the projection for display. Ticket-device access
  and diagnostic authorization remain on their existing paths. See
  [staging integration](../../docs/HELPDESK_INVENTORY_STAGING.md).

## Endpoint operation facade

- `webapp/src/features/queues/api.ts::postSupportTicketToolRun` reuses
  `diagnostics/endpoint-run-intent.ts` for actor/ticket-scoped safe retries across
  queue, detail and support workspace launchers.
- Registry claim projections in `registration_service.py` and `service.py`
  include provenance for the administrator requests tab; possession conflicts
  remain subject to separate explicit ownership review.

- `server/web_api/session_handlers.py` projects registration capabilities and the
  bounded public `GET /api/web/session/registration-options` schema/department
  list; `POST /api/web/session/register-requester` completes requester signup.
  `POST /api/web/session/registration-mail-code` starts mandatory mailbox proof
  for both public local-account creation routes.
  Neither route grants caller-selected roles, profiles or device bindings.
- `server/auth/requester_registration.py` owns transliteration, concurrent login
  allocation and atomic account/own-profile creation through the canonical
  `UiUsersRepo` and `RequesterIdentityResolver`. Migration `152` persists
  `web_requester_registrations` retry receipts; replay requires the original
  password and exact original non-password payload. Existing repo callers retain
  `create_user` commit behavior; signup explicitly uses `commit=False`.
- `registry/profile_schema_service.py` and `requester/identity_service.py` retire
  required requester locations, expose «Отдел», preserve historical location links
  and allow an existing own archived department to remain during contact edits.
  `registry/registration_form_service.py` returns only active new choices.
- `scripts/helpdesk_requester_departments.py` imports the names-only 30-department
  catalog at `server/registry/requester_departments_20260831.json` and archives
  exact reviewed synthetic staging records through audited Registry operations.
  It requires a database guard, actor, backup-owning wrapper and plan fingerprint;
  existing profile/device/ticket references are retained. See
  `docs/WEB_FIRST_REGISTRATION_UX_CONTRACT.md` for the lifecycle and browser path.
- `server/web_api/requester_handlers.py::handle_web_requester_device_link`
  resolves a complete authenticated RegistryPerson before typed Endpoint
  redemption through `server/endpoint_adapter/http.py` and `wire.py`.
  Before the adapter call, `auth.rate_limit` limits the verified actor + trusted
  client IP pair to 5 attempts / 600 seconds (`DEVICE_BINDING_THROTTLED`, 429,
  no-store). A different IP has a separate bucket; untrusted forwarded headers
  cannot change the client IP. This uses the existing single-process limiter.
- `server/registry/endpoint_possession_service.py` owns locked policy checks,
  idempotent primary activation and conflict claims. Migration `146` adds
  `registry_endpoint_device_mappings`; no mapping is inferred from legacy IDs,
  hostname or ticket diagnostic targets. `RegistryPort.bind_endpoint_possession`
  is composed locally; unsupported external commands fail closed.
- The requester wizard at `webapp/src/pages/requester/device-link-page.tsx`
  uses `device-link-state.ts` for memory-only fragment capture before auth routing.
  `device-connection-guide.tsx` provides keyboard-accessible Windows and Linux/ALT
  instructions: Windows tray/copy/renew with optional images in `webapp/src/assets/guides`;
  Linux uses the existing owner-change assistance route, since its agent has no tray
  code UI. Codes are never published by the instructions.
- `webapp/src/pages/requester/home-page.tsx`, `home-readiness.tsx` and `home.css`
  compose the requester action dashboard, flat recent-ticket rows and server-derived
  profile/device readiness, preserving consent decisions and no-device form policies.
  `components/shell/requester-sidebar.tsx` and `requester-shell.css` scope the light
  navigation to requesters; the shared shell keeps staff workspace switching available.
- The КООРДИНАТА brand uses the white/gold sign-in emblem and the compact green/gold
  mark in `webapp/src/assets`. The compact mark is built into a fingerprinted asset
  for the browser tab and the requester and admin navigation. Direct requests to
  `/favicon.svg` use the compatibility copy in `webapp/public/favicon.svg`.
  The login styles are in `webapp/src/features/auth/login-page.css`; the requester
  sidebar and mobile topbar link back to the requester dashboard.
- The admin landing page uses the same emblem with a dashboard header and
  permission-filtered domain cards. The admin sidebar and mobile topbar
  link to `/app/admin` with the compact Координата mark.
- Requester preview/create carry explicit `device_scope: none` through
  `TicketContextBuilder`; optional device selection cannot silently fall back to
  the primary computer. Ticket Endpoint snapshots require an exact Registry
  mapping and a fresh provider projection. Canonical form availability defaults
  allow no-device requests while preserving explicit device-required policies.

- `server/diagnostics/` projects the Endpoint diagnostic capability, validates
  ticket access and stores reconciled evidence.
- `server/endpoint/` contains the HTTP adapter and versioned contract types.
- `server/endpoint_adapter/wire.py` validates the published multi-capability
  response and the bounded Context API device presence projection. Support
  snapshots consume `EndpointPort.read_device_presence` for Endpoint-backed
  tickets; unknown provider state never falls back to Helpdesk transport presence.
  The HTTP adapter projects only `context.diagnostic.collect`
  into Helpdesk; its read-only risk, consent and parameter schema remain exact.
  Published Windows native capability descriptors are validated in the same
  response and never authorize additional Helpdesk operations.
- `server/app/repos/` persists ticket, operation and Endpoint facade state.
- `server/tests/test_endpoint_operation_persistence.py` checks PostgreSQL
  rollback before remote dispatch and persisted-key replay after a simulated
  worker exit/lease expiry. Its idempotent provider is a stub; real provider
  transport and Windows acceptance remain separate gates.
  It also checks complete diagnostic-session/link attribution for a supported
  100-character UI login. Revision `145` widens the diagnostic-session actor
  column to match `UiUser.user_login`, preserving nullable/UUID compatibility.
- `server/web_api/support_handlers.py` exposes the canonical support
  diagnostic route and its browser compatibility alias.
- `server/web_api/requester_handlers.py` derives a `VerifiedRequesterBinding`
  only after the authenticated requester-device ownership check;
  `server/tickets/create_flow.py` accepts that internal context only when its
  device, person, and binding identifiers match, preserving requester scope
  for shared devices without changing the public request payload.
- `server/web_api/admin_handlers.py` supplies the browser admin bootstrap;
  its active feature catalog is limited to inventory, forms and the Tech Panel
  and does not advertise retired agent rollout or module-workbench surfaces.
- `server/tickets/handlers.py` projects requester and support UI presence;
  the retired Helpdesk agent runtime is always reported as offline.
- `server/registry/primary_agent_resolver.py` resolves a person's primary
  Endpoint device and projects runtime presence when the supplied state
  provider is available; an unavailable provider remains `unknown`.
- `server/tickets/diagnostic_policy.py` uses the ticket-context target rather
  than the retired Helpdesk agent runtime; an explicitly offline Endpoint
  target records a `diagnostic_autorun_skipped` event instead of starting a
  diagnostic playbook.
- `server/web_api/registry_handlers.py` creates admin registry people with a
  server-generated UUID, so the identity and audit flows never accept a
  caller-supplied person identifier.
- `server/web_api/user_account_handlers.py` provides admin-only GET/PUT
  `/api/web/admin/users/{person_id}/account` for unified profile/account access
  administration; `app/services/user_accounts.py` owns the transactional command
  and `web_api/dto/user_account.py` validates bounded secret-safe inputs.
  Role, verified login linkage, direct queues, groups and audit share one
  transaction; passwords never enter response/audit projections.
  `webapp/src/pages/admin/users-page.tsx` composes the Users workspace; the
  registry page retains device/reference jobs. `features/users/user-card.tsx`
  hosts selected-person operations and password recovery. Users registry settings
  contain the global password request list, CSV operations and profile schema.
  Registry presentation, state/actions, dialogs and tab definitions are split
  across `registry-workspace.tsx`, `use-registry-workspace.ts`,
  `registry-workspace-dialogs.tsx` and `registry-workspace-tabs.ts` under
  `webapp/src/features/admin/registry/`; `registry-person-tools.tsx` exposes
  selected-person advanced operations without another people table. Successful
  operations invalidate account/access caches; clean cards adopt new state and
  dirty conflicting drafts require an explicit reload before saving.
  See [the admin Users workflow](../../docs/ADMIN_USERS_WORKSPACE.md).
- `server/registry/password_reset_service.py` projects password request targets
  for the admin-only registry handlers. Exact local logins take precedence.
  A contact email can identify a target through a unique profile and confirmed
  UI login. For unrecognized email only, an admin can explicitly choose a
  verified local account from its profile and record how identity was checked.
  Completion rechecks the selected target and saves the password,
  request resolution, UI token revocation and audit in one transaction.
- `app/repos/ui_actor_memberships.py` resolves only the stored/canonical forms
  of one uniquely matched UI login for read-only membership checks. Access,
  ticket visibility and saved-view queries use this helper; queue mutation
  lookups stay exact. Tokens and ticket actor ownership are unchanged, and
  memberships retain one stored-login row so approvers/operators are not
  duplicated. Ambiguous UI identities fail closed; non-UI actors remain exact.
- `server/observer/integrity_service.py` scans and resolves findings only for
  its active checks; retired protocol and local-runtime sources are excluded
  from new scans and leave existing events unchanged. Browser authentication
  failures remain in the
  `UiUserAudit` trail rather than the retired agent-runtime audit stream.

Helpdesk has no agent WebSocket server, device outbox sender, tool execution
service, command-result pipeline or local agent operation fallback. `/ws_ui`
is retained solely for browser notification delivery. The legacy local
`run_tool` CLI, GUI-agent debug driver and `/ws_ui_test` page are not shipped.
This also includes the retired UIA create-ticket harness for the local agent.

## Contracts and verification

- [ENDPOINT_OPERATION_CONTRACT.md](ENDPOINT_OPERATION_CONTRACT.md) is the
  Helpdesk-facing diagnostic and cancel contract.
- `server/tests/test_helpdesk_endpoint_only_boundary.py` and
  `server/tests/test_no_legacy_endpoint_routes.py` protect the retired
  surfaces.
- `server/tests/test_endpoint_contract_lock.py` protects the consumed Endpoint
  API contract.
# Production security policy

- `shared/production_security.py`: shared dependency-free production transport,
  bind and proxy policy; called by runtime `config.validate_security_config()`.
- `scripts/validate_production_config.py`: safe deployment/systemd preflight;
  optionally reads a root-owned env file and emits key-only errors.
- `scripts/helpdesk_database_backup.py`: mandatory verified production
  pre-migration custom backup and isolated restore drill; called by
  `server/scripts/run_migrations.py`. Reuses Tech Panel backup/restore markers.
- Alembic revision `171_endpoint_tool_delivery` merges `170` and the deployed
  `167_endpoint_tool_delivery` branch. The latter owns the delivery snapshot
  column and preserves existing values when its database upgrades to head.

- Tech Panel Runtime includes a bounded Endpoint dependency signal: one typed read-only device request using a saved ticket mapping, two-second timeout, no raw DTO/credentials/identifiers in the snapshot. Configuration readiness alone is not live health; absent mapping is unknown. Dependency failure warns without changing core liveness.

## Safe Endpoint Context boundary

- `domain_ports/endpoint.py` declares the six safe Context port methods;
  `endpoint_context.py` and `endpoint_context_sections.py` own frozen bounded
  fleet/detail/collection/history/diff DTOs with tuple nesting.
- `endpoint_adapter/context_http.py` adds these operations through the verified,
  bounded HTTPS transport in `http.py`. `wire.py` exports the strict wire
  projections. Runtime code does not import Endpoint Platform.
- `integration/endpoint_contract.lock.json` pins exact published provider and
  canonical OpenAPI bytes; `test_endpoint_context_adapter.py` covers projections
  and transport. The Context case in the true cross-repository acceptance
  starts the actual pinned provider with isolated PostgreSQL.
- Boundary contract: `docs/segmentation/HELPDESK_ENDPOINT_CONTEXT_BOUNDARY.md`.

- `web_api/admin_endpoint_handlers.py` exposes authenticated safe Context fleet,
  exact detail, bounded refresh, collection, history and comparison BFF routes
  registered in `routes.py`. Existing auth/CSRF middleware remains authoritative.
- `registry/endpoint_device_overlay.py` projects only exact verified mappings,
  asset business fields and active bounded person relationships in two reads.
  `test_registry_endpoint_device_overlay.py` executes the populated projection
  against isolated PostgreSQL; route/handler checks use actual registration.

- `webapp/src/pages/admin/inventory-page.tsx` is the paginated Endpoint fleet
  with business overlay; `device-page.tsx` loads exact Endpoint UUID only.
  `features/admin/endpoint-context-api.ts` and `endpoint-context-types.ts` are
  their typed BFF client/projections; `endpoint-profile-content.tsx` renders
  safe observations. Fleet controls use the bounded page and distinguish inventory
  age from provider presence; truncated Registry relationships remain disclosed
  candidates. History exposes actual timestamps, semantic hashes and warnings.
  Fleet row status/filter/counts use ONLINE/OFFLINE only; UNKNOWN is the
  provider failure state for the page, including failed refetches. The cutover
  boundary guard also prevents retired scheduler/Agent configuration and
  inventory/presence descriptor registration from returning. Historical
  schema defaults and migration/test evidence remain inert.
  `endpoint-context-actions.tsx` owns bounded collection
  polling and baseline/inventory history/diff interaction.
- The old `features/admin/admin-workspace.tsx` and
  `device-inventory-panel.tsx` and their local telemetry client methods are
  retired. Admin Center remains in `pages/admin/index.tsx`.


Admin Device cutover retirement: local inventory/presence services and admin routes
are removed. Ticket safe context uses EndpointDeviceContext + RegistryDeviceOverlay.
Registry business asset creation uses RegistryRepo.ensure_device_asset with no
telemetry ingestion. Registry links require exact RegistryEndpointDeviceMapping.
Observer/Tech legacy timestamp, policy, scheduler and baseline signals are retired.
Historical tables remain inert. See
`docs/segmentation/ADMIN_DEVICE_INVENTORY_RETIREMENT_V1.md` for counts, ownership,
removed reader/writer matrix, retention blockers and acceptance status.

Approval Center device actions join exact RegistryEndpointDeviceMapping in the
existing bounded operation query; unmapped actions are disabled. Observer historical
error diagnosis never presents mutable local Device handshake/last-seen as current
connection guidance. PostgreSQL regressions and source boundary guards cover both.

Admin device cutover navigation: shared admin search names devices/traces, and
Tech descriptions explicitly name Endpoint. Generic Helpdesk-owned Agent wording
is absent from these current device-navigation descriptions.
# Ticket UI and profile/SLA projections

Endpoint tools: `app/services/endpoint_tool_run_service.py` admits fresh published
recipes and atomically persists six-profile batches. `endpoint_tool_reconciler.py`
resumes owned runs in short claim/commit transactions, separate from the legacy
diagnostic worker. Both runners are composed/stopped in `server.py`; the UI flag
does not interrupt active intents. See `ENDPOINT_TOOLS_WORKSPACE.md`.
`endpoint_adapter/modules_wire.py` validates closed safe results against the
saved recipe bindings; `diagnostics/endpoint_tool_evidence.py` repeats that check
before copying one selected step into immutable passport evidence.
`endpoint_adapter/modules_http.py` requests HTTPS and peripheral metadata from
Endpoint. The generated DTOs and `endpoint-tools/tool-result.tsx` preserve TLS,
HTTP status, device class and counts through the ticket result view.
The same ticket flow accepts fixed service-path destinations, resource samples,
printer queue facts and event metadata from the linked Endpoint contract.
The reconciler saves the latest matching Endpoint delivery snapshot and
exposes it in the authorized run detail and selected passport evidence.
`webapp/tests/endpoint-tools.spec.ts` covers fixture browser races, partial batches,
passport capture, degradation and390/1366/1920/2582 layouts; it is not live Agent proof.

Guided requester runtime: `web_api/request_scenario_handlers.py` registers
owner-only session start/read/answer/advance/back/finish/step-preview and
ticket-preview/submit routes in
`routes.py`. `app/repos/request_scenario_session_repo.py` owns PostgreSQL locks,
TTL, immutable version pinning, last-command replay and redacted catalog audit.
`tickets/request_scenario_runtime.py` remains the only graph evaluator;
`request_scenario_session.py` projects one safe step, and
`request_scenario_pickers.py` reads/validates scoped Registry entities.
`request_scenario_catalog.py` adds per-offering availability to the existing
Service Catalog. Requester UI uses `features/requester/scenario-session.tsx`
from `pages/requester/new-request-page.tsx`; legacy offering UI remains default.
`features/requester/catalog-search.tsx` and `catalog-categories.tsx` provide one
server-backed search plus category/entrance browsing. Category expansion performs
no command; explicit leaf selection delegates to `scenario-entrances.tsx`, which
retains owner-scoped resume selection for explicit entrances; category browsing
does not restore a remembered problem before the user chooses it. Service-name
search rows expand categories; the configured published fallback identifies an
explicit entrance. `scripts/helpdesk_catalog_service_search.py` publishes the two
additional information-system maps through canonical audited services. Ordinary
categories delegate to the existing form panel; drafts and direct links remain.
Named requester entrances use `?offering=<public-code>&entry=<public-entry>`;
Back/Forward and reload restore that explicit entrance without a default-entry
fallback. A bare offering link renders its published problem choices. Switching
from a linked service clears its entry; standalone forms use `?form=<public-key>`.
An explicit link takes precedence over a mismatched saved form draft. Catalog
browsing hides (without unmounting) the current form/session, with Escape and an
explicit close action to resume it. The selected device follows catalog navigation.
`catalog-search-results.tsx` groups hits by offering and limits each visible group
to three problems plus full-service navigation; `catalog-display.ts` removes
duplicate descriptions. `catalog-categories.tsx` retains standalone forms under
an explicit compatibility disclosure. New ordinary form choices also own URL
history/draft keys; reselecting a restored base-URL draft keeps its answers.
`service_catalog_search` prioritizes service-name matches without changing
symptom ranking; current-catalog logs record only aggregate counts/latency.
`form_pack_handlers` honors explicit template discovery config, independent of
submission authorization. `scripts/helpdesk_requester_catalog_cleanup.py` owns
the fingerprinted staging-only audited test-template unlisting;
`benchmark_requester_catalog.py` evaluates a fixed public-query corpus. See
[requester catalog](../../docs/REQUESTER_CATALOG_UNIFICATION.md).
`tickets/request_scenario_submission.py` revalidates visited pages and maps typed
facts/roles into the existing form submission, retaining a support snapshot.
`tickets/request_scenario_optional_evidence.py` supplies a copied effective
definition for the exact reviewed legacy `q_evidence` screenshot stage. Pinned
sessions keep block/field IDs and assets while the two text questions are optional;
submission derives its final form from the same effective definition. Unrelated
required fields and semantic references are unchanged. The bounded staging helper
`scripts/helpdesk_optional_screenshot_stage.py` uses canonical draft CAS,
preview/token and publication to remove that display-only stage in new versions.
It preserves incoming transition conditions/processing, rejects draft drift, and
never retargets existing sessions or rewrites immutable definitions.
`web_api/requester_handlers.py` exposes caller-transaction create/preview helpers:
the same profile/device/form checks and policy runtime serve legacy and guided
requests. Scenario submit locks the owner session, rechecks processing preview,
then completes the existing requester create ledger, ticket and session audit in
one transaction; preview rolls back its observer writes and creates no ticket.

See [ticket UI behavior](../../docs/HELPDESK_TICKET_UI.md).
`web_api/support_handlers.py` projects completed and paused SLA timers and
enriches validated requester identity with actor-scoped Registry profile contacts.
`domain_ports/registry_contracts.py` bounds the optional profile contact fields;
`registry_adapter/local.py` supplies them without profile metadata.
Frontend chat entrypoint: `webapp/src/pages/requester/ticket-chat-page.tsx`,
with mutations in `use-ticket-chat.ts`; `tickets-page.tsx` owns the list only.

The Studio purpose step (`scenario-purpose.tsx`) embeds `scenario-category-form.tsx`
using the existing category CRUD. `scenario-wizard.tsx` and the admin page guard
navigation/actions while this inline form is open and refresh the catalog after
save; the unsaved scenario definition stays in its existing editor state.

`webapp/src/features/requester/scenario-fields.tsx` renders already-projected
scenario fields in named sections without evaluating conditions. It is shared
by requester sessions, admin simulation and disabled block preview. The Studio
`scenario-field-group.tsx` assigns/renames section titles in the draft; server
scenario DTO/graph validation bound and validate `group_title` alongside `group`.

Guided Studio candidate quality gate: `.github/workflows/dev-scanner-quality.yml`
keeps its main-only job and adds a manual exact-head draft PR41 job. YAML aliases
share canonical security/coverage steps; candidate admission precedes checkout
and Sonar upload, with explicit PR parameters and no main-analysis fallback.
Synthetic admission checks live in `.github/tests/test_dev_scanner_candidate_workflow.py`.

## Independent service authoring entry

`webapp/src/pages/admin/service-create-page.tsx` serves
`/app/admin/request-template-studio/services/new`: offering draft
creation via the existing catalog API, followed by dedicated offering details.
`offering-publication.tsx` confirms canonical standalone offering publication;
scenario authoring is optional. Simulation renders safe structured issue codes
and paths from the existing admin handler without altering backend contracts.

### Independent template creation (admin UI)

- `webapp/src/pages/admin/template-create-page.tsx`: `/app/admin/forms/new`,
  own ordinary question form and existing published policy references; explicit
  canonical `POST /api/web/admin/helpdesk-model/request-templates/publish-from-form`
  confirmation with `publish_policies=false`, no shared pack rewrite.
- `scenario-offering-form.tsx`: explanation, separate-tab template creation and
  explicit template-list refresh preserving local offering draft values.


## WorkTime handoff (2026-11-05)

- `auth/worktime_authority.py`: current persisted source token, verified complete
  own requester identity and Registry/OIDC blocking checks.
- `auth/worktime_handoff.py`: fixed environment pair, S256 single-use exchange,
  hashed source-bound leases, closed AD continuation and confidential person read.
- `auth/worktime_handlers.py`: cookie-only form authorization, strict service
  payloads, bounded bodies/rates, safe errors and secret-free audit.
- Migration153: ephemeral code/lease tables and OIDC return_path. Browser entry
  `/app/worktime/connect` is public/self-gated; session flag wires WorktimeLink.
- Exact protocol/rollback: `SSO_IDENTITY.md`; no new Endpoint agent contract.

## Koordinata outbound email

- `server/mail_service/accounts.py` owns mailbox proof, local recovery and
  UI-session revocation. `server/web_api/mail_handlers.py` exposes
  `/api/web/profile/mail` and the public POST routes under `/api/web/session/mail/`.
- `server/mail_service/registration.py` issues short-lived codes and binds
  confirmed addresses in the requester signup transaction. Migration 169 stores
  code attempts, independently of the already deployed recovery links.
  `webapp/src/features/auth/registration-wizard.tsx` shows request acceptance
  while SMTP delivery can still be pending and offers a new code after a minute.
- `server/mail_service/ticket_events.py` enqueues requester-only create, public
  status and public support reply mail in the originating transaction. The SMTP
  worker owns delivery and retry independently of bell, Web Push and VK Teams.
- The login page handles mailed links and keeps the existing administrator
  request. The requester profile owns the verified address and email opt-in.
  `server/web_api/session_handlers.py` can require a separate ticket-email
  acknowledgment before issuing a local requester password session. It updates
  notifications only for an already confirmed, unblocked address.
  See [SMTP configuration and delivery](../../docs/KOORDINATA_SMTP.md).

## Browser notifications

- `tickets/browser_notifications.py` projects safe bell/browser messages and
  creates notifications from deduplicated chat/status events in the event transaction.
- `tickets/notification_scope.py` applies current ticket read scope in SQL before
  notification pagination/counting, including membership aliases/unified queues.
- `app/repos/web_push_repo.py`, `app/db/web_push_models.py` and migration `156`
  own actor/browser subscriptions and transactional push deliveries.
- `tickets/web_push.py` validates provider endpoints and signs payload-free VAPID
  wakeups; `app/services/web_push_dispatcher.py` owns bounded delivery/retry and
  startup/cleanup through `server.py`.
- `web_api/push_handlers.py` exposes `/api/web/notifications/push/*`; the
  notification-only worker is served at `/helpdesk-notifications-sw.js`.
- `webapp/src/features/notifications/` owns the shared bell and opt-in controls;
  `webapp/public/helpdesk-notifications-sw.js` owns closed-tab browser handling.
- `POST /api/web/notifications/read_ticket` marks only the authenticated actor's
  currently visible ticket events; `expected_actor_id` rejects stale-account tabs.
  The bell requests unread-only rows, retaining database history after reads.
- `use-active-chat-notifications.ts` checks loaded conversation markers, focus,
  visibility and modal coverage; bounded worker probes confirm active chat before
  consuming an event without a popup. `notification-introduction.tsx` provides
  dismissible per-actor/browser help and explicit opt-in without automatic permission.
- Activation, API, privacy and acceptance boundaries: `docs/BROWSER_NOTIFICATIONS.md`.

## Requester funnel metrics

`web_api/catalog_funnel_contract.py` owns the dependency-free event allowlist.
`web_api/catalog_funnel_handlers.py` accepts bounded authenticated UX events at
`POST /api/web/requester/catalog-events`; `features/requester/catalog-funnel.tsx`
owns one anonymous flow across form/entrance remounts. The journal contains no
queries, answers or actor references. `scripts/catalog_funnel_report.py` reports
deduplicated, best-effort funnel metrics; see [metrics](../../docs/REQUESTER_CATALOG_METRICS.md).

Studio authoring metadata: PendingCatalogEntrance/ScenarioEditorLayout in request_scenario DTO and exported JSONSchema retain pending entry key/title/position. validate_scenario blocks unconnected entries, duplicates and combined64 limit before publication/runtime; admin AuthorPreviewRuntime ignores only safe unconnected-entry issues. Empty pending metadata omitted for old wire shape. No DB migration or requester authority change.

Studio publication workbench: `scenario-wizard` keeps the canvas mounted while full-width `scenario-publication` renders authoritative checks, branch outcomes, diff and confirmation; visibility invalidates preview. `scenario-catalog-visibility` calls admin-only POST `/api/web/admin/request-studio/scenarios/{identifier}/catalog-visibility` with strict expected_visibility and visibility; RequestScenarioRepo delegates to row-locked audited ServiceCatalogRepo comparison/update, leaving draft/version/lifecycle unchanged. Hidden offerings can be checked/published through server-only preview allowance without weakening requester gates. Configured unified queue mode/common code are exposed in scenario catalogue and applied only to new service routes/default queue; historical queue rows/references remain intact. Route/SLA attachments own scoped ScenarioMapProcessing editors; Start separates catalogue availability, ticket visibility and other service policies.

Studio publication guidance: schema4 blank map route/SLA selections independently inherit canonical service policies; explicit last path/terminal selections remain authoritative and schema3 defaults remain required. request_scenario_publication.py reports actual path queue/SLA blockers without derivative unreachable errors; request_scenario_processing.py, request_scenario_submission.py and helpdesk_policy_runtime.py preserve per-kind inheritance; service_catalog_preview.py/create_flow.py reject missing effective deadlines before side effects. Map selection result members may be null; scenario-publication-settings.tsx owns service rules/fallbacks and scenario-publication-definitions.tsx retains scoped legacy/unbound direction/profile editing and scenario-publication-guidance.ts explains repairs. Movable editor owns its frame/hit area; no empty map popover. See docs/UNIFIED_SERVICE_SCENARIOS.md. No new routes, migrations or definition rewrite.


## Unified support ticket (2026-11-09)

The ordinary ticket composes the retained inspector directly in `SimpleSupportTicket`.
`selectRightTab` and the selected inspector tab expose full tools/SLA/passport content
without replacing the conversation. The inspector has one navigation row.
`ticket-request-context.tsx` owns the submitted service title, form answers,
description and public result; `ticket-requester-context.tsx` uses the actor-scoped
profile/account projection. `TicketDeviceAgentPanel` merges provider inventory
and ticket agent presence/version, distinguishing unmapped/unavailable/no-device states.
Compact next-action and collapsible queue retain persisted widths, SLA-risk filtering,
visibility markers and access to saved views/bulk queue actions. Extra ticket actions
reuse existing authorized mutations. Quality labels reuse the Russian quality dictionary;
problem-read failures remain distinct from empty links. SLA history has a separate
filtered history read and displays only SLA/OLA event types. No new API, migration,
dependency or change to Endpoint contracts. See `docs/UNIFIED_TICKET_2026_11_09.md`.

Studio entry-first editor: scenario-map-canvas.tsx renders catalogue entrances as root cards without the metadata Start node or incoming entrance edges; existing implicit/named entry wire semantics remain unchanged. Incoming links to actual navigation blocks render directly, ordinary transition cards remain. scenario-wizard.tsx opens new-service metadata on publication (including before detail/save); publication service settings own former Start fields and validation destinations. Workbench library/context menus create independent pending entrances; toolbar groups rare actions under Ещё. No route, runtime, schema or migration change; see docs/UNIFIED_SERVICE_SCENARIOS.md.

Support queue actions: `/app/tickets?view=actions` embeds `pages/support/command-center-page.tsx` through `SimpleSupportQueue`; `/app/support/advanced` redirects there. Existing command-center read APIs and ticket/approval mutations are unchanged. See `docs/SUPPORT_QUEUE_ACTIONS.md`.


## Automatic ordered service readiness (2026-11-09)

`scenario-publication.tsx` presents five numbered requirements and checks the saved
revision automatically, debounced250ms. Wizard retains the assessment across map
navigation and lazily renders service/processing settings. Actor/revision/dirty/
permission/visibility changes clear readiness and confirmation. Blocked assessments
refresh every30s and on focus/online/resume; valid confirmation refreshes on expiry.
Highlight-only navigation does not call the preview endpoint. Canonical publish-preview
still owns assessment and persisted one-use token issuance; final publish retains
explicit confirmation and server source/revision revalidation. Failed autosave has an
explicit retry in the editor; normal editing has no floating create/manual-save bar.
Issue grouping/focus reuse `scenario-publication-checks` and issue navigation; optional
v4 fallback definitions are collapsed after the ordinary processing controls.
See `docs/STUDIO_READINESS_STAGING_ACCEPTANCE_2026_11_09.md`. No new API or migration.

Support layout modes: `SupportQueueModes` and `TicketListPage` retain the selected ticket/composer in full queue mode and defer read receipts while conversation is hidden. Support `AppSidebar` previews on hover/focus with account/workspace-scoped pin; SLA/OLA inspector grids use their own width. No API/DB changes. See `docs/SUPPORT_LAYOUT_MODES.md`.

Support queue mini: `SimpleSupportQueue` provides five colored status filters, two compact header controls and96px number/status/SLA miniatures; ticket entry and successful start collapse the simple queue. See `docs/SUPPORT_QUEUE_MINI.md`. No API/schema change.

Support queue preview: ticket navigation preserves adjacent/mini mode, and only successful work-start/claim automatically collapses. Direct previews begin expanded; full-list selection opens adjacent.144px miniatures add subject previews, sticky controls, unread/active cues. Supersedes the earlier ticket-entry-collapse rule; see `docs/SUPPORT_QUEUE_PREVIEW.md`. No API/schema change.

Support queue rows: simple queue rows open the detailed ticket without starting work; action column/topmode selector removed, mobile controls remain in ticket actions. OLA remains a policy reference, not a visual scenario block. See `docs/SUPPORT_QUEUE_ROW_OPEN.md`. No API/schema change.


## Personal and service settings (2026-11-10)

`/app/settings` renders personal notifications and existing browser workspace preferences without requesting the service-settings payload. `/app/admin/settings` renders URL-addressable service sections; admin workspace and existing server permission checks remain authoritative. `webapp/src/pages/settings/` separates page orchestration, draft state, mutations, bounded editors and form/workflow mapping. Draft groups survive background cache updates and sibling saves; navigation and refresh guard unsaved work. Explicit create selections never fall back to an existing object. Technical alerts consume the provider summary/details/link DTO. Missing duration/matrix rows remain unset. No API routes, database schema or Endpoint contract changed. See `docs/SETTINGS_REFACTOR_2026_11_10.md`.

Studio OLA blocks: `tickets/request_scenario_ola.py` composes server-owned retained-path OLA targets into the existing lifecycle; v4 attachment/terminal DTO, validation, fragments and preview/create boundaries preserve old definitions. `scripts/configure_helpdesk_staging_ola.py` enables only staging with exact-release/environment guards. See `docs/STUDIO_OLA_BLOCKS.md`.

Support OLA completion: `web_api/support_handlers.py::_build_support_sla_ola_payload` projects `ola_ack_at` and `ola_processing_at` through the shared timer projection so stopped clocks remain completed after their deadlines. Regression coverage: `tests/test_support_ola_timer_completion.py`. No route, schema or authorization change.

Studio processing deadlines: the v4 `SlaAttachment` accepts optional internal `ola_targets`/`ola_policy_ref`, omitted when inherited. `request_scenario_ola.py` replays combined and legacy internal assignments; validation/reference checks and typed fragment mappings preserve authority. The map library offers one Russian «Сроки обработки» editor for independent employee/internal sections. Old schemas and separate OLA blocks remain readable. See `docs/STUDIO_PROCESSING_DEADLINES.md`; no migration or Endpoint contract change.

## Catalog guidance

Request Studio definitions store catalog_areas, catalog_symptoms and the guide
entrance key. The entry may override either facet. request_scenario_catalog.py
projects classifications and the two public questions from the published
version. service_catalog_search.py intersects area and symptom with the
optional q on the same requester catalog route. The Studio list exposes the
designated editor shortcut independently of pagination. The requester keeps
guide prefills in navigation state until ordinary form validation and
submission. scripts/helpdesk_catalog_guidance.py prepares and publishes the
initial classified versions through Studio. See
[requester catalog](../../docs/REQUESTER_CATALOG_UNIFICATION.md).

## Koordinata inbound email

- [2026-12-08 implementation plan](../../docs/superpowers/plans/2026-12-08-helpdesk-email-intake.md)
  and [mail configuration and acceptance](../../docs/KOORDINATA_SMTP.md#входящие-заявки).
- `mail_service/inbound_transport.py` and `inbound_parser.py` read a verified
  TLS IMAP connection, normalize MIME and evaluate a configured trusted
  gateway. `RFC822.SIZE` is an advisory prefilter. Full `BODY.PEEK[]` responses
  are checked against the UID, declared literal size and actual byte limits.
  `inbound_worker.py` checkpoints only durably handled UIDs.
- `mail_service/intake.py` stores a bounded message and its ticket side
  effects in one database transaction. Message receipts deduplicate delivery
  and match threads within the same mailbox and authenticated participant.
  `inbound_outbound.py` reuses the SMTP outbox for confirmation and public
  operator replies after contact mapping. Mail-specific pending rows are
  independent of the legacy worker's claim state.
- `scripts/configure_helpdesk_mail_intake.py` provisions a root-owned inbox
  profile for the selected Helpdesk service and supports disabling intake.
- `web_api/mail_intake_handlers.py` exposes admin integration status and
  contacts plus scoped ticket contact mapping and Registry search. A durable
  audit records mapping and organization membership changes.
- `web_api/support_handlers.py` projects `source` and `requires_triage`.
  `/api/web/support/queue?source=email&requires_triage=true` filters before
  the queue limit. `mail_classification_handlers.py` owns browser GET/PUT
  `/api/web/support/tickets/{ticket_id}/mail-classification`. It validates
  the published catalog, persists reporting and routing decisions and clears
  triage. The initial classification can route an unassigned new/queued
  ticket in partitioned mode while preserving SLA times.
- `mail_service/inbound_identity.py` serializes contact creation and current
  mailbox proof. Requester ticket access uses the retained account identity
  and verified address for personal tickets, or explicit organization contact
  membership for shared tickets. Ticket-bound attachments use the requester
  visibility boundary.
