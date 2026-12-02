# Guided Request Studio scenario domain

The existing Service Catalog service/offering, RequestTemplate/FormSchema and
policy runtime remain authoritative. Categories are navigation over that catalog.
Scenario execution and publication are separate from saving a draft.

## Contracts (schema versions 1, 2 and 3)

Studio v3 extends schema 1 additively. `entry_points` holds up to 64 stable
catalog items (`key`, title/description, optional category, up to 20 search
synonyms, visibility/enabled, `target_block_id`, `reported_symptom`). The legacy
`entry_block_id` remains the default. `editor_layout.positions` stores up to
257 bounded finite `{x,y}` coordinates independently of executable transitions.
Graph and entrances publish together in the existing immutable definition JSONB;
Entrances required no new migration. Migration149 added version2; migration150
adds version3 without rewriting stored rows or changing historical session pins.

Version3 introduces bounded map-owned `processing` dictionaries (up to64 profiles
and directions), explicit `defaults.route/sla_profile`, and the declared
`last_matching_branch` assignment mode. Each SLA profile has positive integer
`first_response_minutes`/`resolution_minutes` up to525600, calendar/business time
and a business calendar reference when applicable. Directions reference active
queue codes; transition `processing` may choose direction/profile and an optional
`approval_required` boolean. Requester answer DTOs carry none of these authorities.
Composite conditions keep the canonical evaluator, explicit overlap priorities and
fallback. Processing follows revalidated retained history, records source/replacements
and adapts to TicketRoutingService/TicketSlaService and canonical approvals in both
simulation and actual create. All configured queue/calendar references are checked
before publication, including unused ones; immutable snapshots retain the settings.
Priority remains an independent existing server policy. V1/v2 registries stay active.
See [the administrator guide](../../docs/UNIFIED_SERVICE_SCENARIOS.md) and its v3 YAML example.

Session start and admin simulation accept optional `entry_point_key`, never a
caller-supplied target/version. The server resolves requester entrances only from
the active published version and rechecks Service/Offering and category ancestry.
Requester offerings expose safe `catalog_items` from this version. Session
`results._entry_point` pins the selected snapshot and survives Back; resumable
sessions are scoped by owner, version and entrance. Submission `reported_context`
is separate from answers/facts and supplies no diagnostic or policy authority.

Validation covers every configured entrance, including hidden/disabled entries:
union reachability, no cycles, positive resolution on every finish route, and
canonical processing readiness for specialized submission routes. All entrances
share the existing 512-terminal coverage cap; exceeding limits fails closed.
New versions do not retarget existing sessions. Saving remains distinct from
publication, whose authorization, bound confirmation token and audit are retained.

The reviewed legacy v3 `q_evidence` stage (two fixed screenshot-comment textareas,
no mappings/conditions/effects, one unconditional transition to `submit`) has a
bounded compatibility rule in `request_scenario_optional_evidence.py`. Runtime
copies make its questions optional and final submission derives the form schema
from this same effective definition. Existing session IDs, immutable version pins,
history and uploaded assets are retained; normal attachment pruning and claim-once
submission remain authoritative. Similar stages with different business semantics
or references are never relaxed.

For new requests, `scripts/helpdesk_optional_screenshot_stage.py` prepares new
versions without that stage, redirects only incoming edge targets and removes only
its editor coordinate. All conditions, processing/SLA choices and other layout
coordinates remain. The staging-only admin callable requires a fresh full-input
fingerprint and unchanged drafts matching their active version, then uses canonical
draft revision CAS, readiness preview, bound confirmation token and audited publish
in one transaction for the complete batch. A failure rolls back the batch; repeated
apply with a fresh plan is a no-op. It does not modify old version definitions,
user sessions, answers or assets. Optional attachments remain available at ordinary
text questions; no screenshot or explanation of its absence is required.

Admin simulation may test the complete reachable portion of a selected entrance
when unrelated draft errors exist. It keeps every outgoing edge and condition,
requires unambiguous reachable IDs and runs the unchanged strict graph validator;
missing targets, cycles and references to omitted fields still reject simulation.
`simulation_scope` discloses the limitation, excluded blocks and full-draft issues.
Publication and requester sessions never use this temporary projection.

`web_api/dto/request_scenario.py` defines bounded, strict Pydantic inputs;
`webapp/src/features/request-template-studio/scenario-contract.ts` mirrors the
typed block and condition unions. Legacy Studio DTOs remain separate.

Blocks: form_page, instruction, decision, resolution_check, diagnostic, review,
submit_ticket and finish. Conditions accept only answers and the current block
result, with typed comparisons, membership, existence, AND/OR and NOT. No
expression evaluator, arbitrary context, actor/role/queue/SLA input or operational
dispatch is permitted. Definition limits are 1 MiB, 256 blocks, bounded nesting
and item count; session answer input is limited to 64 KiB. Graph semantics and
answer validation must be enforced by the canonical runtime before execution.
The standard JSON projection of a `current_result` condition has `field: null`;
the TS wire type accepts null or omission and rejects a non-null field key.

Draft definitions may have no blocks or entry point. Executable definitions
require both. All 17 supported legacy field kinds are represented. Attachment
fields are rejected; diagnostic execution mode is only `unavailable`.

## Persistence and upgrade boundary

Migration 147 follows actual head 146 and adds five tables:

- `request_studio_categories`: service-scoped tree with sibling/root slug
  uniqueness, composite parent/service FK, cycle and depth (16) guards.
- `request_studio_scenarios`: canonical service/offering binding and optional
  category, disabled by default, with a same-scenario published-version FK.
- `request_studio_scenario_versions`: immutable definition/hash/source snapshot,
  monotonic lifecycle published → retired/revoked, unique version number and at
  most one published version per offering.
- `request_studio_drafts`: independent definition, positive optimistic revision,
  optional same-scenario base version.
- `request_studio_sessions`: owner/version pinning, positive revision, expiry
  after creation, answers/history/results and optional canonical ticket link.

SQL guards reject version mutation/deletion/reactivation and session identity,
owner or version changes. Category mutations serialize per service and account
for descendant depth when reparenting. Application APIs must add RBAC, visibility,
revision compare-and-swap, publication transactions and audit atomically. These
constraints alone do not constitute requester authorization or publish readiness.
Use the existing `helpdesk_service_catalog_audit` object_type/object_code audit
store for category/scenario actions; do not create another catalog audit engine.

No existing ticket, form, catalog or policy row is rewritten. Four configuration
tables are persistent test fixtures; sessions are ephemeral and included in full
and web-support cleanup. ORM metadata is registered through `app.db.models`.

Rollback is limited to 147 → 146 after stopping scenario use and preserving any
needed scenario/session records: it removes the five new tables and guards and
retains legacy data. Never cross forward-only revisions 144/143. Re-upgrade to
147 recreates empty scenario tables. Rollback is a release procedure, not a
requester operation; it is validated only on a harness-owned private database.

P1 introduces contracts and storage; P2 adds the pure graph runtime. HTTP runtime,
publication and UI remain gated by P3–P10. No production deployment or live publication is
authorized by this implementation.

## Canonical graph semantics (P2)

Draft definition `publish_offering` is a strict boolean, default false. An admin
may explicitly include its bound public draft offering in scenario publication.
Preview preserves draft status and shows the offering promotion in the same diff;
canonical Service Catalog validation and scenario readiness must both pass.
Only an already published/public parent service is eligible. Private, retired or
invalid catalog objects never receive a confirmation token. Public requester
payloads cannot enable internal candidate simulation.

Publication revalidates source-bound confirmation under a write-compatible
source lock, promotes the offering through `ServiceCatalogRepo`, then writes the
immutable scenario version with the promoted offering snapshot, token consumption
and audits in the same transaction. Any failure rolls all of them back. An
already published offering is not modified by this flag. No new table or API is
introduced; inline offering creation uses the existing catalog draft API.

`tickets/request_scenario_validation.py` rejects duplicate/unknown identifiers,
unreachable blocks, graph/field dependency cycles, unsupported capabilities,
unsafe authority fact keys and incompatible condition/role types. Dependency
checking is iterative across long multi-page chains. Raw HTML and executable
Markdown links are rejected for instructions; the UI must also render safely.

Conditions are typed: boolean differs from number; missing values do not match
comparisons (including neq); membership on multi-select matches any selected item.
Numeric ordering/input/bounds accept finite numbers with absolute value at most
9007199254740991. Both integers and floats share this wire/conversion safety bound.
There is no string-to-number coercion at this boundary. Existing canonical codecs
and constraints normalize valid field values.

Branches execute in ascending explicit priority, then use the final unconditional
fallback. Overlapping conditions require distinct priorities; multi-select branches
may overlap even when their expected choice sets are disjoint. A resolution check
may omit fallback only when result-only conditions cover yes/no/unknown. Conditions
depending on answers cannot prove coverage using an empty answer set. Finish needs
an explicit positive resolution check on every reachable path; acknowledging an
instruction does not establish success.

The pure runtime copies its definition/state and bounds automatic traversal.
Diagnostics yield unavailable/pre_ticket_contract_unavailable with no network
operation. Visible required answers are validated; hidden values are pruned.
Back retains earlier/target-page answers and removes subsequent history, answers
and derived results. Revision/current-block checks reject stale input. Ticket
creation, authorization, immutable version pinning and persistent compare-and-swap
are caller responsibilities in later stages. This engine cannot create tickets,
execute policies or dispatch Endpoint operations.

## Admin API (P3)

New routes are under `/api/web/admin/request-studio`; existing capabilities,
validate-draft, publish-preview and publish endpoints keep their legacy contracts.
All new success responses are `{status: "success", data: ...}`; failures include
a stable error_code without raw failed payloads or database exception parameters.

| Method/path | Access | Behavior |
| --- | --- | --- |
| GET `/catalog` | admin, auditor | Categories, existing services/offerings, scenario summaries and legacy form-only offerings; q/status/category_id/offset/limit |
| POST `/categories` | admin | Create category from service_code/parent_id/slug/title/description/sort_order/visibility/lifecycle_status |
| PUT `/categories/{identifier}` | admin | Full category update with expected revision |
| DELETE `/categories/{identifier}?revision=N` | admin | Archive empty category; preserves referenced rows |
| POST `/scenarios` | admin | `{definition}` creates disabled scenario and draft revision 1 |
| GET `/scenarios/{identifier}` | admin, auditor | Scenario metadata and editable draft |
| PUT `/scenarios/{identifier}/draft` | admin | `{definition, revision}` saves by optimistic revision |
| POST `/scenarios/{identifier}/archive` | admin | `{revision}` archives/disables without mutating immutable versions |
| GET `/scenarios/{identifier}/versions` | admin, auditor | Immutable version history, newest first |
| POST `/scenarios/{identifier}/simulate` | admin, auditor | `{revision, steps}` executes canonical pure graph from its initial state |

Catalog query defaults are status=all, offset=0, limit=100 (maximum 500). Unknown
parameters, invalid status, negative offsets and oversized limits return 400.
The optional UUID category_id selects its entire descendant subtree before
pagination. `form_only` selects offerings without a non-archived scenario.
The response's scenarios and legacy_offerings share the same total/page limit;
existing offerings stay visible without duplicating a bound non-archived scenario.
Legacy offerings have no scenario category and appear at the catalog root.
The errors filter includes an invalid new draft even when an older version is
published; the draft filter includes all unpublished scenarios, including invalid
drafts. Archived scenarios have their own filter.
Category entries report effective_visibility as the intersection of the service
and all ancestor/category restrictions; setting a category public cannot widen a
restricted service. Existing offering visibility remains authoritative as well.

Draft save can preserve an incomplete graph; simulation/publication require a
valid executable graph. Scenario key, service and offering remain immutable;
template binding must match the existing offering and a real RequestTemplate.
To copy a scenario, create a new scenario_key with the same offering or another
verified offering/template binding. No Service/Offering/Template row is created
or rewritten. Published-version creation, rollback-as-new-version and enablement
use the separate P8 confirmation/publication protocol; no generic version mutation
or enable flag is accepted in these draft APIs.

Mutations return 409 for stale revision/duplicates/non-empty category/archive
conflicts, 404 for missing records, and 400 for unsafe bindings/tree constraints.
Category service is immutable. Tree changes and scenario moves/archive serialize
with the SQL service advisory lock; locked draft reads refresh the identity map
before checking revision. Audit actor comes only from AuthContext. Draft audit
records contain metadata/revision/definition hash rather than full answers or
arbitrary content. A failed audit rolls back the configuration write. Simulation
does not update drafts, sessions, tickets, policies or Endpoint state. Bodies are
limited to 1 MiB before parsing, and simulation is limited to 256 steps.

## Diagnostic and attachment boundary (P9)

Only the admin/auditor simulator accepts optional `diagnostic_outcomes`, mapping
existing diagnostic block IDs to `unavailable`, `denied`, `timeout` or
`capability_absent`. Other statuses and non-diagnostic/unknown IDs return 400.
Simulated results carry `simulated=true`, `operation_created=false`, a simulated
reason and configured `consent_required` metadata. This metadata grants no
consent or device authority. Requester commands reject outcome/consent injection;
their diagnostics remain unavailable with the normal safe fallback.

Readiness checks all four failure outcomes through the same evaluator, including
explicit outcome-dependent branches. Diagnostic outcome combinations and combined
answer variants are limited to 512; excessive coverage blocks publication.
Graph-only number conditions partition the valid range at comparison literals
and sample each representable open interval and boundary. Text/textarea equality,
membership and presence conditions cover literals, another valid nonempty value,
explicit unknown and omitted optional input separately. Arbitrary unbounded
numeric/text policy inputs still block publication with `coverage_unproven`.
Multi-select graph predicates enumerate subsets; policy inputs enumerate ordered
subsets because canonical policies can compare stringified lists. The same
coverage bound applies before materialization. Ordinary representative values
respect numeric/text bounds and URL syntax. All variants use canonical runtime
normalization, required/visibility checks and hidden-answer pruning.
There is no pre-ticket network dispatch, operation or success outcome. The existing
capability allowlist and required diagnostic fallback remain authoritative.

Supplementary files are supported on `text`/`textarea` answers and author
instructions/help. The standalone `file` answer type remains unsupported; scalar
answer validation, conditions and policy input are unchanged. `ScenarioField`
adds `help_attachments`; `InstructionContent` adds `attachments`. Each collection
has at most10 canonical asset descriptors (`asset_id,name,mime_type,size_bytes,url`).

Schema155 introduces `request_studio_assets`, separately scoped to an author
scenario or an owned requester session/field. Existing Artifact device-or-ticket
invariants remain intact. Admin upload is under
`POST /api/web/admin/request-studio/scenarios/{identifier}/attachments`.
Requester upload/remove use
`POST /api/web/requester/request-scenarios/sessions/{identifier}/attachments`
and `DELETE` with an additional `/{asset_id}`. Upload multipart includes file,
field_key,expected_block_id,revision and optional JSON draft answers for dynamic
visibility. Removal JSON carries current block/revision. Upload/remove do not
advance the wizard/revision or create a ticket. Projected fields/review rows
carry server-owned `answer_attachments`; these are separate from scalar answers.

Authenticated `GET /api/web/request-scenario-assets/{asset_id}/download` checks
draft-admin, available published/pinned material or current owner-session access.
Published material uses the published version's category ancestry. Material
from a pinned session uses the category and entry access checks of that session.
Only raster files are previewed; other formats download with nosniff. Existing
per-file200MiB limit applies. Save/publication revalidate canonical material refs
against the scenario; foreign/forged refs fail. Back and final submission prune
nonretained/hidden field files. Explicit final submission creates canonical
ticket Artifacts, initial message refs and per-field context atomically, once.

Existing «Создать копию» sends optional request-only `copy_source_id` to the
service-create endpoint. Only canonical materials referenced by that source's
saved draft/nonrevoked versions can be copied. New scenario-owned asset rows
share immutable blobs and receive fresh IDs/URLs. `asset_rebindings` maps source
IDs to canonical new descriptors; the editor merges them without overwriting
concurrent text edits. Retries compare document placement/content and blob
signatures rather than generated IDs, preserving repeated-reference structure.
Generic cross-scenario save/import remains rejected.

`server/scripts/cleanup_request_scenario_assets.py --limit 100` is dry-run by
default; requires an explicit DATABASE_URL. It bounds expired unsubmitted session
cleanup, locks candidate ownership rows and keeps author/version/ticket files.
Only confirmed committed removal may unlink files; uncertain outcomes retain
blobs for reconciliation. Referenced ticket lifecycle/purge remains canonical.

## Selected processing policies (P10 acceptance work)

`process_binding.policy_refs` optionally maps priority/routing/sla/ola/approval/
notification/closure/visibility to canonical published policy codes. Empty keys
inherit the existing catalog/template configuration. Admin save validates active
published references; readiness repeats validation against its locked source
snapshot. Unavailable references block publication and actual creation. Explicit
SLA selection requires effective deadlines even if the template permits no SLA;
legacy SLA references must point to active rows.

Server-loaded version references enter the trusted scenario submission snapshot;
requester commands cannot supply or override them. `request_scenario_processing`
resolves them through the existing registry after its inherited overlay, on the
same dry-run and actual creation paths. Config, sources and refs are stored in
the canonical template context; lifecycle actions keep using the existing policy
resolver. These are references to current published policies, not a new policy
engine or frozen policy-version contract. No template/catalog row is rewritten.

The simulator additionally projects normalized facts, canonical priority reason,
SLA/OLA, closure requirements and configured notification groups/channels. Group
rules are not delivery receipts; provider availability and actual recipients
remain runtime concerns. No notification provider is called. Requester-safe
preview continues to return only its existing public projection.

The catalog-first React wizard and editing behavior are documented in
[`GUIDED_REQUEST_STUDIO_ADMIN.md`](../../docs/GUIDED_REQUEST_STUDIO_ADMIN.md).

Named sections add optional `ScenarioField.group_title` (1–300 chars) beside the
existing stable `group`. Validation rejects a title without a group, blank titles,
and conflicting titles within a page's group. Old definitions without titles
remain valid. The existing safe projection includes only the current visible
fields and their group/title; conditions still run on the server. This adds no
migration or endpoint and preserves field keys, typed answers and policy facts.

An instruction may offer a support escape through an explicit transition with
`source=current_result`, `op=eq`, `value=request_ticket` targeting a `review`
block. The server's priority-ordered selected transition must be that edge;
fallback, broad comparisons and a higher-priority branch cannot grant permission.
The safe current-step projection exposes only `can_request_ticket`. The action
does not record acknowledgment and does not submit a ticket. Readiness includes
this route, and preview/submission retain canonical mandatory facts, authorization,
routing and policy checks. Other block kinds reject this result. Existing graphs
without the explicit edge retain the acknowledgment flow. No migration or route
is added; the typed instruction result extends the existing advance contract.

## Strict publication runtime setup

Before a staging or production operator opens publication preview, provision
`REQUEST_STUDIO_CONFIRMATION_SECRET` through the approved secret channel into
the protected runtime environment. Use a strong random value, shared across
server processes. In pilot/prod with insecure defaults disabled, an absent
value makes confirmation issuance fail; Health=ok alone does not prove this
prerequisite. Do not depend on the development fallback, print the value, or
include it in evidence or Git. Rotation invalidates outstanding confirmations;
preserve an existing value during routine release deployment.

Back up the protected configuration before an approved change, preserve its
owner/mode, validate the resulting production configuration and use the reviewed
service lifecycle script to load it. Then request a fresh source-bound publication
preview for an owned draft. Record only readiness issues, outcome count and
whether confirmation was issued, never its token. Keep the scenario disabled
until exact-candidate CI and the required installed pilot checks allow enablement.
Deployment and production enablement remain separate approvals.

Publication resolves every branch's routing ID against active queues in the
locked source snapshot. A nonempty ID/code does not establish availability;
missing or inactive targets produce `routing_unavailable` without confirmation.
For a published scenario, canonical requester preview refreshes the current
queue and takes a PostgreSQL share lock. An unavailable target returns a safe
blocker; the submit handler repeats preview and refuses creation. Canonical
creation also checks its actual routed queue before SLA/OLA, approvals and
playbooks, covering a policy change between preview and create. A trusted
scenario-only parameter enables this check; requester JSON cannot enable or
disable it. `ScenarioQueueUnavailable` rolls back the ticket and create ledger
with `409 PROCESSING_UNAVAILABLE`. The locks are held through that submit
transaction and preview rolls them back. Ordinary legacy
Service Catalog preview retains its existing behavior. No queue IDs or internal
routing details are exposed to the requester.
