# 2026-12-06 — Workstation diagnostics acceptance

- Goal: verify and complete Windows and ALT diagnostics from the confirmed
  device in a ticket. Keep the existing six-profile collection and the exact
  published recipes used by the production catalog.
- Source baselines: Endpoint `ef8ffe6955`, Helpdesk `418a1ee17`; the frozen
  consumer schemas are checked against the accepted Endpoint OpenAPI.
- Development: distinguish an incomplete process scan from a confirmed
  absence. Read Windows process identities from the native snapshot and
  collect metrics for matches only. Reuse ticket-scoped runs for independent
  recipes and show Gateway and user-session observations in the ticket.
- Verification: run the agent and Gateway regressions, generated-contract
  checks, PostgreSQL replay and partial-result checks, browser tests, and
  DEV-SCANNER. Retain the six production recipe receipts and the Windows and
  ALT offline preflight receipts as evidence for those exact artifacts.
- Live evidence: the confirmed Windows device in synthetic ticket `T-000007`
  offered the six diagnostic recipes and both application-search recipes.
  The process and software operations reached the agent. A repeated process
  request returned the same Helpdesk run and Endpoint operation. The installed
  process probe could not confirm absence because one process name was
  unreadable, which the new Windows source-path regression covers.
- Release: qualify new installed-agent artifacts and rerun the scenarios on
  both platforms. Record delivery, data freshness, evidence attachment,
  rollback or cleanup, and the remaining acceptance gaps before promotion.

# 2026-12-03 — Helpdesk administration and management

- The admin homepage shows host measurements and dependency state. Support
  administration contains users, registration invitations and registries.
  Services contains Studio, capabilities and scenarios. Settings contains
  service settings, Tech Panel, the Observer journal and integrations.
- Active device associations open from the person's card, with an Endpoint
  Console link for the fleet. Old standalone URLs lead to the users workspace.
- The Observer journal and the Server Debug MCP read projected traces using
  shared filters. The ordinary ticket workspace skips the diagnostic
  projection. Production release `4769fe43` had a healthy projector and recently
  persisted traces on 3 December. The connected Codex MCP used a separate
  database. Target selection and reload are documented in
  [MCP_SERVER_DEBUG.md](docs/MCP_SERVER_DEBUG.md).
- The management role has read-only visible ticket progress and reports, and
  can create a service draft. Migration `170` follows SMTP migration `169`.
  Unavailable report data returns HTTP 503 with `REPORTS_UNAVAILABLE`.
- Workspace verification and the web build passed. The focused run passed 142
  server/MCP and 278 frontend tests. Fifteen Playwright scenarios passed on
  the isolated browser fixture, including responsive admin and management
  flows. The Observer smoke used stdio to query a seeded trace and span after
  upgrading an isolated PostgreSQL database from `169` to `170`.
- DEV-SCANNER was occupied during the SonarQube attempts. This candidate
  requires the reviewed release procedure for deployment.

# 2026-12-02 — Координата admin and staging recovery

- Restored the existing Helpdesk staging service after its post-validation stop.
- Extended the Координата visual identity to the admin landing page and navigation.
- Workspace verification, the production build, 42 frontend tests and four Chromium
  checks passed. Browser checks cover keyboard navigation and 1366, 1920 and 390 px.

# 2026-11-30 Helpdesk and VK Teams

Goal: sign in to Helpdesk from its VK Teams login button, administer bot
activity, and file and manage requester tickets in the bot.

Scope: persistent account links, login proofs, bot state, activity and
delivery; requester scenarios from all supported Studio schema versions;
existing tickets, requester comments and notifications; admin dashboard.

Decisions: use the work account from an authenticated private Bot API event.
The bot sends the one-use proof back to that private chat. Helpdesk binds or
signs in only after server-side validation and explicit browser confirmation.
Existing corporate authentication requirements govern privileged and SSO-only
accounts. Scenario sessions, validation, submission and visibility use the
same services as the requester web app. Storage and logs exclude raw secrets.

Current state: staging and production reported release `003590ff` at the
initial check. Local implementation includes database migrations 162–166,
browser and profile entry points, the poller, canonical Studio submission,
existing requester tickets/replies, notification outbox and admin dashboard.
Preserve unrelated local edits. Use `Sosn_help_bot` (`1011946761`) for live
acceptance.

Requester conversation: deliver the public reply written by support in
Helpdesk, show the active ticket before and after each message, and let the
requester switch tickets or read earlier messages in the private VK chat.
Keep the canonical ticket scope and public timeline projection on every action.
Keep one editable screen per requester link, including search for published
topics and ticket titles, clickable results, and public updates. The existing
conversation row stores the provider message ID. Support files are retrieved
on request in the chat.

Verification: verify one-use and revocation semantics in PostgreSQL, role and
requester isolation with two accounts, existing and new tickets, supported
Studio versions, delivery after restart, and admin access. Verify the browser
and live bot together on the isolated Helpdesk staging environment.


# 2026-11-18 Registration search with multiple matches

The registration wizard lists up to five matching employees and asks for a
more specific name if further results exist. Existing Helpdesk accounts remain
visible with "Аккаунт уже создан" and cannot be selected. Account hints use
verified local login aliases; they do not approve inventory ownership.
Verified with 13 component tests and 11 Chromium scenarios at widths 390,
1366 and 1920, using fixture responses, plus TypeScript and a production build.
Seventeen focused API/adapter tests, one isolated PostgreSQL regression and
workspace verification passed. Live release acceptance remains separate.

# 2026-11-16 Shared employee department catalog

The requester and administrator profile forms use the active Helpdesk
department catalog. Registry quality reports missing and archived departments
and links to the employee profile. Historical locations and workplaces stay
available to existing Registry integrations.

# 2026-11-16 Helpdesk registration search

The first step offers a single search field, a selectable result when exactly
one employee matches, and manual name fields after an empty result or lookup
failure. The invitation flow remains available.
Verified with 12 component tests, nine Chromium tests including widths 390,
1366 and 1920, and the frontend build. Browser tests used fixture responses.
Live staging and production deployment are pending.

# 2026-11-12 Unified employee and device inventory

Goal: connect Helpdesk registration and support workflows to verified inventory
assignments and the existing Endpoint agent lifecycle on staging.
Scope: web_ovpn employee and asset records, Helpdesk requester and operator
views, and Windows and ALT Linux install and heartbeat verification.
Constraints: staging only. Preserve existing registrations, ticket ACL and
diagnostic consent. Use separate service credentials and the current installers.
Decisions: ticket inventory reads use the standard queue ACL and the recorded
requester. The administrator profile loads assignments on demand. Readiness
comes from the existing capabilities API for the ticket's Endpoint target.
Current State: invitation, automatic binding and operator inventory changes are
implemented locally. Staging still serves Helpdesk 8045e4bb and has 131 MiB free.
Helpdesk account status is implemented locally in both repositories. The read
contract uses a separate scoped credential and exact inventory employee UUIDs.
PC cards link to the existing Endpoint binding actions and Windows installer
console. ALT has an inventory-scoped component-plan entry with a fresh identity
check at both plan and apply.
The web_ovpn controller catalog includes the signed ALT 3.2.183 native
kit as a standalone component. The ALT plan includes a private installation
ID bound to the asset and controller machine. A replay of the same request
reuses the ID. The role uses the upstream coordinator and requires the staging
CA and service drop-in before apply.
Next Steps: prepare isolated web_ovpn staging, publish the catalog, enforce
the installation assignment at Endpoint, consume its registration and
heartbeat evidence in inventory, and validate the Windows and ALT flows.
Verification: 18 pytest, 20 Vitest and three Chromium scenarios passed. Ticket
screenshots at 1366 and 1920, user profile at 1366. Webapp build and workspace
verification passed. Account status passed 15 Helpdesk pytest, eight web_ovpn
pytest and a local Chromium run. The signed ALT kit and release manifest
passed detached signature verification. Linux controller and real Ansible
fixtures passed 236 tests for the scoped plan. The web_ovpn API and panel
suite passed 39 tests. The approved ALT test VM did not answer SSH, so live
agent installation and registration remain pending.
Handoff: docs/HELPDESK_INVENTORY_STAGING.md.

# 2026-11-06 Requester catalog funnel

Goal: continue approved requester improvements and stage verified follow-up.
Scope: bounded anonymous flow UUID metrics, report and complete catalog audit.
Constraints: preserve shared checkout/index and existing staging changes; no real
requests, new dependencies/schema, production changes or Endpoint actions.
Current State: 199 entrances / 5738 terminal variants / 33600 Back checks pass
read-only on ab672ef8. Auth/body/rate/privacy and lifecycle tests added.
Next Steps: freeze task-only delta over current staging; verify, commit, backup,
canonical guarded deploy and live acceptance. Staging remains available to user.
Handoff: docs/REQUESTER_CATALOG_METRICS.md. GitNexus unavailable in tool inventory.

# 2026-11-06 Requester catalog unification

Goal: execute approved catalog/search recommendations and deploy immediately to staging.
Scope: requester catalog/search/forms, bounded ranking and safe publication cleanup.
Constraints: preserve mixed checkout/index, production and Endpoint; no new dependencies/schema.
Decisions: group by published offering; retain legacy templates/history and canonical submission.
Current State: fresh staging baseline2573425f1b85f0e5dd83450e357f0e4d36b5e061/schema156,
Helpdesk and Endpoint active. GitNexus unavailable; bounded source/test review.
Next Steps: inventory public catalog/forms, implement regressions/UI/ranking, freeze only task
paths over fresh staging baseline, backup, canonical guarded install and browser acceptance.
Verification: previous turn40frontend/46search/3browser passed; new delta pending.
Handoff: docs/superpowers/plans/2026-11-06-requester-catalog-unification.md.

# 2026-11-06 Unified user administration

Goal: separate Users (profile/account/role/queues) from reference Registries.
Scope: Helpdesk admin frontend and atomic person/account access provider only.
Constraints: preserve existing dirty work; no dependencies, migration, production
deployment or live role grants. User explicitly requested implementation of the
unified card proposed in this chat. Existing checkout/branch reused.
Decisions: compact searchable list + Profile/Account/Permissions card; canonical
group editor remains within Users. Legacy access links redirect to Users.
Current State: local implementation complete. Unified Users card owns profile,
account, role and queue/group grants; Registries owns reference/device jobs.
Legacy redirects and compact person tools preserve advanced workflows. Clean
cards adopt operation results; conflicting drafts block saves pending reload.
Safe unique-login membership aliases preserve password/SSO grants without
changing ticket ownership or duplicating operators/approvers. Scoped reviewers
report no remaining actionable findings. GitNexus unavailable in this session;
bounded source/tests used; Query 5 and SQLAlchemy 2 documentation checked.
Next Steps: authorized staging deployment completed at
d7971ca528b416eb77616026ee9144a713334304 over the actual9c247da staging baseline;
the current mixed checkout and index were preserved. Staging remains available
for the user. Actual card name is Заварухина Марина; no linked login exists yet.
Live UI role/queue selection and rollback-only installed-service persistence
smoke passed; no actual employee rights/profile changed. Schema stays155,
business counts77/18525/6/160/45 unchanged. See staging acceptance report.
Verification: isolated PG83 + saved-view3 + adjacent noDB48 passed; frontend80
focused tests, browser5 (1366/1920/390), TypeScript/Vite build and workspace
verification passed. Full frontend run1061 passed/5 failed; two stale sidebar
assertions fixed and rechecked, three failures outside touched surfaces remain
confirmed separately (requester role label and two support upload tests).
Handoff: docs/ADMIN_USERS_WORKSPACE.md and
docs/ADMIN_USERS_VERIFICATION_2026-11-06.md record usage, checks and limitations.
Deployment: docs/ADMIN_USERS_STAGING_ACCEPTANCE_2026-11-06.md.

# 2026-10-27 SSO + Helpdesk + Endpoint + WorkTime

2026-11-03 current deployment reconciliation completed: separate reviewed capsule
returned CurrentDeploymentReconciled for Endpoint staging1b6ce5a/schema43. Original
consumed activation/backup/fallback/HOLD/switch-intent receipts remain byte-exact;
original gate is still historically HOLD and its exact reason was not recovered.
Confirmed diagnostic defect: imported Hold/Refused classes had different identities
and their codes were dropped. New pinned diagnostics register actual classes at
each module load and persist only allowed symbolic codes, phases and bounded frames.
New local tool commit e40fd3eca3ff321a2f6870535ac688bbc634e551 (4 task files,
no push) adds the inert .118 restore primitive, tests, runbook and CODEMAP.
134 focused deploy/SSO/WorkTime/companion tests passed, with one existing Authlib
deprecation warning. Short delta review fixed orphan-process cleanup, target-FS
capacity, dynamically loaded Refused registration and durable receipt writes.
Original12,521,774-byte PGDMP SHA c798ad8e33adc6403cf6cb72941673691f07f8b110705a1bbbe73564cfc543fc
was actually restored in a new peer-only, socket-only PostgreSQL16 cluster.
All71 tables/schema43/validated constraints restored;24 auth/audit/WorkTime seals
reconstruct the original baseline allowing only3 qualified closed events within
the independently evidenced consumed-marker-to-backup-receipt interval. This does
not reconstruct or validate the lost original startup windows. The private cluster
was stopped by exact pidfd binding and removed; independent /proc/Unix-socket
checks confirm no owned process/socket/directory remains. Current full business
seals, services/processes, configuration and main PostgreSQL were unchanged.
Fresh operator counts clear: blocking/inflight/unknown/inconsistent0. Strict TLS,
exact served index/JS/CSS and actual Linux ordinary/explicit-stepup URL probes pass;
three unauthenticated employee APIs return401. No app redeploy, migration, restart,
credential grant, production operation or domain-session action was performed.
Services remain running for the user's staging work. New acceptance is limited to
this reconciliation and does not authorize production rollout or native delivery.
Evidence: C:/Temp/worktime-hold-reconcile-20261103/{run-result.json,
independent-verification.json,auth-surface.json,verification.md}. Native domain
notification and real pending-explanation acceptance remain deferred separately.

2026-11-02 current live employee checkpoint: ordinary WorkTime SSO now accepted
in the actual browser, reusing the user's existing Keycloak session with no OTP
or password automation. Fresh readonly preflight found Helpdesk staging already
at376b46c012160473fe2ebc40a0185784f692e487/PID316910; Endpoint remains1b6ce5a/
API272154/worker272211. Both strict TLS entry probes return200 and config hashes
match the previous checkpoint. Another explicitly authorized task had already
created admin-2's separate confirmed profile with Helpdesk admin role; it was
not duplicated or downgraded. Exact issuer/subject/GUID, verified legacy alias,
active person and confirmed candidate match current canonical Keycloak data.
Endpoint had no admin link or privileged grants; these remain absent after login.
Five actual UI transitions start/break/resume/off_pc/end persisted once. Two
clearly TEST corrections are immediately recorded with zero approvals; own audit7,
events5, final stateENDED. First datetime fill displayed08:01 but submitted the
default hour08:00-09:00; retain this failed input evidence. Keyboard-event input
survived rerender; a new compensating ENDED08:01-09:00 record leaves one test
minute plus the measured FSM seconds. Original hour/history retained, no SQL
rewrites or deletion. Server readback confirms3600s WORKING then3540s ENDED;
UI totals/history survive reload, browser warnings/errors0. Foreign WorkTime
business-row digests unchanged (state maintenance cursors excluded explicitly).
Technical activity remains UNKNOWN; no fake OS binding, schedule or return request.
Windows VM .120 is now domain-joined and reachable, but Sensor session2 belongs
to another identity and no selected admin-2/original-pilot session was observed.
User chose to prepare that separate domain session later; native notification
acceptance remains deferred. Existing production tab, processes and credentials
were preserved. Original deployment HOLD remains distinct and unchanged.
Evidence: C:/Temp/worktime-admin2-profile-20261102/{preflight-current.json,
binding-verification.json,snapshot-before.json,snapshot-after.json,
snapshot-compensated.json,cabinet-verified.jpg}. No application source changes,
new user, person, binding or role grant in this turn. Earlier pending-profile
notes below are superseded by this fresh observation.

2026-10-30 latest login checkpoint: Endpoint staging now serves
1b6ce5a83dd17852ecca724c1b45378ac8536041/schema43, API272154/worker272211.
Ordinary employee login omits administrative ACR; explicit step-up and privileged
callbacks retain assurance checks.97 focused source checks and10 deployment guards
passed, with short delta reviews. Original activation returned HOLD without a
persisted reason and remains HOLD; no replay or blanket gate PASS. Independent
readonly current-verification.json confirms exact source/runtime/packages, strict
TLS/assets, unchanged control/non-audit rows and preserved old audit rows; only
3 qualified gateway-close and3 gateway-connect events were appended. Backup SHA/
TOC checked, not restore-tested. Helpdesk19d/configs/production apps unchanged.
Keycloak business login now includes only the separately proven admin-2 AD object
through an exact-DN/GUID readonly provider. v1 stopped with its owned provider
disabled; reviewed v2 reused it without a second create and returned
BusinessAdLoginEnabled. Existing pilot/identities/roles/flows/OTP were preserved.
No MFA setting was changed by the employee-login fix. The stale OTP tab was
replaced with fresh ordinary sign-in: acr_values absent, login/password form
visible. Authenticated cabinet acceptance remains pending: no staging UiUser,
verified ui_login alias or confirmed identity binding exists for admin-2. Awaiting
the user's choice of a separate test profile or a specified existing employee;
no personnel binding or role grant was made. Native measured-return acceptance
still needs its separately qualified staging Core/OS binding/schedule.
Evidence: C:/Temp/worktime-employee-login-level-20261030/current-verification.json
and C:/Temp/worktime-domain-login-20261030/v2/apply-result.json. All PID/source
observations below are historical checkpoints, not the current deployment.

2026-10-30 current WorkTime web-entry deployment: Endpoint staging `.118` now
serves93525ba4740f62171a9d7161460b01e823f39b6b/schema43, API270584/worker270639.
Agent notifications continue to open the employee web portal; work transitions,
explanations and corrections are saved there without approval. The fix preserves
only a validated day/request UUID through the encrypted one-use SSO flow.
Canonical clean-source archive and exact unchanged Python package versions
qualified; fresh12.5MB PGDMP SHA/TOC verified, not restore-tested. Authentication/
WorkTime row sets preserved with only3 bounded gateway-close audit appends.
HD267363/nginx213268 and configs unchanged; strictTLS/index/JS/CSS hashes passed;
no blocking/inflight/unknown/inconsistent work.10 focused deploy guards and short
delta reviews passed after correcting startup-job/recovery/timeout/source pins.
The browser reaches domain sign-in with the target retained. Authenticated live
employee acceptance remains pending user login; the request ID in that navigation
probe is synthetic. Full native measured-return acceptance also needs a matching
staging Core/verified OS binding/schedule and genuine domain activity. Local PC
is domain-joined with signed-Setup158 components, but its Core remains production-
origin and was neither redirected nor duplicated. Production `.19` not targeted.
Evidence: C:/Temp/worktime-companion-web-entry-20261030/verification.md,
activate-result.json and served-verification.json. Earlier PID/source observations
below are historical; no prior consumed deployment phase was repeated.

2026-10-30 follow-up: the two inventory commands are terminal EXPIRED, not
successful. ACKs at12:19:26/27 preceded session closures during the owned restart;
no results arrived. Native15-minute expiry closed command/delivery/collection at
12:34:29/37 with collection_expired. Fresh readonly13:34:02UTC snapshot has
inflight0/unknown0/inconsistent0, blocking0 and operator_counts_clear=true. No
retry/force/row rewrite; this supersedes the current-state two-inflight note below
without relabelling historical false-gate evidence.

Next stage delivered: Helpdesk staging navigation commit
19d53152f1b1da6330654d740d7c6993fe70a583 (9 task files, no push), fixed config
origin pairs prod->prod/staging->staging and matching frontend whitelist.31 backend,
31 focused frontend and4 Chromium cases passed, including actual fixture document
navigation/no Referer/logout/desktop/mobile. Canonical19d archive deployed on .118;
HD PID267363/schema151,39 package versions unchanged, six complete durable
identity/person/audit table sets preserved. Only WORKTIME_PORTAL_URL changed;
native projection accepts staging/rejects production. Endpoint10c/schema43 and
API263352/worker263407 unchanged. Fresh13.7MB PGDMP SHA/TOC verified, not restored.
First canonical install held on a diagnostic import-path error; OLD availability
was independently verified. Exact already-owned candidate activation completed
after driver fix, without repeating package install/migrations; old HOLD retained.
StrictHTTPS and16 served asset hashes passed; real login page has0 console errors/
warnings. Authenticated employee navigation remains fixture/native projection
evidence, not a fresh SSO login. Short independent reviews covered only deltas.
Evidence: C:/Temp/worktime-inventory-followup-20261030/activation-result.json and
served-assets.json. Detailed plan: docs/superpowers/plans/2026-10-30-worktime-staging-navigation.md.
Awaiting IP/name and readiness of the separate domain pilot session for native
WorkTime notifications; the user was asked for that missing host information.

WorkTime no-approval source candidate is committed locally (no push):
10c2aa963fb98685f6146be13f82d06f392bcea4,
feat(worktime): record corrections without approval;18 task-only files, existing
Keycloak/identity-operator edits excluded. Root49 backend checks locally/52 on
isolated Linux/PostgreSQL passed;69 UI units/build and13 browser scenarios passed.
Reviewer-found stale HR monthly report/CSV was reproduced RED and fixed GREEN;
final delta review clear. Desktop/mobile correction screenshots visually checked.
GitNexus project_work target not indexed (UNKNOWN); direct source caller search
and tests verified the changed dynamic path, no sync/reindex workaround.
Canonical clean-checkout archive endpoint-platform-10c2aa963fb9.tar.gz434283B,
SHA5cba11ff2346c3e477004c869a2d8eb3ddc82e756f696e6b44f67a1b4dcdec94;
manifest78ed36b0f925e8c5fa167ad1617598f95b0ca5bc7594d04e0464ba5103abb798,
300 members/266 files,263 source files exact to Git plus3 exact built assets.
Release checkout: C:/Users/admin-2/Documents/endpoint/.worktrees/worktime-recorded-release-20261030
(native app worktree creation was unavailable for this non-chat repo; fallback
Git worktree inside existing ignored .worktrees, clean). Static pinned operator
inputs installed root700/files600 on .118; unfinished controller NOT executed.
Staging .118 now serves10c2aa/schema0043_worktime_recorded. API263352 and
worker263407 qualified against exact source, service identity and process starts;
strict HTTPS/health200. Fresh custom backup has verified SHA/TOC; not restore-tested.
Existing correction1 applies its entire900s as recorded/approvalnull, approvals0;
work total962s, UNKNOWN86400s remains UNKNOWN. Events5/explanation1/WT audit7
preserved, no request replay or row rewrite. Three served assets match archive
hashes/sizes exactly. Canonical previous-release CAS updated ab9->62 after effect.
V3 early HOLD recovered OLD safely; V4 migrated successfully but held on a late
qualified gateway connect after its premature window end. Owned NEW startup
resume preserved immutable failed receipts; its120s quiet wait did not pass.
Separate readonly runtime verification proved all24 prior row sets and controls
exact, allowing only12 bounded owned lifecycle audit appends (6closed/6connected).
Actual counts retain two acknowledged context.inventory.collect jobs, each linked
to same-device context collection/no operation; unknown/inconsistent0. They were
not forced/replayed. global_quiet_gate_passed=false remains explicit; availability,
data preservation and WorkTime effect passed, no blanket release-gate PASS claimed.
Final evidence: C:/Temp/worktime-self-recorded-20261030/release-v4/post-effect.json;
runtime receipt880f69caa3c32b1f53d05f2ed903df0ee7fefd4b148e819d42d93de30b1be33b.
All implementation/procedure deltas independently reviewed; review stayed scoped.
No fresh employee-browser SSO login or native notification acceptance claimed.
Clean npm build reports5 pre-existing dev-tool vulnerabilities; production-only
audit0; lock/dependency versions unchanged, no automatic audit fix.

2026-10-30 user decision supersedes the historical approval requirements below:
remove WorkTime agreement/reviewer workflow; employee records explanation and
correction directly. No second approver account is now required. Current work:
backend immediate correction projection + disabled decision endpoints, frontend
approval removal, additive0043 removing only self-finalizer DB constraint, focused
tests/real isolated PG/browser/review and canonical staging release. Preserve old
decisions/snapshots/raw events/audit, access boundaries and technical UNKNOWN.
Detailed active plan: Endpoint docs/superpowers/plans/2026-10-30-worktime-self-recorded.md.
Domain pilot session readiness remains needed only for native notification tests.

Identity-operator source stage, 2026-10-29: reviewed SSO-only create/owned-retire
CLI implemented in the approved Endpoint worktree; NO live rights/deployment.
Helpera66fd2b445ab97c131604d969a245c4fab10e25db9ec426f5efdc91c2e82118e;
Root25 unit +31 existing SSO regressions PASS on Windows3.12. Linux3.12.3 with
the staging SQLAlchemy2.1.6/asyncpg0.32.0:28 PASS including3 real disposable PG
cases, no failures/errors/skips. Concurrent4 calls create one; injected failures
rollback; retirement preserves whole employee/fallback sessions/history. Canonical
audit-redaction and actual driver UUID-subclass defects were fixed with regressions
and bounded independent delta review. Earlier26PASS/1FAIL receipt is retained,
not relabelled. Second raw result127f789e6ef85e505ec798c234fe3947716493bf12967afdc0c79f983606dccf;
Root frozen-source verification08210169086a7cb2fa76889ad7945c2fe071e9087ec66a717f983a51d7edf286.
Exact719 source/dependency bytes match; test host/loopback verified and owned PG
stopped, no new processes/listeners/pidfile. Existing app DBs/config/services not
changed by these tests. No auto expiry claimed, no personnel grant, no commit/push.
Next live rights/admin/approval work needs the reviewed deployment/operations
procedure and explicit owned actor qualification; separate AD approver and domain
pilot-session IP/readiness remain pending. The genuine business checkpoint below
remains current. Also observed: Helpdesk's fixed WorkTime link currently permits
only the production URL, while staging config remains blank; qualify a safe staging
navigation boundary before enabling that link. No staging-to-production link enabled.

Current business checkpoint: correction-only business-resume-v1 actual PASS.
Source freeze60439793ad483c6493dc088f4a8b511378e630754d09d392b3359d2a0abce984;
raw resultc0618c1424fd9a5855c5c71159ea68ac9adf034b4e44df0b507ecafc211a9f2c;
Root verification0b914fe3ddc54a0c96f6352c073d985aed047875bdb713cb5c7816609af29e0e;
accepted7caf1c4850afd5f78e56cecac75ee6078ce6e6c4a9349de130df7858b8d4f3093.
Only one new pending correction was submitted through the real employee UI;
the prior six operations and their whole records remained exact. Fresh genuine
password1/OTP1/callback303 and native BFF/session checks passed. Work62s/offpc1s/
break1s, UNKNOWN86400, five events and explanation were preserved. Admin401,
DLP403, HR403 and invalid-CSRF403 passed with valid employee authority.
Desktop/mobile screenshots were visually checked, no overflow/errors/blocked/5xx.
One actual UI logout DELETE204 awaited; same-cookie401 and native revocation
passed. Current retired auth1/4/4/6; WTstate1 ENDED/events5/explanation1/correction1
pending/audit7, all other WT tables0. Original pilot/OTP, HD20/admin/scopes and
all old auth/audit rows stayed unchanged. Forty-five focused checks and bounded
independent native/UI/transport reviews passed. Earlier prefix6 HOLD below is
preserved and not relabelled; its operations were never replayed.
No approval, personnel grants, notifications, live ticking timer, RP logout or
canonical-six acceptance claim. Separate approver and domain-session PC readiness
are pending. Prepare the missing controlled SSO-only identity-operator CLI in the
approved Endpoint worktree (plan docs/superpowers/plans/2026-10-29-identity-operator.md);
source/tests only, no rights applied, fallback untouched, no commit/push.

Latest owned business checkpoint: business-v1 actual HOLD after6 canonical UI
operations, sourcefreeze0ebbdbee42413018350cf2b754b0f1d1c24da5d5cbb25c3a76f04393b1ccbee2.
Resultd0e21321267cc21aea78ef6ac591d7ae4e5c75a994f14362910568714d1c8d5c;
protected accepted-6.json9e502267e8e36a2d5dc392bd37cffea017ec1721aa427df062ea1590af59f0db.
Five actual FSM events plus one explanation persisted; measured work62s/offpc1s/
break1s, same-key200 identical DTO/different-payload409 passed. Original events,
totals/UNKNOWN, all old auth/audit/HD20/admin/pilot/OTP guards passed for prefix6;
canonical cleanup revoked the session and native-after verified partial6, fullfalse.
The correction was NOT submitted: exact wrapped-label selector for its status
timed out. Independent actual Chromium synthetic canonical HTML reproduced old
exact label count0; scoped correction combobox count1/defaultWORKING. This is a
harness selector defect, not a product/credential/permission failure. Preserve
HOLD, all six records and original freeze; never rerun those operations or reset.
Current retired auth: identity1/session3/upstream3(all revoked)/flows5, created/
revoked SSO audits3 each; WTstate1/ENDED, events5, explanation1, audit6, correction0,
all other WT tables0. Resume-only source preparation is
employee-worktime-business-resume-v1: qualify exact partial6 and known SSO windows,
fresh genuine session, submit only pending correction7, preserve whole old rows.
No live ticking UI timer claim: actual elapsed minute/final totals only. Domain
pilot PC readiness, roles/manager/approval/notifications/RP/canonical6 stay open.

Readonly employee acceptance, 2026-10-29 00:04 UTC: actual protected
employee-worktime-browser-v1 PASS (sourcefreeze8af92df9f544598955b97f9e4f25f9d818e8737dc09eec4d0fae2873abcba78f;
raw resultf8a7d9f6a53e5fc3ef27515d8fdeca1818de38583afd6258888c4e601a865566,
Root verification6e17d173cf3fdfcfda9d861927745a31eafe6e3fa61d481c9576175e4a9ad53d).
One genuine password/OTP each, callback303; existing identity reused, exact
server BFF/current HMAC verified. Correct admin401/DLP403/HR403/invalidCSRF403
with valid employee authority, private UI routes denied, real day/week/month/
history, virtual categories7 and UNKNOWN86400/zero work projection passed.
Desktop1440/mobile390 no overflow; ring pointer AND keyboard selection passed;
Root visually inspected both real screenshots. UI logout issued one DELETE,
awaited actual204 and same-cookie401; persisted current session/upstream revoked.
Errors/blocked/page/5xx all0. Original pilot/OTP, HD20/binding, old complete auth/
audit seals and all14 WT tables remain exact/zero. Native rows NOW: identity1,
employee2/upstream2 all revoked, flows4 (old2 expired/unconsumed plus consumed2),
created/revoked owned audits2 each, no grants/admin link/admin OIDC. Earlier V3
HOLD2fe4dc remains unchanged. All39 focused checks and independent delta/closure
review passed; source-only CA-mojibake and static HTTPS-fence defects were fixed
before installation/auth, with regressions and candidate1 preserved.
Next: bounded actual UI business pilot (five real FSM transitions, one explanation,
one pending correction and idempotency check), canonical APIs only; native source
preparation employee-worktime-business-v1. No approved correction/manager/HR,
notifications, RP logout or canonical-six claim; domain pilot-session PC pending.
Native/env/PID authority is still WT enable1 result.native_after below. Its old
accounts()/readonly BEFORE contract now intentionally refuses the additional owned
retired session; use the new explicit owned prefix qualifier for further stages.

Latest native checkpoint: WorkTime staging enable1 preflight/apply/verify PASS.
HD OIDC=true, EP SSO=true, EP WorkTime=true. One WT-only env flag change and one
restart call/two EP units; HD env/unit, prepared10, source/schema0042, original
HD20/binding, whole admin/password/scopes and stored auth/audit records unchanged.
All14 WT tables were freshly zero before AND after activation (no retention
policy). Post-BFF root-private checkpoint17ffe662d79d188729f92f5749e92af61f7b6b0bc1a24259b6950bc4511d9799
is now the owned retired-auth/table baseline; it preserves V3 HOLD/partial claims.
Gate /root/endpoint-staging-worktime-enable-v1 freeze9ce960cd91fc762e45597f4d4df570b9f624a869dbddb7e5806172bef03682b3;
runtime592d955bf7c19c92058b83658ead797294a52a7368f517130a9f6bfe4cae7de2,
policy a686237410e7ad881d4e216cb56756ef24eea50250dbf1065cf5c83d4c122033.
Preflightdede64b6086c565d3f9480321c92561be446c760e3ddb3afa2e678a0428bcd60,
applyecb0d2029f66b87e32e759c01f38d555bf0146ca11e1f33ca5b7f6016da87dc3,
verify97c999db96b5e3336b7bd031636493a21bd291a1f1e1221703156808d76c4695.
CURRENT native/env/PID authority is this gate.result.native_after; EP enable1
baseline is historical. Twenty-one focused checks and short independent delta
review passed. No UI, business mutation, active-employee negative, RP logout,
notification, role grant/admin mapping or canonical-six acceptance claim.
Next bounded pass: fresh genuine employee auth, real readonly WorkTime UI and
admin/DLP/invalid-CSRF negatives, actual local logout. Native source is being
prepared in employee-worktime-browser-v1 against this new authority. Readonly
categories API returns seven virtual defaults; it DOES NOT insert category rows.
All14 WT tables must remain0 through this readonly pass. Domain pilot-session
address/readiness remains pending; no production promotion, commit or push.

Current checkpoint, 2026-10-29 local date: genuine Endpoint employee BFF login
and local logout have positive browser/API/native evidence, but the overall v3
receipt remains HOLD. Password1/OTP1, callback303, exact employee principal,
persisted identity/session/upstream and same-cookie revoke/401 passed; original
pilot/OTP, HD binding/full20, admin/password/scopes and retained old2 flows passed.
V3 receipt2fe4dc395a5aa37fb3b8927b9875a2ee5e5ec4e244fea67dedd8fee36d374c5a
reports EmployeeReachedAdmin because the harness requested GET/api/admin/session
(405), whereas canonical GET/api/admin/console/session requires admin authority.
A separate credential-free strict-TLS probe confirmed wrong405/canonical401.
The broad browser /admin prefix deny also covers shared /admin/assets CSS; the
live receipt has blocked1/console1, with no captured per-request attribution.
Do not relabel/replay v3 or claim full browser/permission acceptance. Carry the
correct admin/DLP/invalid-CSRF/UI negatives into the next genuine WorkTime UI pass.
Retained-flow observe/capture actually passed, root600 EXCL artifact SHA
da5d6504375ff78a43eeac7b8f341cf81fbf5f61d688d5b38f08e863b8946666; only its
exact literal pin changed reviewed probe37c3 to84454. V3 freezec326113b5102bb800f87e59aa6f05ff838cd6556acf1dcefcacb64b6ce3cd8b7,
32 focused checks and short independent delta/closure review passed before the
one genuine attempt. Windows metadata precheck held locally before RPC, then
was fixed using matching birthtime and separate path-ctime checks; old receipts
were unchanged. Current auth state: one confirmed employee identity, one revoked
employee/upstream session, flows3 (old2 expired/unconsumed plus owned1 consumed),
no admin link/personnel grant/admin OIDC session. A fresh readonly whole-record
post-BFF checkpoint is being prepared before WorkTime activation; WorkTime is
still false. User's dedicated pilot domain-session IP/readiness remains pending.

Previous checkpoint, 2026-10-28 22:43 UTC (2026-10-29 03:43 Asia/Yekaterinburg):
Endpoint-only SSO enable1 passed actual preflight/apply/independent verify.
Exactly one EP false-to-true flag change and one restart call for the two EP
services; HD unit/env/source/selectors and WorkTime=false were preserved. Whole
AdminUser/password/scopes + role snapshot remains exact; identity/employee/
upstream/flow/grant tables remain0. Source, schema0042, loaded env, strict health,
prepared material10, HD binding and original20 continuity passed. Seventeen
focused Root checks and short independent review passed; Root caught/resolved
the pre/post timer budget gap before freezing or native execution.
Runtimef94b1868e8b0cfaffcaa7d6171c6a70845eb0cd400172409b3c7b5da2f73bbf9,
freeze923a35df82dfbd5933ab0fffa36d5cf50e8eee1989999673c8b8f5e1b87cfeae;
protected applyb9dcd2d43f0cf921ab876583750210427a6bc786a524168c5fc7f93be5905954 /
verifydb69ffa367685ed258dfb72d7cb7cdd49c347b3e98f55e641caa48e09bfa4012.
HD and EP SSO flags are now true; WorkTime remains false. Genuine EP employee
OIDC/browser/API/native session acceptance is the next separate gate; no personnel
grant/admin link/password migration or broader gate claim. A dedicated scoped
operator provisioner is absent in62, so do not elevate/reset the existing sole
updates:write admin or link it prematurely. Employee SSO needs no such grant.
User will prepare a separate genuine pilot domain session for notifications;
its PC address/readiness is pending. .120 remains outside the domain. No forced
logout/join, production promotion, fleet rollout, commits or push.
Employee acceptance in progress: v1 source-only CSRF64 assumption was caught by
review and fixed to canonical base64url43 before credential submission (real
canonical-helper/finally-cleanup regression, 16 focused checks). V2 actual run
stopped at FlowCookieHold with password/OTP0. An independently reviewed metadata
auth-start proved the cookie correct; redirect authorization/state was not seen
by the route handler. No cookie/Nginx policy change was made. Preserve both
unconsumed flow rows and failed v2 receipt4f4cc7a8f02651e1941a443dba5e992e778163686f285c29790470d0c462a3cc.
Metadata proof f9eea0140d361495c4fba9f240fa7ad5276556b6464c085ef858e4bf1787243a
contains no values/state and performed password/OTP0. Source-only v3 CDP Fetch
request-stage replacement covers redirects and blocks307 credential replay;
11 unit checks plus a real Chromium synthetic-loopback check passed and the
CDP delta was independently reviewed. Retained-expired-flow qualification and
v3 probe are being prepared; no replay/new genuine credential submission yet.

Previous checkpoint, 2026-10-28 22:19 UTC (2026-10-29 03:19 Asia/Yekaterinburg):
Real owned Helpdesk staging OIDC authentication is verified: browser5 sent one
password and one existing OTP, got callback302, native persisted BFF/UiToken
verification and requester /me login_method=oidc; T64 and private-visibility DOM
passed with zero blocked/console/page/5xx errors. The UI logout returned303.
Original browser5 result remains HOLD/OldCookieStillValid (SHA944ad843a4c653edc81b88c7ba6f844ec5be3090b1cb6cbd4f303d920da39ede);
do not relabel or replay it. Separate reviewed readonly reconciliation passed:
exact owned actor UI logout has revoked=true, later cleanup revoked=false,
same-cookie native-after passed; retained OIDC token is revoked and active0.
Independent native/source/binding/full20 checks remain exact. This supports a
logout-response timing race; the precise early GET ordering is not established.
No strict browser POST-response-wait PASS or upstream RP-logout claim is made.
Browser25 focused tests/delta review and reconciliation9 focused tests/review
passed. Reconciler86513d477d6e9c31b28a9ebb5945df995791afba5d0f465f34f84fce1625de67;
http proofc4c3a2ef13fa458a224fc43babba0c925efb4d163e9a04abaa1ec1881c17cf8e /
observer proof232f6251758bea13dbb6f0e01523817275d526faf8fd15479e830d6706da4817.
Earlier immutable attempts: v1 source-only network-repeat P2 fixed before use;
v2 entry stopped before credentials because Windows PS lacked Get-Acl autoload;
v3 one UPN password attempt returned Keycloak user_not_found; fresh readonly
subject/GUID/LDAP sAMAccountName proof qualified fixed same-user SAM formatting;
v4 accepted password but OTP POST was blocked before send on selectedCredentialId.
Installed26.8.1 template proof and exact captured-credential gate fixed v5;
no reset/reimport/provider/binding/OTP changes or unbounded retries occurred.
Helpdesk SSO remains true, Endpoint SSO/WorkTime false. Owned password flag/roles
unchanged; migration requires a fresh active OIDC session before its canonical API.
Next: scoped Endpoint identity/grant setup and remaining WorkTime/consent/device/
notification gates. No broader six-gate/prod promotion or commits/push.
Endpoint employee SSO needs no identity-management grant; flag-only EP activation
is being prepared separately, WorkTime stays off and no EP mutation has run.
Read-only Windows checks: local PC is domain-joined (console/WTS identity not
established); dedicated .120 VM is not domain-joined. A user question is pending
about a separate genuine pilot domain session for future notification acceptance.
Do not force logout, join the VM to a domain, or fabricate an OS/person mapping.

Previous checkpoint, 2026-10-28 21:55 UTC (2026-10-29 02:55 Asia/Yekaterinburg):
Helpdesk-only SSO activation1 passed actual preflight/apply/independent verify.
Exactly one OIDC_ENABLED false-to-true change and one Helpdesk restart; Endpoint
SSO/WorkTime remain false with both Endpoint processes and env unchanged. Exact
loaded env, binary/source/selector/unit identities, strict TLS health, immutable
binding/person/role/password records and original19+sealed20 continuity passed.
Fourteen focused checks and delta review passed; runtimeefe511e31722d68ba4d9322890b02fd736d3d93b08c0ada96ffdcb28001dc98e,
freeze3524e4ac60be4fb4b6e53ae50431120677c87beba4abeb5c7483bde2c8ebf3f2.
Protected applyf70b6b5995164392f37ef557ea53d5d511cea908f6894fafffaf0e6d8a254f8e /
verify6bcaf84970c855b9369f979ca479d39496a8e2de9f38b4c4bed0916ba2f725ad.
Real BFF authentication is not yet claimed. A separate owned-browser flow is
source-only: existing protected synthetic AD credential/DPAPI OTP, actual UI
SSO link, persisted user OIDC session, T64/private-visibility and UI logout;
20 focused browser/probe tests pass, source review/native execution pending.
No password migration, Endpoint grants, RP logout, notifications or broader gate
completion is claimed. Existing backups/consumed attempts remain immutable.
No commits/push.

Previous checkpoint, 2026-10-28 21:44 UTC (2026-10-29 02:44 Asia/Yekaterinburg):
Disabled installer-v2 passed native preflight/install/independent verify: two
active env swaps and three staging service restarts, exact loaded configuration,
new processes, source/selector/unit assets, health and all ten prepared files.
Protected install0181b09c7a79a512637547b96fb06e45659bd4319aaf52f049398f64b4cd7f74 /
verify64d522d510922a5aa4e40970d1d6c512b7c7b54e83f1395fd2a2ff5aebdc6eb0.
Twenty-six focused installer/continuity checks and short delta review passed.
Owned identity binding-v3 then passed preflight/apply/independent verify through
canonical APIs: exactly one proposal and confirmation, returned IDs and whole
owned records matched, authorized service resolve succeeded, admin logout passed.
Protected apply6122f99c9fe7eec474d377e44ad53ec66584bb5d70651ea4fdb30463e020b465 /
verifyfa76cb7c498660ba08d8cdfcc764b2dbbe7bc31b2b0ee86e4e1bebd3a55ef70c.
Twenty-six focused binding tests and delta review passed. V2 controller preflight
stopped on a measured -0.167-second cross-host clock age before .118 transport;
v3 measures the same authenticated response with monotonic duration, retaining
the receiver's original 0..120-second age check and all TLS/OIDC checks.
Original pilot/OTP, requester/person/password/roles, T64 and exact20-event history
remain preserved. Installed SSO/WorkTime are still false; no real OIDC session
is claimed. Next: Helpdesk-only staging activation and live BFF acceptance.
Consent/WorkTime/notifications and broader gates remain open. No commits/push.

Previous checkpoint, 2026-10-28 20:47 UTC (2026-10-29 01:47 Asia/Yekaterinburg):
Inactive application input delivery-v2 passed native preflight, prepare and
independent verification on .118. Two disabled candidates/two byte-exact env
backups/four separate Endpoint secret files/two CA files were created; all ten
prepared file identities stay bound. Both actual service UIDs validated canonical
settings, independent Fernet keys and strict CA/TLS using RAM-only enabled
validation; active envs/PIDs remained unchanged, SSO/WorkTime off. Private client
material traveled through captured RAM/stdin only; no global dependency/trust change.
Protected prepare7411fcd50a7c1fe21070b4494c1e394a4f040cb94e55bd3adf4546f81a6b95cc /
verifyde1409e122089c8aa7768a3ce885243bc9409a3f681740f7404aa85c3e7d0852.
Actual v1 preflight failed before any path creation because its source DB guard
used system Python without asyncpg. Independent readback confirmed original
native/env/history20 and all proposed paths absent; v2 uses the installed HD
venv. Eighteen focused checks and delta review passed. Known file-adoption and
foreign-control receipt findings were fixed before native execution.
Next installer source is frozen but unexecuted: only two disabled env swaps and
three staging unit reloads, strict health/loaded-env/source/native checks, plus
explicit original19+approved20 continuity. Twenty-one installer/adapter tests
passed; independent source review is pending. AD binding and real OIDC/BFF,
WorkTime/notifications and broader release gates remain open. No commits/push.

Previous checkpoint, 2026-10-28 20:01 UTC (2026-10-29 01:01 Asia/Yekaterinburg):
Keycloak enable-v2 passed preflight/enable/independent verify (43/94/43 requests).
Only the three owned staging clients were enabled; production clients, original
pilot/OTP, secret material and native resources are unchanged. The reviewer found
a backup-to-validation race in unexecuted v1; v2 moves backup before canonical
fresh validation. Twelve focused checks include detail/scope/secret drift during
backup causing zero PUT. Root verified the reviewed eight-file source closure.
Actual protected enable/verify receipts: 967c8b5ff3776e72179b79ad399470fcbe2488d0712b3f5977871f72c3124ff9 /
75d6812f7033068be13f84bcf23fed2ee5792fdf709ad3211b37bd95c8b2a6d9.
Durable backup /var/backups/keycloak/20261028T200133Z.OgwJoe was checked;
restore was not tested. No replay of any consumed attempt.
Additional source-only logout preparation: Endpoint staging payload now registers
only the exact Helpdesk staging /app/login return. RED reproduced its absence;
25 focused checks and delta review passed. Existing live client is unchanged:
an anonymous strict-TLS probe returned400/invalid redirect, so native registration
and RP logout acceptance remain open. Frozen create/enable libraries unchanged.
Next: separate .118 disabled application candidates/secrets/CA, then reviewed
installation, explicit owned pilot binding and live BFF/WorkTime acceptance.
Active .118 environment files/services remain unchanged; SSO/WorkTime off.
The owned browser20-history extension and broader open gates still apply.
No commits/push.

Previous checkpoint, 2026-10-28 19:45 UTC (2026-10-29 00:45 Asia/Yekaterinburg):
browser-v6 passed both owned UI logins, DOM/privacy/tab checks, requester expected
WSS denial and native support subscribe_ack, zero console/page/5xx/blocked errors,
owned logout and exact extended20 history/native postcheck. The separate read
extension stays required for later SSO verification; message delivery is untested.
Keycloak create-v3 passed fresh preflight, all three disabled-client creates and
independent verify, with 91/96 prepare requests and production/pilot/OTP/native
invariance. New independent staging secrets remain only on .19 in protected
/etc/keycloak/staging-apps-20261027.env. Durable backup19:39 has verified files/TOC;
restore was not tested. The preceding v2 preflight ProcessLookupError performed
no client/material writes; fresh independent readback and v3 passed without an
unproved IO patch. Do not replay any consumed attempt. Enable-v1 is source work.
Read-only .118 inventory confirms OIDC/WorkTime settings absent (disabled), all
application identity/flow/OIDC/employee/grant tables empty, and exact DNS/strict
CA/hostname TLS for SSO and both staging origins. Runtime Endpoint flag is
ENDPOINT_SSO_ENABLED (not ENDPOINT_OIDC_ENABLED). Next: enabled staging clients,
separate disabled application configuration/delivery, identity binding and BFF.
Production application flags, real-person mappings and release gates unchanged.
No commits/push.

Previous checkpoint, 2026-10-28 19:33 UTC (2026-10-29 00:33 Asia/Yekaterinburg):
T-000064 completed the owned no-device lifecycle through requester closure.
Continuation-v3 passed 20 checks/review/native execution and independent SQL
verification: one physical ticket, three owned messages exactly once, 19 events,
stable person/UI keys, zero active fixture sessions, one issued public session
revoked. Original failed v2 record/fence remain unchanged. Browser verification
then confirmed requester DOM/privacy/strict TLS and its expected WSS subscription
denial; requester736 polls, while only support/admin may subscribe. Support's
private note is on a separate UI tab; the next browser delta will select it.
The allowed support read operation appended one message_read (14756, staff scope,
cursor14748). Read-only proof validated the exact original 19-event prefix,
unchanged ticket/identity/consents and one typed owned read receipt. The new
20-event before-SSO extension is sealed separately at
/root/helpdesk-owned-browser-history-v1.json (SHA1e3cd438fe8e4ce4676bf410b9b7935df6f5b3b0283eb4685f7d49404eda286d).
It must be consumed explicitly by browser/after-SSO verification; never rewrite
the original lifecycle result. Support browser signoff remains pending.
Endpoint staging admin auth/logout passed once through approved DPAPI with strict
TLS/exact scope after 30 checks and delta review; no device/update action occurred.
Keycloak staging-client read-only plan passed 40 requests including actual default
browser levels1/2, original pilot/OTP and native guards. Three disabled clients and
their independent secret file are still absent. Creation carrier v1 is unexecuted;
review requires production readback in finally on uncertain POST, being fixed in
v2 before use. SSO/WorkTime flags, production clients/services and broader consent,
Windows update and six release gates remain unchanged/open. No commits/push.

Previous checkpoint, 2026-10-28 18:55 UTC (23:55 Asia/Yekaterinburg): .118 actor
fixture-v4 completed all nine genuine additive API mutations after 33 tests,
delta review and successful native preflight. Independent read-only verification
confirmed three exact roles, two complete profiles/verified links, org rows and
nine audit events; services/configuration/selectors remained unchanged. Private
test credentials remain only in protected on-host material.
Source review found no supported current HTTP producer for new local consent
rows. The old acceptance helper's nonempty prerequisite was artificial; v2
preserves exact existing scope, explicitly marks empty coverage/live-consent
pending, and cannot qualify the six release gates. Ten delta tests/review passed.
Actual v2 created only T-000064, verified create replay/conflict, foreign/role
denials and in-progress/premature-close behavior, then held at chat verification.
Read-only reconciliation proved one requester and one support message each,
with no active fixture UI sessions or native changes. The helper incorrectly
read support event_id at top level instead of data.message.event_id. A separate
one-use continuation is being prepared for this exact ticket; the failed journal
and fence are retained, and fresh ticket creation is forbidden. A second old
helper mismatch (device-only messages endpoint for public access) was identified
before continuation and will use the canonical public-token ticket GET.
Windows .120 remained Running with the same recovered PID and fresh protected
status at 18:49 UTC; no handoff/update was attempted. Broader gates remain open.
No commits/push.

Previous checkpoint, 2026-10-28 18:40 UTC (23:40 Asia/Yekaterinburg): owner console
acceptance remains passed. The temporary browser transport has ended; original
owned PIDs and ports 18444/18445 were independently absent. Its graceful cleanup
receipt did not pass, so only independent absence is claimed. Bootstrap remains
needed by the pending staging-client/pilot helpers.
On Windows .120, exact legacy runtime provenance and safe status were qualified.
One canonical service start recovered fresh strict-TLS production WSS at 18:28 UTC,
with original authority, selector and ACL unchanged. The healthy original agent
is left running; it remains 3.2.81, with no staging handoff or update acceptance.
The earlier child-exit failure's cause remains unproved.
On .118, actor preparation has not written actors, claim or material. The 121
deployed web files were compared with the immutable CI archive: 119 byte-identical,
two differ only in CR-before-LF; bundle ordering also differs by platform. A
reviewed exact raw-native seal is approved only for staging actor preparation;
original CI receipts and production promotion remain unchanged. Preflight then
held at HTTP transport. Read-only reproduction proves duplicate default HTTPS
and redirect handlers: original GET fails certificate verification (19), while
one explicit approved-CA handler succeeds. Minimal fixture-v4 correction is being
prepared; no system trust, runtime service or environment changes are needed.
Next: owned actors, genuine consent/device flow, requester/support lifecycle and
then identity/BFF/WorkTime acceptance. Broader gates remain open. No commits/push.

Previous checkpoint, 2026-10-28 17:32 UTC (22:32 Asia/Yekaterinburg): the human
confirmed the privileged Keycloak console opened. Read-only native correlation
then matched one fresh selected-owner security-admin-console session after the
launcher start, while exact administrative roles, immutable AD identity,
password-only policy, zero stored credentials and native/business/TLS/Nginx
guards all passed. No session IDs, credentials or OTP material were recorded.
Direct UI automation could not bind the private Chromium window because its
app identity conflicts with another Chrome entry; no UI-automation PASS is claimed.
Bootstrap is retained until the remaining client/pilot helpers, which still use
its fixed admin-cli grant, finish or receive reviewed replacement authentication.
Next is owned staging WSS and synthetic requester/support lifecycle on .118,
then confirmed identity linking and real application BFF/WorkTime acceptance.
All broader production flags/release gates remain unchanged. No commits/push.

Previous checkpoint, 2026-10-28 17:28 UTC (22:28 Asia/Yekaterinburg): the selected
owner received the exact master-admin role; a separate native verification
passed for direct/effective roles, unchanged groups/user, password-only policy,
identity, zero stored credentials, business data and service/TLS/Nginx guards.
Grant v2 passed 26 focused tests and delta review. Its phase-local fresh GET
snapshots and reserved post-write budget fix the rejected source-only v1 budget
defect without increasing or resetting limits. The grant has its own verified
durable backup, with restore untested. No role operation is to be replayed.
The reviewed private launcher v2 is running for human password acceptance,
with strict TLS and no MFA; temporary SSH/proxy ports are 18444/18445 and its
lease is 30 minutes. A user completion question is pending. Human privileged
console acceptance is not yet verified and bootstrap remains retained. Other
application flags and broader release gates remain unchanged. No commits/push.

Previous checkpoint, 2026-10-28 17:14 UTC (22:14 Asia/Yekaterinburg): the selected
console password-only policy v3 applied and passed a separate native readback.
The added minimum/default ACR, owned browser override and CONFIGURE_TOTP action
were removed; immutable identity, domain password, PKCE, audit, business policy,
Nginx boundaries and native service/database resources remain verified. There
are zero stored owner credentials and no administrative role yet. A durable
backup was verified; its restore was not tested. The prior v2 HTTP400 attempt
remains consumed and unchanged-state reconciliation passed before v3. The fix
uses explicit empty wire values because Keycloak merges omitted client fields;
21 focused tests and short delta review passed. Grant and live password console
acceptance remain pending; bootstrap is retained. No commits/push.

Previous checkpoint, 2026-10-28 16:53 UTC (21:53 Asia/Yekaterinburg): the user
explicitly withdrew the MFA requirement for the selected Keycloak console login
("зачем MFA Он не нужен"). Do not reinstate that requirement from older notes.
Finish3 had completed TOTP preparation and separate verification; the loopback-only
Nginx entry deployed and independently passed all seven HTTP boundary cases with
unchanged master PID/resources. The isolated human browser reached authenticator
setup, then was closed on the new instruction. Original owned PIDs and both
temporary ports were independently absent; no graceful receipt was produced.
No admin role was granted, no bootstrap retirement, no stored OTP reset/deletion.
Scoped removal of our selected-user action and console MFA attributes/binding is
being prepared; domain password authentication, PKCE, audit, identity and business
SSO clients are preserved. Launcher2's explicit password-only proof branch passed
19 focused tests and delta review. Actual password-only policy/apply, owner grant
and live password console acceptance remain pending. Other application flags stay
off and all broader release gates remain open. No commits/push.

Previous checkpoint, 2026-10-28 16:30 UTC (21:30 Asia/Yekaterinburg): finish v2
passed native preflight and took a verified durable backup, then enabled the
single-object provider and imported the selected owner with immutable GUID and
no effective administrative roles. It held before TOTP queue because credentials
GET includes a virtual LDAP password descriptor. Independent readonly API/SQL
checks prove actions empty, exactly that descriptor and zero stored credentials.
The imported subject is preserved; no reimport, credential reset or deletion.
A queue-only continuation is being reviewed, binding the original four hashes
and consumed finish-v2 result/context/marker hashes. No client/flow/provider/role
writes are allowed by that continuation. Human MFA, Nginx entry and bootstrap
retirement remain pending; Nginx and application flags remain unchanged.

Previous checkpoint, 2026-10-28 16:09 UTC (21:09 Asia/Yekaterinburg): master audit
remains independently verified. Checked cleanup v2 removed only the never-imported
disabled v2 provider; cleanup v3 removed only the unused v3 flow tree and disabled
provider. Both took durable backups and restored the exact observed master metadata
reference with business/native guards passing. Fresh prepare v4 then applied the
console MFA binding and GUID mapper, but held before provider enable/import because
Keycloak adds deprecated consentRequired=false to mapper readback. A separate
readonly check confirms that is the only difference; all intended fields/config
match. The source-supported minimum-ACR URN fix passed 22 focused tests. V4 is
consumed and its HOLD stays immutable; no replay or cleanup of the now-bound flow.
The provider remains disabled, no owner import/grant/enrollment/bootstrap retirement
is claimed. A separate one-use finish operation is being prepared from the qualified
four-hash checkpoint, with no further client/flow writes. Nginx site is unchanged;
loopback deploy and human MFA remain pending. The isolated Windows launcher files,
private ACLs, dedicated SSH configuration and existing Chromium156 binary were
staged and checked; no forward, proxy or browser has started. Application flags
remain off. Mandatory reviews are limited to deltas; no commits/push.

Previous checkpoint, 2026-10-28 15:52 UTC (20:52 Asia/Yekaterinburg): the user
selected the domain account as the permanent SSO owner. Master administrative audit
v4 is enabled with representations disabled; a separate native readback confirms
the exact expected event settings, OID26068, strict TLS and unchanged six services,
eight controls/assets. Its verified durable backup is retained. Owner prepare v2
passed fresh LDAPS/audit preflight, then held after creating only a disabled LDAP
provider: Keycloak generated full-name/Kerberos default mappers outside the minimal
mapper allowlist. Read-only reconciliation confirms eight default children,
disabled provider and no dedicated flows. No owner import, role grant, enrollment
or bootstrap retirement is claimed. The consumed operation will not be replayed.
Checked cleanup of that exact never-imported resource and fresh minimal-mapper
preparation are being reviewed. A private native Nginx boundary proof passed all
five cases; its private process stopped. Loopback console deploy and human MFA
browser launch remain pending. All other application/release gates below remain
open; application SSO/WorkTime flags remain off. No commits or push in this phase.

Previous checkpoint, 2026-10-28 14:34 UTC (19:34 Asia/Yekaterinburg): Helpdesk
`736f3ae8` has all 18 exact-revision CI layers green and four pinned-provider
cross-repository tests passed; staging `.118` runs schema151. Production remains
`6cca48e5`. Full six-scenario receipts for 736, an owned requester/support lifecycle
and the live Windows gate remain open. Endpoint production `62fb4c83`/schema0042
has SSO/WorkTime flags off. Staging `.118` now runs qualified `62fb4c83` /
`0042_worktime_companion`: Root separately reviewed preflight, quiesce/backup and
switch, then verified native schema/runtime and strict CA/hostname HTTPS. The user
then explicitly authorized creation of the missing staging admin: additive canonical
Argon2/AdminUser/audit, existing_accounts_modified=false. Genuine UI login and
read-only dashboard/devices/updates/audit passed (19 devices,7 releases,errors0).
Current tab3 is staging `/admin`, authenticated; tab1 was closed by the user and
production tab2 was untouched. Owned WSS, mutating integration and A–F remain open.
Endpoint source HEAD `bfd24feb` commits v11 isolation from the
consumed master probe: eight files, 325 Root passes/one existing POSIX skip and
independent source review. New local pure `promotion_guards.py` and37 tests,
plus CODEMAP/recovery-doc entries, first added four uncommitted Endpoint files.
RED missing-helper failure and37 GREEN passed; independent review found no
findings. Actual default CLI returned PureGuardsOnly/runtime_actions=false.
The module validates fixed physical-cluster/idle-catalog evidence but performs
no SQL/service/apply action. Public-promotion source and focused tests add four
reviewed uncommitted files; the owner observer adds two more (ten paths total).
V1 was rejected before any
installation: raw ExecStart included runtime PID/timestamps and would prevent
recovery after a normal stop. Subsequent pre-consume native refusals exposed the
installer-relative distribution link, omitted empty EnvironmentFiles (proved
through typed D-Bus), kernel /var/run socket alias and missing psql line framing.
V5 passed native observe/preflight and63 focused tests plus delta review. ONE
Apply consumed and stopped Keycloak, then held before backup/rename because the
wrapper exited143 and systemd reported failed/PID0. Checked original-only restart
was reviewed; its first guard refused plain numeric ExecStart status143 before
start. The second checked attempt started the original but early acceptance held
ServiceDatabaseOidInvalid; that startup cause remains UNKNOWN. A separate native
read-only reconciliation now passed three stable bindings to original OID16385,
strict TLS, current full inventory/purpose allowance, unchanged candidate26068
and other five services/eight controls/assets. No DB rename or owner grant occurred.
V6 source passed93 focused tests and independent delta review. Fresh native
observe/preflight and ONE Apply then completed Promoted; consumed V5 was not
replayed. Independent read-only postcheck and peer receipt reconciliation confirm
Keycloak's actual service connection to OID26068, exact final inventory with only
purpose housekeeping, strict approved-CA TLS, unchanged other five services/eight
controls/assets and retained idle original16385 with connections disabled. Fresh
455755-byte backup SHA256 dc51749e43029fb84590e5184fd9a0e12c795810cd290d60064cdb252abaf98c
has checksums/TOC/fsync, restore_tested=false. Postcheck SHA256
608ae4570b6a658e2f4f4fc463de9b1e4e292cc5d00f38266a5c0bd58bf54004.
Public promotion is complete; owner/MFA setup and public synthetic AD/app checks
remain open. No application flags or owner grants changed during promotion.
Three-source semantic v2 passed303 full-table comparisons and all22 bounded
predicates; Root approved only the exact qualified final candidate semantics.
Dummy-cluster rehearsal v3 passed all six refusal/switch/rollback cases and131
independent postcheck records. Earlier v1/v2 failures remain preserved.
Read-only public preparation v2 passed strict TLS using the existing approved
CA, current metadata/100-table equality and the two-row server_config purpose
guard. These are preparation observations, not a fresh quiesced switch gate.
The user selected the domain account as permanent SSO owner with mandatory MFA.
Read-only native LDAPS matched the selected immutable directory identity and
enabled state using current Windows credentials. Owner observer v2 passed14 Root
tests plus3 transport privacy regressions and independent review. ONE native
observation then passed22 requests: conflict0, master users1, storage providers0,
TOTP action enabled, required profile attributes0, enabled policies0/known and
console fullScopeAllowed=true. Fresh LDAPS, actual service/OID26068, strict TLS
and six units/eight controls/assets were verified before/after. Source allows no
configuration/provider/user/role writes; bootstrap authentication may write master
auth sessions/events. Sanitized snapshot is allowlisted metadata; no fresh business
invariance or post-auth full-final seal equality is claimed. Owner prepare source
is next. No owner grant, MFA enrollment or bootstrap retirement has occurred.
Prior SID fix
`ef6d298f` remains committed; archive-permission producer fix `f4120e9e` has14 real tests.
Staging62 retains33 exact dependencies and verified service-user Settings:
operations API=true, module platform=true, module execution=false, OIDC=false,
WorkTime=false. API215811/ticks78259783 and worker215868/ticks78260117 run as
UID999/GID988 from the qualified release with `/usr/bin/python3.12`. Same PG16,
Helpdesk736/schema151/PID186923 and the Root-verified current Nginx213268 remained
unchanged across this upgrade. Historical Nginx119884 is not continuity evidence;
its earlier restart cause/actor remains UNKNOWN.

Windows158 source `9423d9c` has actual fresh read-only native READY evidence:
local processes stable for 98.508769s; the same authenticated Gateway session across
70.298344s of server samples advanced last-seen by 90.027236s. Receipt `ac83bb20`
and Endpoint documentation commit `118ff` retain the historical-WSS caveat and
source/IP-attestation limits. This does not close notification, 20-minute or
real-user SSO acceptance. ALT `.210` has native 158 packages; its authorized
singleton 158 rollout now reports COMPLETED/APPLIED at 03:58:58 UTC with post-restart
handshake confirmation and a new Gateway session. Normal UI at04:04 UTC now shows
COMPLETED/APPLIED1, errors0, working0; its later APPLIED screenshot is distinct
from the earlier assignment-only receipt. Actual bounded native acceptance now
verifies selected Core158/source9423 and all 98 manifest files; host processes
stable for 70.133513s, same Gateway280.288251s/last-seen270.008612s. Current protected
four files match across the on-host window ONLY; raw pre-OTA baseline is unavailable,
so historical exact continuity is unverified. Receipt `d6c3c706` and Endpoint
report commit `c9421b42` retain 20-minute/notifications/real-user SSO/crash-rollback
limits. Production update-admin authentication was available at the earlier
user-login snapshot; it has not been revalidated on October28. Staging
genuine admin login/read-only UI passed; owned WSS and mutating integration remain pending.

Keycloak failed candidate OID 20856 retains the original UUID/OTP. Actual run3/v4 ended
in an unknown refusal; run4/v5 refused `PrivateRuntimeListenerNotLoopback`;
run5/v6 refused `PrivateRuntimeUnexpectedClusterSocket`. Those reconciliations
verified all 101 candidate tables unchanged. Later run6 reached the browser-cookie
gate, then refused `PrivateRpcReplyMissing` after changing seven tables in 20856;
that failed database is preserved and cannot be retried or reused as pristine.
Schema/sequences and UUID/OTP remain exact; browser positive/negative/revocation
and final17 acceptance proofs are absent. No semantic drift or cause is inferred.
Canonical PIDs/OIDs stayed unchanged, private processes absent and private ports
free. Narayana V3's isolated library probe PASSED: default `SocketProcessId`
opened one loopback listener, `MBeanProcessId` opened none and returned the native
PID. This does not attribute prior candidate sockets or qualify Keycloak runtime.
One actual fresh preparation and independent metadata review passed: candidate
`keycloak_recovery_20261027_2190f3d5`, OID 22159, all 101 original tables, schema/
ACL/sequences and UUID/OTP exact. Old failed20856 and all six old catalogue entries
were preserved (catalogue now 7). Preparation metadata was independently accepted;
semantic review/private qualification remain HOLD. Subsequent run7 recorded
positive original-browser initial and SSO callbacks, then RecoveryRefused /
`UnclassifiedRefusal` in `purge_restored_sessions_master_last` before any
`session-provenance-before.json`; exact cause UNKNOWN. OID22159 now has eight
changed tables and is forensic evidence, NEVER a pristine retry candidate.
Independent `OwnedCandidateStopConfirmed` cleanup/reconciliation found owned
PIDs347374/347618 gone, all private ports free, public services unchanged and
both candidate identities/original UUID/OTP exact. No purge completion, revocation,
negative-browser, final17 or public-switch acceptance follows. Browser proxy run3 passed all 3 fake-owned
loopback cases in44.818s with Node controller source `518fec7e`; first two HOLD
runs retain1pass/2fail each. The original150s deadline and owned cleanup held.
This is isolated browser transport evidence, not private Keycloak qualification.
Future recovery gates remain held; failed22159 and failed20856 must be preserved.
One further fresh preparation passed independent 21/21 checks: candidate
`keycloak_recovery_20261027_82e14168`, OID 23462, all 101 original tables/schema/
ACL/sequences and UUID/GUID/OTP exact. Catalogue grew from 7 to 8; both earlier
forensic databases, all 29 old trees and one valid new forensic backup were preserved.
Then ONE v9 master-only probe failed at `TokenConstructor` /
`CandidateTokenMalformed`: unverified token-shape flags for bounded JWT/object/
IAT/EXP/private18449 master issuer/admin-cli/remaining lifetime>=45s were true;
`canonical_sid=false` and `signature_verified=false`.
No realm GET, session inventory, purge, AD or browser phase was entered. All 8
cleanup flags and independent 05:57:42 reconciliation passed: no private processes,
group members, listeners on three private ports or candidate PG connections;
public state and original UUID/GUID/OTP unchanged. OID 23462 is now MODIFIED forensic
evidence, NEVER pristine or retryable, alongside 20856/22159. This narrower SID refusal does not establish
the cause of run7's unclassified purge refusal.

Pinned upstream 26.8.1 generates 18 random bytes as 24 unpadded Base64URL ASCII
characters; the local UUID-only SID restriction is a confirmed source contract
defect. One stopped-DB aggregate found 18 master-bootstrap online IDs, all canonical
24-character Base64URL; UUID/other/null counts were zero. It cannot bind the discarded former JWT to any row. The former
JWT/SID format remains unbound. The subsequent SID source fix is committed as
`ef6d298ffcf6f42841d4d0533aea015e7004a365`; it did not change scope/openid/lightweight
configuration. A new preparation24765 passed independent 23/23 checks with all 101
original tables/schema/ACL/sequences/UUID/OTP exact at preparation. ONE v10
master-only diagnostic then completed one login, one GET and exact SID count=1,
all 6 inventory and 8 cleanup checks. This is narrow master-path success only,
with `signature_verified=false`; no AD/browser/purge/identity API/full private
qualification or public switch. Fourth24765 is now MODIFIED forensic evidence,
NEVER pristine or rerunnable; all four consumed databases remain preserved.
Fresh-preparation v4 subsequently ran ONCE: candidate
`keycloak_recovery_20261027_beb3f1f0`, OID26068, catalogue9→10, all101 original
tables/schema/GUID/OTP exact at preparation; independent25/25 checks passed,
preserving all four old forensic databases. Run8 controller source passed262
tests; its three-character encoding fix is frozen at `d489902f`, integration
`fd833c31`, with executable pins unchanged. Three protected Windows buffers
passed actual hash/ACL checks, and Root's readonly pristine/archive/config/
capacity preflight passed before ONE full native qualification.
Run8 completed as `QualifiedUnreviewedDriftHold`, final17 canonical hash
`056211bbe95f69ccaa138d5b9bba41d1f20b46146e0464d6e133800fe6121476`.
Independent .19 checks passed34/34 plus8 cleanup checks, with local Windows
ACL/result and zero-handle observations. Local token `signature_verified=false`
remains explicit; separate actual same-token authenticated200→401 proof exists.
The nonce transcript was not independently reconstructed: exact source and
ordered receipts support that scope. Saved81bb evidence includes reconstructed
safe output9f141 from executed tool output, NOT exact raw stdout; its provenance
precision addendum is saved as `provenance-correction-v2.json` (`36803dfa`),
freeze `5276ea72`; it documents key/trace metadata corrections without changing
the retained v1 closure, result values or rerunning native checks.
Candidate26068 is now preserved post-qualification forensic evidence, not pristine,
not rerunnable and not promoted. Its10 changed tables plus12 historical/current
tables remain semantically unreviewed. No public switch, MFA, AD-disable or real
OS-idle acceptance follows from the private qualification.

Semantic v1's installed native inspection refused its schema pin; a bounded
diagnostic reported `NativeDatabaseOwnerOidSchemaMismatch`. One repeatable-read
metadata check confirms the original golden matches default user/public context,
catalog-only does not, and only constraints deparser presentation differs. No
baseline waiver, expected-hash replacement or semantic approval follows.
Semantic v2 adapter `f7a72298`/freeze `d3cc2d26` binds catalog parse context and
CASE-dependent runtime deparser context: 50 Root tests plus independent installer
review17 equivalent passes. Actual static install validated all5 protected files'
hashes/modes; ONE native --inspect completed with transport0/stderr0. Original
audit101/schema binding is exact. Removed2 rows classified
`ExpirationRealmLoginFailure` with numeric, timestamp-upper-bound and nonnegative
version checks; Added is `SourceUnavailableHold` because the current targeted
ledger differs, with current full101 historical match false. This proves the v2
deparser correction natively; the hold is a source-ledger guard, with no semantic,
pairwise-fields or switch approval.
Historical Added scratch v3 subsequently matched BOTH sealed realm/server_config
Counters exactly before classifying two Added `ExpirationRealmLoginFailure`
occurrences. Source35a1b114/freeze2b33b3c2 passed53 Root tests and focused independent
delta review. One native run completed; independent read-only postcheck found PG16
shut down, distinct system ID, no scratch PID file/process/socket/TCP listener,
free recovery lock and unchanged six canonical units/controls/forensic metadata.
All15 commands returned0;440 discarded stderr bytes have unknown semantics, so
no warning-free claim. V2's pre-initdb missing-output-option failure and its cleanup
scan refusal remain preserved; v3 fixed only `--file=-` and membership-first scan.
Receipts: `root-historical-v3-run-result.json` and
`root-historical-v3-independent-postcheck-v2.json` under the semantic-drift-review
evidence root. Pairwise fields, global semantic/full101 and public switch remain
unproved. The next source-only work compares the two exact historical sides
inside a separately gated new scratch; no consumed namespace is rerunnable.
That separate pairwise gate subsequently PASSED: both historical sides' two
Counters matched in one own PG16 database, both keys/three columns matched, only
value/version changed, and both timestamps/versions advanced. One-step versions
count0 does not attribute a single writer invocation. Entry1e4fac98/base31de1ee6/
freeze449768f3 passed24 Root tests and focused source/transport/receipt reviews.
Independent stopped-cluster/namespace/socket/lock/canonical/backup-pin checks
passed;22 commands returned0,715 discarded stderr bytes remain unclassified.
Receipts `root-pairwise-v1-run-result.json` and
`root-pairwise-v1-independent-postcheck.json` prove narrow
server_config_pairwise_proven=true; global semantic/full101/switch flags remain
false. Next source-only work checks availability of BOTH full101 historical row
multisets before reviewing the remaining table changes. Read-only archive type
discovery found equal101-table/625-column layouts, five timestamp-without-time-zone
columns and one OID column (`cluster_event.event_data`); both pinned ledgers have
zero cluster_event rows. No archive DDL/SQL/restore was executed by that discovery.
The separately reviewed full101 availability gate then PASSED. Actual archive-parser
preflight accepted both101/625 layouts (schema38555B/minimalDDL26640B each). One new
own-PG run matched all202 original/historical row-multiset guards simultaneously
with202-table/1250-column metadata and empty OID-table checks. Freeze43bd5922 passed
27 Root tests and focused source/transport/receipt reviews. Independent PG shutdown,
namespace/socket/port/lock, canonical-resource and dump-pin checks passed;22 commands
returned0,715 discarded stderr bytes remain unclassified. Receipts under the same
evidence root: `root-full101-v1-preflight-result.json`, `root-full101-v1-run-result.json`
and `root-full101-v1-independent-postcheck.json`. Only full101_source_rows_match=true;
schema/ACL/promotion/global-semantic approval does not follow from minimal replicas.
Both historical datasets are now available for field review of all12 changed tables.
The separate qualified-final export v2 then PASSED for forensic candidate26068:
whole inventory/schema/ACL/sequence JSON equalled the pinned final golden INSIDE
the exporting read-only PG snapshot; pg_dump used that same snapshot, and a fresh
read-only check matched again afterward. Dump454892B SHA
`add83bd1224cd9edea3ee332b054ea236aef8d86d776cfe5e1bb82e665bdf69a`,
protected context SHA401627a6, producer freeze9ea7d917;48 Root tests passed with
focused source/transport/receipt reviews. Four new warnings matched the exact
55-byte /dev/null password-file message; independent postcheck matched one more.
This does not reclassify old715-byte discarded output. Independent file/header/
TOC/context, live forensic golden, zero-other-connection, owned client/backend,
lock and canonical-resource checks passed. No JVM/restore/public switch occurred.
V1's pre-consume TOC refusal and Root's corrected checker-directory lookup remain
preserved; no export replay or row-baseline replacement. Receipts:
`root-qualified-export-v2-{preflight-result,run-result,independent-postcheck}.json`.
The three-source batch then restored all three pinned archives in its own PG16:
all303 row guards,303 tables/1875 columns and empty OID tables matched in one
read-only transaction. Freeze94ff2151 passed40 Root tests plus focused source and
transport reviews. Final original credentials/users/attributes/role edges and
server_config are exact; basic-scope additions, LDAP retention values, notBefore
advances and exact seven source-defined realm defaults passed their predicates.
Historical identity replacement is diagnostic only. Mapper predicates and
audit/event/session classification remain HOLD: no actor or semantic approval
was inferred. Source inspection found that pinned canonical_mapper permits an
absent false default for an existing mapper; actual cause awaits a new bounded
predicate proof. Original v1 receipts and all raw guards remain immutable.
Independent postcheck passed:29 successful commands, stopped PG/no owned namespace,
sockets or locks, all three dump pins and canonical resources unchanged;990
discarded stderr bytes remain UNKNOWN. Receipts under the same evidence root:
`root-three-source-v1-{preflight-result,run-result,independent-postcheck}.json`.
All v1 producer semantic/full101/promotion flags remain false; public switch did
not occur. New v2 freeze537ec045 passed55 Root tests and one focused delta review.
Its separate one-use run matched all303 original row guards and all22 field/shape
rules, with zero unclassified additions/removals. Actual diagnostics prove one
original mapper without userinfo.token.claim and two added exact-five mappers on
each side. The23 removed user/client session pairs have closed local/flag/realm/
user/client links and no orphan/survivor/unsupported representation. Existing
audit/event rows remain exact; additions prove shape, not authorship/content.
Independent postcheck again passed29 commands, PG shutdown, zero owned resources,
all three dump pins and unchanged canonical resources;990 stderr bytes remain
UNKNOWN. V1 refusal and raw guards/receipts were not modified. New receipts:
`root-three-source-v2-{preflight-result,run-result,independent-postcheck}.json`.
A separate read-only canonical comparison against fixed f92 found structure and
100/101 tables exact; only the two server_config rows differ. No new baseline or
DB writes; owned client/backend gone. This snapshot is not a fresh switch gate.
Root's bounded `root-candidate-semantic-review-decision.json` (b4e09b05) approves
the exact sealed final candidate's field semantics for promotion PREPARATION;
independent review confirmed its six evidence hashes and limits. Producer flags
stay false. Public switch still requires an isolated atomic rename/rollback
rehearsal, fresh quiesced current/candidate guards, full forensic backup and durable
one-use journal. Public provider/MFA/AD-disable/application acceptance is pending.
The first separate dummy rename rehearsal (freeze0df32cb5,29 Root tests and focused
source/transport reviews) stopped in prepare_fixtures with
UnclassifiedSqlClientStderrHold, before any of its six cases. It was consumed once
and is not retryable. Source inspection found superuser-only logging PGOPTIONS
also applied to the nonsuperuser dummy role; that is a source hypothesis for this
failure, not a reconstruction of its discarded stderr. Independent failure-only
postcheck passed:9 commands, interrupted psql record8 with247 stderr bytes, total
412 discarded stderr bytes still UNKNOWN, PG shut down, namespace0, socket/lock
gone and six canonical resources unchanged. Receipts:
`root-promotion-rehearsal-v1-run-result.json` and
`root-promotion-rehearsal-v1-failure-independent-postcheck.json`. A source-only v2
plan will test old versus corrected role options in a new namespace, preserving
normal role privileges and the inherited private server logging policy. Public
switch, backup/quiesce and owner grants have not occurred.
Rehearsal v2 freeze7ea48bf2 passed49 Root tests and focused source/transport
review. Its one native run proved old role options rejected, corrected role
connected, inherited none/panic/panic logging and unchanged privileges/catalog.
It then stopped in run_cases / OwnedUnixListenerAmbiguous with cases0; all six
rename cases remain unexecuted. Independent failure postcheck passed21 commands,
one classified startup/code2, other commands0, stopped PG/no owned resources and
unchanged canonical six resources;1072 total stderr bytes are not retroactively
assigned to the old412 bytes. Current canonical /proc metadata, without a SQL
connection, shows one main-PID-owned listener with flags65536/type1/state1 and no
connected pathname rows at that observation. It does not reconstruct the failed
private socket snapshot. Linux primary source distinguishes listening/connected
entries by accept flag; source-only v3 preserves inode ownership and will verify
the held-client before/during/after case. V2 is consumed and not retryable.
Receipts `root-promotion-rehearsal-v2-run-result.json` and
`root-promotion-rehearsal-v2-failure-independent-postcheck.json` remain HOLD.
The human selected the permanent SSO owner; one enabled AD record matched the
current Windows SID. No owner grants were written; MFA enrollment and bootstrap
removal remain pending. Access identifiers/credentials are not part of this plan.
Audit DB 19553 matches all 101 ORIGINAL row multisets;
only relation-owner/database-ACL structural differences are accounted for.
The historical12-table replacement is diagnostic, not an identity/grant decision
or a candidate eligible for promotion. Existing source
uses an inclusive LDAP filter, removeInvalid=false and NO_CACHE; upstream MSAD
always reads UAC. Live public configuration/AD-disable behavior is not proved;
preserve original UUID/OTP without reset or re-enrolment.

The user explicitly approved `.118` +10GiB. Fresh v6 capped backups ran 03:54:44–
03:54:51 UTC and both real PostgreSQL16.15 SCRAM restores completed at 03:55:57 UTC;
all nine artifact hashes/ACLs/provenance and owned cleanup passed independent
review. Root's one-shot absolute15103-extent Apply passed at 03:58:49 UTC. Independent
read-only reconciliation at 04:00:15 UTC verified LV and ext4 both 63346573312 bytes
(previously 52609155072), exact UUIDs, available 16672423936 bytes, unchanged
application source/config/PIDs and strict HTTPS. The consumed exact-command
marker is retained: no second Apply/retry. Old expired v5 evidence/lease were
preserved and not reused; production `.19` storage was not touched.
After staging candidate installation, last observed free space was 16536801280 bytes.

Production Endpoint62 had a P1 permission defect: source0666/directories0777
from its Windows-produced archive/runbook. Root's metadata-only repair completed
04:41:02 UTC; independent 04:42:29 verification confirms 373 nodes (299 qualified,
74 cache) root-owned0755/0644, 12 necessary cache ownership changes, 373 intent/
completion journal pairs and zero currently open writable descriptors. All 265
archive files' bytes/mtime/inodes, 5208 venv nodes, selector and service PIDs314437/
314438 stayed unchanged; strict TLS health200. No exploitation or historical
absence-of-writes claim. Immutable old archive `d6df0a87` is retained. The five-file
producer fix is committed as `f4120e9e999dd236dce7a47c53df98b84136edea` with
14 real regression passes. The immutable old archive was not repacked or redeployed.
Production Helpdesk6cca's audited0555/0444 release remains unchanged.
Windows `.120` remains untouched/HOLD except approved passive maintenance
collection; staging Endpoint genuine admin UI acceptance now passed.
Existing accounts were not changed; no reset, SSO grants, manual sessions or bypass. No handoff, claims, campaigns, real tickets or
diagnostic mutations were performed on `.120`. Keep all A–F live acceptance gates unchecked.

Next steps: complete semantic review of
the private qualification/current drift without retrying any forensic candidate;
finish independent promotion review under a new reviewed gate before any public
switch or new AD-disable window. The canonical staging39→42 upgrade is complete;
next complete the separately owned WSS test and mutating integration acceptance.
The authorized new-admin genuine login/read-only UI passed; current tab3 is
staging `/admin`, authenticated. Earlier rejected credentials were not retried. The earlier operator-counts amendment/preparation evidence
below is historical: the helper passed72 Root source tests and was later used for
actual COUNT-only repeatable-read readiness before/after quiesce. A native PG16 publicVALUES fixture passed OID
casting/count tests with no application rows or readiness counts read. The actual
identity observer1d78 was statically installed, then --discover refused; bounded
705 diagnostics stopped at protected_file:170. Fixed lstat found legacy3e release
dirs0777/files0666 owner0 while env/unit metadata was safe. Full243-file readonly
audit source `fe5f494e`/collector4e55 has26 tests and design approval. Root's actual
read-only audit `faa21567` verified all243 source files, no missing/mismatched/extra
source paths, 275 root-owned nodes needing chmod (32 directories0777 and243
files0666), 60 opaque cache nodes already0755/0644 and4200 unchanged venv nodes.
No deployed code/SQL/private control contents were executed/read by that audit.
The reviewed chmod-only repair then completed at07:49:22UTC:275 source nodes,
60 caches and4200 venv nodes unchanged, all three writer scans zero. The retained
v1 before-snapshot refusal changed zero nodes; its only drift was the `/etc`
ancestor timestamp pair. Reviewed v2 accepts only the exact old/new observed
pairs, retaining the original audit and target list and every other comparison.
Root's reviewed post checker at07:49:53 verified all4535 nodes and555 journal files,
including275 intent/done pairs. Evidence: `root-repair-v3-apply-result.json` and
`root-repair-v3-reconcile-result.json` under the legacy-permissions evidence root.
Actual identity discovery and same-postmaster binding now passed: PG16.15,
schema39, uniform staging DB/table owner and nonsuperuser application role;
TCP5432/Unix socket belong to the same stable local postmaster. Root-approved
native pre-counts passed: blocking/inflight/unknown/inconsistent0, no enabled
campaigns/live claims, durable89 (82 context +7 steps), other DB backends6 before
quiescence. That89-row snapshot is historical and grants no HTTP authorization.
Reviewed Task2v3 freeze `c163728af0235b5e1481d225936fa3cf7246f46fdcdc99695632787b01e02f8e`
had22 focused passes and then native preflight/quiesce/separate switch PASS.
Preflight observed durable88; fresh quiesce observed90→90 (83 context+7 steps),
all bucket deltas0, blocking/inflight/unknown/inconsistent/claims/campaigns0 and
all other DB backends0 after stop. Queues were preserved. Fresh Endpoint-only
PG16 dump11067144bytes, SHA256
`14c91bd7b1f890da3b9412038ff0c42a0dcda07a53ab9cf4139aaa9a2c743c0a`,
passed pg_restore-list/SHA and postgres0600/private0700 checks; this NEW dump was
NOT restored. Earlier v6 restores concern a different historical dump.
The immediate post-upgrade snapshot had schema42/71 public tables,19 new owned
tables and2 immutable triggers; its2 local admins were unmigrated and confirmed
identity/employee-session/WorkTime event/state rows were0. That two-admin snapshot
is historical. Strict HTTPS health200, all3 Console files exact,2 unauthenticated
admin401 and5 disabled404 checks passed. Later user-authorized additive creation
of the missing admin used canonical Argon2/AdminUser/audit; existing_accounts_modified=false,
without reset, SSO grants or manually minted sessions. Genuine browser login and
read-only dashboard/devices/updates/audit passed:19 devices,7 releases,errors0;
admin.created and normal admin_session audit entries were visible. Some historical
device username fields contain U+FFFD; they were retained without correction or
inference. Historical saved-login rejection remains preserved; it was not retried.
Owned WSS, mutating integration, SSO/MFA and A–F acceptance remain open.
Admin receipts under `C:/Temp/endpoint-sso-staging-20261027`:
`admin-create-authorized-result-20261028.json`, `admin-created-browser-acceptance-20261028.json`
and `admin-console-readonly-acceptance-20261028.json`.
Safe Task2 receipts: `root-task2-v3-{preflight,quiesce,switch}-result.json`,
`root-task2-v3-postcheck-result.json` and `root-task2-v3-browser-readonly-result.json`
under `C:/Temp/endpoint-sso-staging-20261027/stage-release-plan`.
Complete the six Helpdesk receipts,
owned lifecycle, Windows gate and real installed SSO/notification acceptance.
Current evidence: `docs/superpowers/plans/2026-10-27-sso-worktime.md`. Preserve
unrelated files and retained failed/partial receipts. The task remains incomplete.

## Historical early implementation checkpoint (superseded)

The following initial observations and next steps are historical; the checkpoint
above governs current versions, publication, recovery and evidence freshness.
At that earlier checkpoint, reviewed product changes
were implemented; independent final security review found no P0/P1 and two P2
issues. The shared identity-service budget and paginated explanation queue are
now corrected with focused regressions. Helpdesk current focused PostgreSQL
38 passed, previous broader PostgreSQL95 passed; updated no_db identity/harness
51 passed. Full frontend890 passed/2 unrelated FormsBuilder failures, focused
file rerun5 passed; full no_db1686 passed/2 failures: new-table cleanup assertion
fixed and verified, unrelated subprocess-start timeout passed on focused retry.
These results are NOT a green full release gate. Workspace verifier passed.
Endpoint current PostgreSQL76 passed; UI68 unit/14 browser; native notification
source smoke returned Later. Keycloak import/bootstrap succeeded after reviewed
permissions/build-option/export-shape repairs; dedicated service now UP and
verified corporate-CA HTTPS discovery200. Clients remain disabled pending pilot.
ALT192.168.101.210 is accessible as osn-admin, WorkstationK11.4, Agent3.2.127,
active domain user session; local Windows Core149 still requires full Setup157.
Next: freeze candidate commits, full CI/release evidence, build/sign Windows/ALT157,
then separately deploy applications and run real AD/OIDC/device pilot. Do not
claim installed/published157 or completed live SSO/WorkTime acceptance yet.

Goal: implement the supplied six-stage A–F ecosystem spec with independent
subagent review and focused verification at each stage. User authorizes both
repositories, Endpoint server deployment, separate agent update, Linux test
machine and local domain workstation validation. No fleet rollout, bulk AD/GPO
changes, forced account migration or organization-wide personnel monitoring.
Design: docs/superpowers/specs/2026-10-27-sso-worktime-design.md. Execution plan:
docs/superpowers/plans/2026-10-27-sso-worktime.md.
Current State: Helpdesk starts at6cca48e5 on codex/ui-support-001 (includes main
plus20 existing fixes). Endpoint implementation is latest-main78d24e9 isolated
at C:/Users/admin-2/Documents/endpoint/.worktrees/sso-worktime-20261027 on
codex/sso-worktime-20261027; preserve original dirty outdated checkout.
Decisions: RegistryPerson is canonical; retain UiUser keys; exact issuer/sub
and canonical ADGUID require explicit confirmed binding; separate employee/admin
cookie sessions. No username-derived technical attribution; verified temporal
device/account mapping required. Authlib1.9.1, opaque BFF sessions, upstream
introspection failclosed, explicit MFA assurance and per-application grants.
Next Steps: finish logout observer attribution regression, freeze reviewed
Helpdesk/Endpoint feature commits, run release gates, configure isolated
Keycloak realm/LDAPS pilot accounts, deploy compatible applications and build
signed157 agent Foundation/Core. Then installed Windows/ALT acceptance.
Verification: initial GitNexus group status checked (Endpoint index1behind),
source identity reviews complete; DLP regression reproduced technical-admin
list/detail200 before explicit grant guard, then test passed after403guard.
AD-MAIN inventory0Keycloak/java and no sso/keycloakDNS. User instructed existing
KC check on admin-2@192.168.100.11, then separate .19 deployment if absent.
Infrastructure: corporate CA located on.5, pinned to approved publicCA. Generated
nonexportable3072RSA machineCSR onAD and issued exact AD-MAIN.sosnadmin.local
ServerAuth certificate serial1005; installed and refreshed LDAP cert without
reboot. Verified from.19 TLS1.3+chain+hostname. DNSsso->.19 inAD; user added
routerDNS, verified server/localresolution. Keycloak26.8.1 installed STOPPED,
independentPG16/keycloak5544online, configroot:keycloak0640, mainPG5432 and
Endpoint/Helpdesk services remainactive. Disk12GiB. Infrastructurecommits
132aa6e79e88a9d397d2b526647dca974b17ca95,
7bc49c160bef52d88b6c00d1c16d6d489c494aeb,
a99cf6e298ced146a898b1621231c28a358c26f7.
Verification: latest Helpdesk focusedPG95pass2deselected +actualprivateCA TLS;
Endpoint combinedPG71pass including concurrenttimesheet versions/immutability;
UI Endpoint68unit/14Playwright; Helpdesk67focusedunit/3Playwright. Independent
reviews reproduced/fixed stalepermissions/MFA/breakglass/refresh/logout, partial
coverage/history/annotations, DLPstringmodes/pureHRapproval, WindowsABI12/160.
Companion143pass6skip; addedleasefencing/presentauthorization/backlogprogress,
current schedules andfreshHelpdesk identity; nativeinstalledacceptanceremains.
Handoff: product code remainsuncommittedpendingfinalgates; broadEndpointtests
running (agentendpoint_broad_tests), observerlogoutfixhelpdesk_stage_a,
ADpilotprovisionhelperkeycloak_infrastructure. OriginaldirtyEndpoint untouched.
LocalPCactualCore149/installerprovenance79 requires signed157Setuppreflight;
buildPython312/PyInstaller6.22.3/WiX4available,codesigningcertprivatekeyinstore.
OldALTips.162/.70unreachable; user gives .210 own-admin, checkingpasswordSSH.
Context7quotaexhausted officialdocsfallback. No agentupdateorfleetrolloutyet.

# 2026-10-26 Full CI and publication

User authorized full isolated-PostgreSQL CI, fixes, commit and push after checks.
Branch codex/ui-support-001 was synchronized with its origin tip fee8268c.
Precommit gate runs in a dedicated local snapshot because bundle generation
requires committed/clean frontend inputs. The user branch remains uncommitted
until that gate passes; final exact-HEAD CI is required again before push.
First attempts stopped at clean-source guard and then exposed a launcher
UnicodeEncodeError under redirected legacy Windows output. Fixed outer CLI
stdout/stderr UTF-8; ASCII/CP1251 regression tests pass (runner18).
Full runs exposed Windows forced-checkpoint cleanup latency (176s;103s sync)
and raw disposable-DB credentials in pytest CI/JUnit diagnostics. Fixed: scoped
Windows DROP90/95s budgets; discarded cluster fsync/full_page_writes/synchronous_commit
OFF; redaction before output and structured report sanitization, with interrupted
child stopped first. Policy flags, short secrets, typed JSON/XML, SHA and paths
have regressions. Focused evidence: CI runner41, wrapper19, DB harness46+6,
actual role/concurrency9; independent review has no remaining findings.
Precommit snapshot a8c11aacc3bca3a9d54f68866e92178ecf63b2f8 passed18/18
fullgate:881 frontend,165browser without retry,304scripts,1660server no-DB,
1manual Endpoint module skip,6migration,375webAPI/384tickets/90observer/29runtime.
Green artifact validator accepted; no shared DBfallback; ownedcluster stopped
and removed. Documentation/evidence table refreshed. Publication procedure:
12 atomic Conventional Commits with per-area focused checks, exact-HEAD fullCI,
then normal push without history rewrite. Exact commit/files/check receipts and
final remoteSHA are recorded in artifacts/review-20261026-publication.json and
the final response. Preserve preexisting untracked scanner/design/tmp artifacts;
production/staging remain untouched.

# 2026-10-26 Isolated PostgreSQL acceptance and test review

Goal: configure repeatable local PostgreSQL, execute pending real concurrency/
role-change acceptance, review tests, and fix confirmed findings.
Scope: disposable loopback-only PostgreSQL16 in ignored .run; no system service,
production/staging connection, shared database or deployment. Runtime credentials
are generated per run, redacted and passed only through child environment.
Implemented: verified EDB16.15 runtime; scripts/run_with_local_postgres.py creates
and stops its owned cluster. Harness creates/drops pc_support_test_* via explicit
local TEST_DATABASE_ADMIN_URL. Current-user-only ACL handles Windows restricted
PostgreSQL token; control output uses a file to avoid inherited pipe EOF waits.
Test review fixes: real pg_blocking_pids observation replaces timing-as-proof;
reversed bulk concurrency; full cleanup and real HTTP200/403/401 for token roles;
strict browser API allowlist; stale catch/finally, ABA upload/send, draft-reset
coverage with five sensitive in-memory mutants.
Verification: PostgreSQL acceptance9 passed, expanded regression29 passed,
then final9 passed again using the completed process-tree wrapper. Two deliberate
in-memory PostgreSQL mutants failed as expected; normal sources stay unchanged.
Server no-DB1656 passed/1 skipped; scripts293; focused frontend68; browser5;
runner lifecycle16; inventory369 files/0 issues; workspace/diff checks passed.
Handoff: complete; all owned clusters stopped/deleted (run directory empty).
Keep prepared PG16.15 binaries in ignored .run for repeatable future runs.
Previous review changes/untracked work preserved; no commit/deploy.

# 2026-10-26 Project review and confirmed defect remediation

Goal: review the current Helpdesk project, fix reproduced defects, remove proven
unreachable legacy code, and verify the combined result. User authorized local
code changes. Preserve unrelated untracked files and deployed services.
Scope: server authentication/authorization, ticket lifecycle and attachments,
webapp session isolation and asynchronous ticket actions, retired module helpers,
project scripts and regression coverage. No dependency additions or deployment.
Constraints: current source and tests override the older indexed branch;
GitNexus group status is healthy for its tracked revisions. Context7 lookup was
attempted but its monthly quota is exhausted; use installed APIs/official docs.
Baseline: workspace verification passed; server no-DB 1542 passed/1 skipped;
frontend 847 passed; scripts 277 passed. Static F821 check found retired module
helpers plus a missing SQLAlchemyError import in inventory error handling.
Next Steps:
- [x] Fix stale token roles, DB cooldown/memory fallback and WS replay/delivery ACL.
- [x] Isolate query/mutation caches across authenticated identities.
- [x] Guard late upload/send results and retry failed read acknowledgements.
- [x] Fix assignment capacity/bulk lock order and attachment authorization/cleanup.
- [x] Remove unreachable module-administration and support-workspace code.
- [x] Replace quadratic email validation and prune generated verification inputs.
- [x] Review combined diff, docs/CODEMAP and regression/browser evidence.
Verification: server no-DB1655 passed/1 skipped; frontend877; scripts277;
fresh TypeScript/build;34 fixture browser cases; F821/static inventory0 errors;
workspace verification and diff-check passed. Independent review found no
remaining actionable issues. See docs/PROJECT_REVIEW_2026_10_26.md.
Handoff: local review/fixes complete; no commit/push/deploy. No configured
isolated PostgreSQL connection: real DB concurrency and role-change acceptance
authored but not run. Ambiguous upload commit retains blob for reconciliation;
WS per-frame authorization adds DB work. Production/staging were not changed.

# 2026-10-19 Unified queue and restored inspector

Actor: support/admin. Primary job: choose an appeal and work in chat. Secondary:
full-list navigation and contextual inspection. Archetype: list + conversation +
inspector, with drawer fallback. User explicitly requested one reversible queue,
full-list access/resizing and the retained right panel. Implement within existing
repositories, state, routing and inspector; retain roles, ownership, FSM/SLA,
capacity and closure policies. No production scope or data migration.
Implemented: TICKET_QUEUE_MODE, global staff access/candidates/notifications,
common new-ticket routing, partition command guards, mode projection/settings;
full-list header action, persisted pointer/keyboard resizing, shared rich inspector.
Checks: frontend847; server no-DB1542 passed/1 existing skip; build;13 fixture
browser flows at1366/1440/1920/390. PostgreSQL6 plus final focused5 passed
(unified/partitioned scope, active-role/load guards, concurrency, ownership and
common routing/auto-assignment policy). Final routing policy PostgreSQL/unit6
passed: retain priority, SLA and approval on new and existing tickets. Configuration
helper2 passed. Review:
source and docs checked; retained inspector move verified separately from its
small semantic changes. GitNexus tools unavailable; source boundaries verified.
Next:
freeze candidate, exact-SHA full CI, canonical staging deploy, installed acceptance.
Leave staging running. Preserve unrelated untracked work.

# 2026-10-19 Support Messenger and take availability

User selected reference 1 (Messenger) and authorized implementation, verification
and isolated staging deployment. Preserve canonical queue membership, assignment,
FSM, SLA, public/internal privacy, attachments and all additional tools.
Implemented: readable bubbles, sender/date/time hierarchy, anchored composer,
Ctrl/Command+Enter, scroll preservation, collapsed structured description; shared
server take availability and specific membership/capacity errors. No dependency
or migration. Existing admin is outside the affected queue; retain that policy.
Verification: no-DB server 1537 passed / 1 existing skip; frontend 846 passed;
PostgreSQL 3/3 (concurrency, persistence, queue/detail/command denial parity).
Next: finish responsive visual checks, freeze candidate, exact-commit full CI,
canonical staging release and installed browser acceptance. Leave staging running.

# 2026-10-19 UI-SUPPORT-001

Goal: everyday support queue, compact three-area ticket and clean conversation.
Scope: existing TicketListPage, typed support APIs and canonical workflow only.
Constraints: preserve FSM, audit, internal visibility, SLA and closure policies;
no dependencies, production deployment or real-ticket mutations. Preserve unrelated
registry branch and untracked work. User approved the reference-based approach.
Decisions: five simple filters, explicit take-in-work through status/in_progress,
public reply guarded by status/ownership under the ticket lock; advanced functions
remain reachable. Use existing state, mutations and design primitives.
Current State: implemented on codex/ui-support-001 from main 520b6218. Existing
advanced modes are retained; shared dialogs and typed mutations are reused.
Next Steps: frozen-candidate full CI, then draft PR. No production deployment.
Verification: workspace sanity and diff check pass; frontend suite 843 tests;
server no-DB 1532 passed, 1 existing skip. Fresh build and focused browser 13/13
cover simple 1366/1920/390, existing advanced modes and normal-shell navigation,
with synthetic fixtures. Source workflow PostgreSQL concurrency 3/3 passed through
an owned staging tunnel, now closed. The broad staging API/DB selection exceeded
its runner limit; its owned process was stopped and it is not counted as green.
No deployed service or real ticket is changed. Full CI must bind to the committed
candidate. Final regressions cover assignment permission and internal event tabs.
Handoff: task active through CI/PR; preserve unrelated untracked files.

# 2026-10-18 Build answer branches from an empty decision

Actor/job: an administrator starts with only a yes/no question connected to a
decision and builds a separate next step for each answer. Live staging reproduced
the dead end: target-first branch creation offered only the ancestor question,
which is a forbidden cycle. No answer editor appeared before a target existed.
Scope: show incoming question and typed answer outputs on the node and inspector;
create a new step plus conditional transition atomically, or connect an existing
target. Separate sibling creation from insertion into an existing transition.
Preserve existing rules/processing, bounded undo, cycle guards, unknown/fallback
semantics, canonical server execution and schema/API contracts. No dependencies.
Verification: live RED saved in an owned unpublished draft. GREEN: frontend832
(Studio191), fresh TypeScript/Vite build and eight fixture-browser cases at1366/1920,
including two-node startup, typed false, independent siblings, undo/redo, save/reload
and real answer/route-handle drag with processing metadata retained.
Independent review, exact-candidate staging acceptance and hosted CI remain in the
candidate receipt. Preserve user maps and leave authorized staging running.

# 2026-10-15 Connected question choices in condition rules

Actor/job: an administrator builds a question-to-condition route in the existing
Studio workbench and chooses the question's answer without technical identifiers.
Reproduced on staging in a separate unsaved synthetic map: the connected radio
question was available, but Add condition and changing its source seeded `exists`,
hiding the actual options. Selecting equality manually showed them immediately.
Scope: choice-aware initialization only on explicit add/source-change actions,
shared by edge and block-branch editors; preserve saved presence/nested rules and
canonical runtime semantics. No schema/API/permission or registry changes.
Verification: component and browser regressions reproduced RED. GREEN: Studio174,
fresh build and four browser cases at1366/1920 passed, including source switching,
typed booleans/multi-select and retained saved rules. Browser geometry assertions
wait for the existing sticky action bar to settle without relaxing their bounds.
Installed-staging acceptance and final CI belong to the candidate receipt.
Keep the user's open map untouched and leave the requested staging service running.

# 2026-10-15 Guided Request Studio schema v3

Goal: map-owned SLA profiles/directions, composite branch authoring and explainable
canonical processing, complete JSON/YAML v3 interchange, public catalog search.
Scope: one codex/guided-request-schema-v3 branch from e5080f5, isolated staging,
draft PR. Production, existing SLA/queue changes and real-service publication excluded.
Constraints: historical maps/sessions unchanged, no parallel policy/SLA runtime,
no client authority, preserve unrelated untracked files and user browser drafts.
Decisions: explicit defaults; selected branches assign processing in traversal order,
last explicit assignment wins with provenance; priority uses existing typed facts.
Current State: implementation and independent risk review corrections are in draft
PR #43. Candidate ab2b0b3 passed all 18 mandatory CI layers, including frontend806,
browser148 and legacy/v3 PostgreSQL APIs; its identical-tree PR merge was tested.
Installed staging confirms schema150 and strict TLS. Owned-draft YAML/JSON semantic
roundtrips, invalid queue paths, urgent/standard server comparison and specialized
unknown-answer fallback passed live. No service was published.
Live 1366 inspection exposed comparison-button overflow inside the inspector.
A local wrapping fix reproduced RED then passed browser1366/1920 and 10 unit checks.
Next Steps: pass final-candidate CI, install the final candidate, recheck the narrow
inspector on staging and stop the staging service. Keep runtime receipts separate.
Verification: RED/GREEN contract/runtime/search/authoring checks; backend noDB310,
frontend805, fresh build and browser7 passed. Disposable PostgreSQL unified/ACL7,
runtime/approval/policyhealth22 and migration150 operation1 passed. Workspace/diff and
machine-schema drift checks passed. Runtime manager case actually approves through
the existing support endpoint; invalid/ineligible managers use explicit fallback or block.
Handoff: spec/plan docs/superpowers dated2026-10-15; runtime/Studio/search ownership
separate. Exact-SHA CI/installer/browser receipts belong to the candidate evidence;
no production operation or real-service publication is authorized.

# 2026-10-14 Requester form regression

Actor: requester and admin using their own requester workspace. Primary job:
select a service, answer its published questions and create a request without an
agent when server policy permits. Separate debug tab preserves user drafts.
Reproduced staging bootstrap403 for admin despite requester workspace permission:
initial failures were hidden and periodic refetch showed the loading screen again.
Repeated schema normalization discarded explicit empty priority policy, adding
five questions to setup-help forms absent from converted maps. Also reproduce
frontend ignoring server-disabled profile completion gate. Fix these boundaries
with ownership, projection, loading/refetch and no-agent regression checks.
Staging deployment only. No automatic publication or rewrite of existing maps.
Checks: frontend48 and backend38 pass; build/workspace/diff checks pass. Isolated
PostgreSQL acceptance2 pass: admin no-agent actual create with foreign session/
ticket rejection, and user setup-help projection/preview without profile or agent.
Installer and real-browser acceptance follow the frozen commit.
Installed eaf7549f on staging: repeated bootstrap200 keeps answers; setup-help
fields match the map. Browser creates test T-000058 without profile/agent. Ticket
page revealed remaining403 on own consent reads; add two owner-scope regressions
and align those reads while retaining consent-decision role boundaries.

# 2026-10-14 Unified service scenario authoring

Approved model: direct Create service -> v2 map, one editable source, typed
processing facts into existing policies, JSON/YAML interchange, safe conversion
without deleting old forms or automatically publishing. Staging only; production
and Endpoint excluded. Spec/plan under docs/superpowers dated 2026-10-13.
Canonical server projection replaces independent template questions for v2;
historic v1 versions and pinned sessions remain executable. Migration 149 expands
the immutable version CHECK without rewriting rows. PyYAML 6 added for YAML.
Local regression: backend151 and frontend154 pass; build and workspace sanity
pass. Isolated staging PostgreSQL API4 pass, including actual ticket submission,
v1 session preservation, document no-side-effects and archived conversion replay.
Readonly review completed; material findings corrected with regression tests.
Installed on staging with schema149. Browser direct creation, pointer entrances,
inline naming, independent drag, conditions, resolution check/finish, delete/undo,
two entries, server processing (P1/P3 and SLA), confirmed publication (11 outcomes),
full-page preview and JSON/YAML zero-diff round-trip verified. Invalid YAML rejected.
Converted9 forms to drafts; existing8 maps retained; one unavailable source blocked.
No old published service auto-switched. Prior admin requester UI returned bootstrap403;
it was incorrectly interpreted as a profile gate (see requester regression above).
actual submission is proven in the isolated PostgreSQL API test with complete owner.
Browser revealed palette overlap, technical publication paths and key-order dirty
state; corrected with regressions. Exact-SHA installer receipts and final browser evidence are recorded under tmp/.
Current guide: docs/UNIFIED_SERVICE_SCENARIOS.md.

# In progress: 2026-10-13 Studio entrance connections and employee preview

Actor admin/auditor; primary job author one map in the existing workbench.
User asks Start-to-block connection = entrance, inspector employee-view tab and
full-page preview toggle. Base cc07b594; same feature branch/PR42. No new API,
schema, dependency or runtime evaluator. Preview is local and shares canonical
requester controls/content; server testing/publication remains authoritative.
Model creation/metadata/limit regressions reproduced RED then GREEN. Shared
requester29 tests and build pass. Browser5 cases pass at1366/1920/820: pointer
entrance creation, undo/redo, persisted contract, inspector/full-page preview,
local answers, Escape and isolated Ctrl+Z/Y. Review found inspector-remediation
and modal history defects; corrected with regressions and scoped re-review clear.
Full unit730 passed plus remediation2 passed; all126 browser fixtures passed.
Screenshots1366/1920 inspected; workspace sanity and diff check passed.
Production/scenario/policy/ticket publication excluded; staging update follows
canonical exact-commit installer once frozen and verified.

# In progress: 2026-10-13 Studio map-first workbench refinements

User browser feedback: root Studio opens the visual workbench immediately;
left Catalog/Blocks selects an offering/map in place; resizable explorer,
inspector and editor height; actionable missing-configuration hints; temporarily
hidden Forms/Policy Health navigation with canonical routes and permissions retained.
Actor: admin/auditor. Primary job: author the map. Secondary: select service and
check readiness. Workbench archetype remains explorer/canvas/inspector.
Base: 97902413e5fa114a81943009f358ebb6dc6cd52c, existing PR42 branch.
No API/schema/dependency change. No production or scenario/policy publication.
Sizes are browser preferences, not graph/draft/version mutations. Independent
review found catalog projection and selection/autosave/mutation races plus hint
navigation/settings access; all five corrected and independently re-reviewed.
Cold-load and multi-map discard RED reproduced. Final frontend unit: 131 files /
725 passed; TypeScript/Vite build passed; all 120 browser fixture tests passed,
including pointer resizing, browser preference persistence, hint inspection and
viewport containment. Screenshots at 1366/1920 inspected; scoped workspace sanity
and diff check passed. No backend change: previous full CI evidence remains tied
to the prior merge revision, not this refinement.
The canonical installer deployed 031f7e33 to isolated staging; backup/schema148,
exact bundle identity and authenticated real browser smoke at1366/1920 passed.
Live cold-load inspection additionally found the start node clipped after initial
height measurement at1280/1366. A measured-before-canvas mount fix reproduces
RED then GREEN at1280/1366/1920; focused10 units and fresh build pass. Extended
123 browser fixtures passed; independent scoped re-review has no findings.
Final full unit run725 passed; a cold lazy-module test timeout was diagnosed and
its bounded wait corrected without relaxing role/read-only assertions. Build,
workspace sanity and diff checks passed. Follow-up staging update remains next.

# 2026-10-13 Studio v3 usability refinement

Implemented against the three provided visual references in the existing Studio.
Compact new-map starter, executable simple/diagnostic/empty drafts, contextual +
insertion, real entrance nodes, progressive inspectors, result-side canonical
binding, readable viewport layout and actionable graph hints. Existing revision/CAS,
policy runtime, publication confirmation and role guards preserved. No production
deployment, real scenario publication, real tickets or Endpoint actions performed.
New browser fixtures: access authoring and diagnostic shared graph at 1366/1920/820,
6 PASS, including condition preservation, undo/redo and no zoom reset on save;
browser console/network clean. Focused backend contracts/runtime/readiness/entrances:
133 PASS. Final checks: 136 focused frontend/layout tests PASS; all 55 existing Studio
browser cases plus 6 new usability cases PASS across targeted runs. Final
TypeScript/Vite production build, scoped workspace sanity and diff check PASS.
All 6 browser-authored saved drafts passed canonical server DTO and DAG validation.
Local fixture servers stopped after checks. Evidence is local fixture evidence;
installed staging acceptance is not claimed. Reference PNGs are not server contracts.

# In progress: 2026-10-13 Guided Request Studio v3

Branch `codex/guided-request-studio-v3`, baseline `bb8c521faaf76eea01119f314f68fecdeb34cefb`.
Spec and plan: `docs/superpowers/specs/2026-10-13-guided-request-studio-v3.md`
and `docs/superpowers/plans/2026-10-13-guided-request-studio-v3.md`.
Goal: one map, multiple version-pinned entrances, contextual graph workbench,
canonical Helpdesk policies/approvals and requester catalog. Production, actual
scenario publication, real tickets and real diagnostic actions excluded.
Backend additive contracts/runtime and all-entry readiness implemented; no migration
(head 148). Safe partial admin simulation discloses unrelated errors without
weakening full publication validation. Archive-category dependencies now account
for draft/current/pinned entrances and release archived maps. Final review's
three P2 findings fixed (dynamic handles, multiline synonyms, approval save race).
Verification: full no-DB server 1375 passed/1 skipped; scripts 275 passed; baseline
frontend 711 passed, latest changed surface 129 passed; scoped workspace and all
six CI audits passed, mutation smoke 4/4 killed. Real pointer browser graph flows
passed at 1366/1920. Full fixture browser118 PASS; isolated Linux PostgreSQL/API36 PASS with
fresh migrations to148 and temporary role/database cleanup confirmed. Latest
full-width map sizing and viewport-contained inspector subset:10 PASS. Initial DB fixture illegally changed immutable published JSON;
fixed to insert replacement snapshots; failed/interrupted attempts preserved,
temporary roles/databases removed. No application service was started/stopped.
Final screenshots preserved and inspected. Remaining: frozen diff/commit and draft
PR with canonical CI. Existing group approval markers cannot expand to decision
actors; UI honestly exposes trusted manager/owner/lead and Registry account
selection. Preserve unrelated untracked files/prototype; stage only task files.

# Complete: 2026-10-12 Independent processing template creation

Fixed missing new-template creation from service authoring. Dedicated
/app/admin/forms/new reuses single-template canonical publication, explicit
confirmation and existing published rules; separate-tab creation and list refresh
preserve service values. Generated own keys and no shared-pack rewrite.
Frozen checks: 682 unit, 110 fixture browser, build/typecheck, scoped workspace,
diff and exact Semgrep passed; zero task findings/secrets. Independent review
findings closed. Exact 2f2a2ec9 CI38260933737 passed all18 canonical layers and
Endpoint contract job; installed identity/active staging verified.
Actual strict-TLS browser created/published one template, refreshed the preserved
service draft, created/published its bound service, rendered the new requester
form, answered existing common priority facts, and created/opened ticket T-000057.
Final requester path has zero browser/unexpected HTTP errors. Failed helper local
validation (omitted common facts) remains separate; resumed same owned records.
See docs/INDEPENDENT_TEMPLATE_STAGING_ACCEPTANCE.md for hashes/identities/limits.
User's service/scenarios/tabs preserved. Staging active; production excluded;
Sonar deferred. No backend/schema/dependency/Endpoint changes.

# Complete: 2026-10-12 Independent service creation and authoring clarity

Approved staging follow-up: standalone service creation/publication, optional
scenario authoring, clearer visible transitions and actionable simulation errors.
Implemented at 1f022cbd; corrected the stale advanced-disclosure test at 519cc296.
Frozen local verification: 678 unit tests, 106 fixture browser cases, fresh
build/typecheck, scoped workspace and diff checks passed. Independent source review
found no blockers. Exact 519cc296 CI run 38251065696 passed all 18 canonical layers
and Endpoint contract job. Exact security scan: zero task-file findings/secrets.
Installed 519cc296 staging identity and active service verified after acceptance.
Actual strict-TLS browser: created one service independently, published ordinary
form, created a scenario, reproduced/explained missing transition, repaired its
graph through UI, completed simulation, configured mandatory published policies,
published, completed self-resolution and created/viewed one synthetic support
request. Publication checked 161 outcomes. Final requester path: no browser or
unexpected HTTP errors. Interrupted helper stages resumed using the same owned
records; historical failed harness logs are retained, not relabeled as green.
See docs/INDEPENDENT_SERVICE_STAGING_ACCEPTANCE.md for identities and evidence.
Production untouched. Staging remains running by user request; synthetic demo
service/scenario and one test ticket retained for inspection. Sonar remains
explicitly deferred by user. No backend/schema/dependency/Endpoint changes.

# Complete: 2026-10-12 Unified request catalog follow-up

Approved bounded change: one offering card; requester mode separate from draft
status; selectable service categories including plain forms; dedicated offering
and settings pages; explanatory subcategory selection. Production excluded.
Backend RED reproduced duplicate total (3 instead of 2), missing root-category
filter and missing mode projection. GREEN: 31 catalog tests; 194 focused no-DB tests.
Frontend RED reproduced missing offering link and empty category explanation.
Focused components, settings navigation/pending-save and URL-context regressions
pass. Fixture browser: 33 passed across 1366, 1440, 1920 and tablet 820 widths.
Independent review findings corrected; no remaining blockers. Exact-source
PostgreSQL API validation at 86246512: 20 passed with temporary-role cleanup.
Full fixture browser regression: 106 passed after adapting the remaining legacy
scenario links to the dedicated offering page. An unavailable offering's detail
explains its publication/form prerequisite instead of claiming requester access.
The first CI run stopped at the fixture layer after three successful layers;
the corrected exact-head CI38239732745 passed all18 layers and Endpoint acceptance.
Installed candidate112bead8 passed four actual staging viewport checks:12 unique
services, complete root filters, separate pages, dirty guard and real category
options. No JS/application network errors; one telemetry request was cancelled
by test navigation. Staging remains active for user inspection; production untouched.
Evidence: `docs/UNIFIED_REQUEST_CATALOG_STAGING_ACCEPTANCE.md`. Sonar deferred.
No schema migration, publication, enablement or user-data rewrite is introduced.

# In progress: 2026-10-11 Guided Request Studio v2

Canonical plan: `docs/superpowers/plans/2026-10-11-guided-request-studio-v2.md`.
Execution ledger: `docs/superpowers/plans/2026-10-11-guided-request-studio-v2-progress.md`.
P10 catalog fidelity: human category paths, description, active version number,
latest scenario/draft timestamp and independent category collapse verified by
63 frontend tests, 2 owned PostgreSQL tests and 4 browser viewport checks.
Actual staging A–J and exact CI
remain open; P10 is IN PROGRESS.
P10 readiness covers finite multi-select policy combinations, graph-only numeric/
text predicates, and distinct omitted/unknown optional answers.
P10 publication result now includes target offering, immutable definition summary
and a catalog-validated requester deep link with isolated draft restoration.
P10 new-offering creation is inline with canonical profiles/templates and explicit
source-bound atomic catalog promotion; full staging/CI gates remain open.
Branch: `codex/guided-request-studio-v2`, specification baseline `507ee7154b947391d51148d3a8929b77983eb77e`.
P0 PASS: new domain/auth RED 13 failures + 2 legacy passes; existing PostgreSQL API 5,
no-DB server 22 and frontend 74 passes. Independent review and owned DB/tunnel cleanup complete.
P1 PASS: typed DTO/TS + migration147/storage; PostgreSQL10 and corrected FK/concurrency2,
DTO/reset42 and frontendwire1 pass; tsc, cleanup/inventory/workspace gates pass.
P2 PASS: canonical graph runtime, 80 domain/runtime/reset and 18 legacy form/preview
tests; frontend21, tsc and inventory pass. Independent review has no blockers.
P3 PASS: admin CRUD/RBAC/CAS/audit + pure simulation; PostgreSQL14 (9new+5legacy),
fast92, inventory/cleanup/workspace and independent review pass.
P4 PASS: catalog/five-step React shell, legacy form inventory, category filter
before pagination, CAS save/reload and unsaved navigation guard. Frontend39,
fast94, PostgreSQL2, browser3, build/inventory/workspace and independent review
pass; details/screenshots are in the execution ledger.
P5 PASS: selected block/field workbench, typed conditions and multi-role mappings,
safe graph edits, bounded undo/redo and responsive preview. Frontend59, fast94,
browser7, build/inventory/workspace and independent review pass.
P6 PASS: owner-scoped pinned sessions, typed steps/Back/TTL/replay, safe picker
choices and redacted audit; per-offering requester flow preserves legacy forms.
Fast106, frontend24, PostgreSQL3 plus audit rollback1, browser4, build/inventory/
workspace and independent review pass.
P7 PASS: canonical ticket preview/create, trusted facts and human summary,
owner/device gates, transactional session/ledger/audit and idempotent submit.
Fast217, frontend28, PostgreSQL3 plus final legacy regression9, browser8,
build/inventory/workspace and independent review pass.
P8 PASS: independent readiness, source-bound one-use confirmation, atomic version
publication and rollback into a new draft; canonical dry-run parity fixes.
Fast122, frontend61, PostgreSQL14 plus latest parity/calendar3, browser11,
build/inventory/workspace and independent review pass. Finite coverage limits
and remaining processing/UI acceptance gaps are explicit in the ledger.
P9 PASS: admin-only typed diagnostic failure simulation and full failure-branch
readiness; readable consent/fallback inspector and truthful result labels.
Unsupported pre-ticket attachments stay fail-closed. Backend78, frontend51,
PostgreSQL1 plus expanded side-effect repeat1, browser4 at all four viewports,
build/inventory/workspace and independent review pass. P10 remains required,
including actual A–J staging/CI and processing-selection/presentation gaps.
P10 processing increment verified: existing published policy choices now apply
through canonical registry references in dry-run and actual creation; complete
processing results use canonical OLA shape and truthful notification rules.
Fast142, frontend54, PostgreSQL legacy/new8 plus selected SLA parity1, browser4,
build/inventory/workspace and bounded independent review pass. Full P10 still
requires actual staging A–J, field/readiness fidelity audit and canonical CI/AC matrix.
No production deployment, live publication or Endpoint execution.

# Completed locally: 2026-10-11 Helpdesk tickets, requester chat and Russian quality UI

Goal: restore readable SLA/profile data and use the shared support shell for tickets;
separate requester ticket list from a full-height chat; localize the quality dashboard.
Approved bounded design: shared navigation/light default, dedicated existing detail URL,
fixed reply composer, secondary description/history view. No Endpoint changes or migrations.

Current state: implementation in the canonical checkout; independent review has no remaining findings.
Verification: 77 focused backend/domain/HTTP-adapter tests, 92 frontend tests and 16 browser
scenarios passed; typecheck/build and scoped workspace verifier passed. Browser evidence at
1366x768/1920x1080 and requester mobile is in artifacts/ui/2026-10-11.
Deployment has not occurred; DB-backed support integration and the production release
gate (exact-SHA CI artifacts, staging evidence and accepted release configuration) remain open.
Handoff: preserve unrelated Sonar/scanner files; publish/deploy only through the reviewed release workflow.

# Completed locally: 2026-10-02 Helpdesk Sentry Browser Observability v1

Approved spec and plan: `docs/superpowers/specs/2026-10-02-helpdesk-sentry-browser-v1.md`
and `docs/superpowers/plans/2026-10-02-helpdesk-sentry-browser-v1.md`.
Baseline `03e0cb1557b714b6f21fbc20c73f473625a459ca`; branch `codex/sentry-browser-v1`.
Runtime public config, React 19/Router tracing and positive payload projection
are implemented. Verification: 580 frontend tests, 70 server/static/backend
observability tests, 36 affected Playwright flows, production build, workspace
verifier, compileall and diff checks passed. Independent read-only review has
no outstanding findings; its same-origin ingestion cookie finding was reproduced
and fixed with credential/referrer omission. Real disabled browser load was
checked with clean console and no horizontal overflow. No production deployment
or Endpoint/Sentry-server changes.
Source-map upload remains deferred to internal CI/scanner infrastructure.

# Active: 2026-10-02 Post-Cutover Legacy Cleanup

Baseline `1818f1988306061e806aa5668347f4389a5b91ca`; candidate branch
`codex/post-cutover-legacy-cleanup`. Plan:
`docs/superpowers/plans/2026-10-02-post-cutover-legacy-cleanup.md`.
Remove fleet UNKNOWN controls and proven-dead scheduler/Agent/descriptors;
preserve Endpoint technical and Registry business authority, historical data,
and compatibility vocabulary. Discovered command-center local telemetry
fallback is removed under specification item 8. No production deployment.
Focused backend (17), fleet component (6), typecheck, Vitest (534), build,
workspace verifier and browser (4 tests, both target sizes) passed. Independent
review resolved unknown-as-offline aggregation and its regression assertions.
Exact-SHA canonical CI/Endpoint acceptance remain in progress.

---

# Active: 2026-10-01 Helpdesk Sentry Backend Observability v1

## Goal / Scope / Constraints
Optional backend Error Monitoring/aiohttp tracing only, following the supplied spec.
Start HEAD8167da2f915bfb2abff3c7f17489060d10a00192;
branch `codex/helpdesk-sentry-backend-v1`. No production deployment, Sentry server
changes, Endpoint edits, frontend SDK, database schema or secret publication.
Preserve the unrelated untracked scanner/config/scratch paths.

## Decisions / Current State / Next Steps
Plan: `docs/superpowers/plans/2026-10-01-helpdesk-sentry-backend.md`.
Central bootstrap and defensive error/transaction projection; existing environment
contract and immutable release identity. Official SDK2.71.0/API checked before
implementation. Test RED, implement, focused gates, independent security review.

## Verification / Handoff
83 focused tests passed, including28 Sentry regressions, auth/config and deployment
fixtures. Scoped workspace/compile/diff, safe-fixture security CLI and test inventory
(311files/0issues) passed. Independent read-only review: Spotlight issue fixed,
full-envelope privacy/outage/shutdown/import isolation verified; no remaining findings.
No actual ingestion/TLS, full release gate, push or rollout performed; intentionally
deferred to separately authorized publication/deployment. SENTRY_DSN runtime-only.

---

# Active: 2026-10-01 Admin Device & Inventory Endpoint Cutover v1

## Goal / Scope / Constraints

Execute the supplied coordinated cutover spec through Endpoint provider,
typed Helpdesk port/BFF, Registry overlay, UI replacement, runtime retirement
and exact-SHA/staging acceptance. Production deploy and table deletion are
excluded. Preserve unrelated scanner files and the integrated Sonar fixes.

## Decisions / Current State

Plan and source ownership matrix:
`docs/superpowers/plans/2026-10-01-admin-endpoint-cutover.md`.
Helpdesk starts at c935a532657786ae00ab9c9de1dbd34624b1b143 on
`codex/admin-endpoint-cutover-v1`; Endpoint starts at
4a8258deace4fa09becdc8e27e4d344d1d1767a7 on
`codex/admin-device-context-summary`. Provider commit
464405a659e615f8fed40fe9daac61a7297e30e8 merged by PR 39 into
73f1b9c83a7cc41063994314df36f4cdeca03cc9. Full Linux/PostgreSQL CI
36823442540: 1524 passed, 8 skipped; merge CI 36823884973 succeeded.
Fleet uses UUID pagination and three bulk reads without raw payload loading.
Provider display-name contract fix 38ddabe3c0badf09a033bb7523a89a7d2c5059a0
merged via PR 40 as 12c63655b491cd1fc328b05128414eefba4ee49c;
exact source full Linux/PostgreSQL CI 36825653896 succeeded.
Helpdesk pins exact published 38ddabe and OpenAPI SHA256
27425c76c95874606330ad282c66689b25e3bb95666d657cfe712e8e0d1ac137.

## Next Steps / Verification / Handoff

A–G implementation, final runtime review and live acceptance are complete on
35c67c4080979a2d583ba2b01e79db80b985304e. Exact full CI 36848506139 passed
all 18 layers with isolated PostgreSQL; real cross-repository contract 3 cases passed.
Trusted actual staging Windows verified expanded fleet filters, five completed
safe profile collections, actual history/hash/diff, exact Registry PC link across
different UUIDs, canonical preview/apply/admin audit with inventory number
preserved, OFFLINE on Agent stop and UNKNOWN on provider outage. Normal browser
console/page errors, retired and direct provider requests were zero. Both DBs,
releases/config hashes/scopes/Windows enrollment restored; all stage units stopped.
Draft PR39 targets frozen c935a532 starting base and excludes pre-existing Sonar
work. Production remains untouched except the approved read-only metadata audit.
Final delivery: verify the documentation and navigation labels freeze with its full exact-SHA CI,
canonical staging revalidation/restore and final 63-item report; no production deploy.

# Completed locally: 2026-10-01 SonarQube evidence remediation

## Goal / Scope / Constraints

Execute the source-verified [remediation plan](docs/superpowers/plans/2026-10-01-sonarqube-evidence-remediation.md)
under the explicit user `/goal` request. B1–B6 and D1–D5 are implemented locally
on `codex/sonarqube-evidence-remediation`, from baseline
`e9c9bf37dc26af98e9da91b7d424bc4efcee7990`. Preserve existing scanner artifacts;
no Git publication, deployment or Sonar mutation is part of this work.

## Decisions / Current State

Form edge cases, parent cancellation and related debt are corrected with
regressions. Form modules retain the facade; create retains trusted identity and
transaction ownership; workflow retains effect order. The extracted detail page
is a compatibility surface; the active router remains TicketListPage.
CODEMAP and testing docs describe the new boundaries and browser fixture.
The user selected local integration with `main` after acceptance. Scoped
implementation commits and a documentation commit capture the verified result;
remote publication and deployment remain outside this choice.

## Next Steps / Verification / Handoff

Final acceptance passed after independent review corrections: 140 backend
unit/contract checks, 529 frontend tests, 109 tests across final DB/API selections,
and 3 Chromium scenarios at both required resolutions. Temporary staging databases,
templates and roles were removed. Build, strict inventory/schema audits, metadata
parity, workspace and diff checks passed. Fresh results, commands, limitations
and cleanup are tracked in [evidence](docs/SONARQUBE_REMEDIATION_2026-10-01.md).
Contextual Sonar findings keep their source-verified rationale; unseen issues
are not declared fixed. No claim about deployed runtime or refreshed Sonar.

# Follow-up: 2026-09-29 requester refresh and support device presence

The production T-000004 lifecycle revealed two read-side defects: requester
messages/status did not refresh after operator actions, and support used retired
Helpdesk transport presence for an Endpoint-bound computer.

The working-copy fixes add visible-tab refresh and focus/reconnect refresh to
the requester queries, and a bounded read-only Endpoint presence port to support
snapshots. Provider failures remain unknown; legacy timestamps/version do not
substitute for authoritative presence. Regression tests cover current online and
offline state, mismatched identity, retired devices, provider timeout/403, invalid
or oversized responses, and missing inventory context. No schema change.

Local backend/frontend/build and real-browser fixture checks are recorded in
`temp/ticket-read-defects-fix-report.md`. Production is unchanged. Its current
Helpdesk credential returns 403 for the required `context.read` contract, so
permission provisioning and a fresh reviewed staging/release gate remain open.

# Completed: 2026-09-29 Requester Registration & Device Binding — First Wave

## Goal and scope

Deliver the supplied cross-repository registration/profile → Endpoint possession
code → RegistryPerson/device binding → requester devices → normal ticket closure
flow. Execute the detailed plan in
`docs/superpowers/plans/2026-09-28-requester-device-binding-first-wave.md`.

## Constraints and decisions

Staging acceptance preceded the user-authorized production rollout on 2026-09-29.
Windows is the live target; ALT binding acceptance is excluded.
Keep Helpdesk and Endpoint deployments independent. Preserve the pre-existing
local `AGENTS.md` edit. No legacy Agent pairing, browser-to-Endpoint credentials
or anonymous UI-user/device binding. Endpoint owns proof; Registry owns the
business relationship. Do not publish readiness from skipped tests.

## Current state and verification

The user confirmed local 3.2.78 tray code/display/copy/refresh/open on
2026-09-29. The remaining manual First Wave gate is closed. User-authorized
production rollout deployed independent Endpoint
`b0ccfe3c16f8ce5319b1203c72df4e432fa5e0de` (full PostgreSQL CI
36521813006: 1513 passed, 8 skipped) and Helpdesk
`ecb68704edd750e6deac3a495fb90d5a8f44465a` (accepted exact full CI
36473600061, schema 146, accepted webapp digest). Endpoint schema is
0036_device_binding; the canonical Helpdesk provider/OpenAPI pin is unchanged.
The local Windows package remains 3.2.78, with its original production enrollment.

Production browser acceptance passed registration, login, profile, native IPC
challenge, anonymous fragment/login return, authenticated redeem and immediate
primary-device display for `binding.production.260929.99ecb0` / ADMIN-2.
Registry read verification confirms role user, resolved RegistryPerson, one
active primary_user relationship sourced from endpoint_possession_proof and
exact Endpoint device `c450fc70-63e6-4c2b-baf6-7de79820d63f`.
Page exceptions: zero; raw code/password were never persisted. Four unused
attempt accounts were deactivated with the canonical audited user repository.
Production organization dictionaries were empty: isolated TEST ONLY department
and location were created through audited Registry operations for this fixture.
Real departments/locations remain an administrator setup requirement.

Fresh staging protected restore revalidated the accepted ecb/61acfde runtime,
closed bound ticket/diagnostic records and a new no-device outage ticket.
Staging was restored from its fresh 2026-09-29 baseline: schemas 0035/145,
original environment bytes/release links, all three services inactive. VM120
retains the previously restored 3.2.75/stopped baseline. Production services
and the local agent remain running for their authorized normal operation.
The agent retained one open authenticated session for over eleven minutes
following the combined Endpoint rollout; no new internal_error disconnect.

Canonical details: `docs/REQUESTER_DEVICE_BINDING_FIRST_WAVE_ACCEPTANCE.md`.
The following staging checkpoint is historical: exact ecb local/VM registration,
fixture conflict/admin review, no-device tickets, bound diagnostics, support
lifecycle and requester-confirmed closure passed before production promotion.

The following accepted-baseline checkpoint predates that live acceptance.

Current accepted Helpdesk staging/CI baseline is
`28bb0d72664152812f35ec62d1f6a77343a41960`; provider service/lock remains
`61acfde9401a51fc7e3006733721ee1c2be12b4b`. Endpoint Windows runtime source is
`0f5cc69fff8a603eb829189bf0ddfdccc26580aa`, package 3.2.78. The user authorized
updating the local workstation and a browser test. Local registration, native
IPC code, anonymous fragment/login return, primary binding and different-owner
conflict passed in a real staging browser; no ownership was silently replaced.
Bound ticket T-000036 exposed a missing idempotency key in the support launcher
(400 ENDPOINT_DIAGNOSTIC_REQUEST_INVALID, no operation created). The bounded
correction reuses the existing actor/ticket intent helper at all three callers.
Admin claim source projection and Endpoint replacement reason guidance/action
were corrected with failing-before-fix regressions. Fresh exact-SHA full CI,
accepted bundle deployment and repeated browser diagnosis remain required.
VM120 complete browser/diagnostic/lifecycle acceptance and original-state
restoration remain open. No production deployment is authorized.

Historical implementation checkpoints follow.

Endpoint runtime source is frozen at `731f271ad0ba1ba7a134ace45b6bc8771542f688`
and published as draft PR A #37. OpenAPI SHA256:
`e0161970a2f08dcc80fc333676319c2018065743d74f880da160404115b6cdec`.
Migration 0036 adds possession challenges and durable throttles. Frozen-provider
Linux/PostgreSQL 16 gate passed all 648 tests; Windows tests passed 369.
Canonical MSI build produced EndpointAgent-3.2.76-x64.msi, SHA256
`1806841273267058082678ac81c0b63442bc4ac794785d65e3ef2b8a6c233672`.
MSI installation/live acceptance remain unconfirmed. Provider candidate HEAD is
`61acfde9401a51fc7e3006733721ee1c2be12b4b`: subsequent changes bound CI to ten
minutes and fix shared test-harness disconnect/ASGI portal shutdown ordering.
OpenAPI/runtime bytes are unchanged. Current contracts: 428 passed; Gateway:
80 passed. Exact-HEAD provider dispatch 36397790108 passed all 648 tests.
Helpdesk lock now pins this candidate SHA and the unchanged OpenAPI hash.

Helpdesk implementation includes registration capability/disabled UX, memory-only
fragment capture, the typed redemption adapter, exact provider lock, Registry
mapping migration 146, ownership/idempotency/conflict handling, requester devices
and optional device selection through preview/create/diagnostic context. The
user's AGENTS.md remains unstaged. The release target branch is
`codex/helpdesk-process-model` (this remote has no main branch).

Helpdesk draft PR B #38 is published; source candidate before this checkpoint is
`0de166865f002967aabf82c1acd11be25a3432ef`. Verification: clean-source no-DB
export at 0de166865f002967aabf82c1acd11be25a3432ef: 895 passed, 1 skipped;
frontend 486 passed; complete browser fixture checks 31 passed; build,
compilation, contract lock and workspace verifier passed. Real PostgreSQL Registry,
concurrency, resolver and context checks: 23 passed. Ownership/admin approval:
4 passed; authorized on-behalf context and complete binding/no-device/bound-ticket
API checks: 2 passed. True provider/adapter/WSS acceptance passed in GitHub
contract CI. Full CI correctly rejected missing cleanup profile/table/count
fixtures; they are corrected, strict model-schema audit and 60 cleanup/harness
checks passed. Run 36396167011 passed migration schema (5) and ticket DB (372)
checks before being cancelled by the next revision. Final-pin CI 36397130080
passed contract acceptance but failed an existing Studio async-button timeout;
the test now awaits the preview request and exact confirmation button. A fresh
full CI is required on the new candidate. Fixture browser acceptance
is separate from real Windows acceptance. Reviewer found no remaining confirmed
blocker after cached-person status and explicit no-device context were corrected.

## Next steps and handoff

First Wave implementation, Windows acceptance and authorized production rollout
are complete. Preserve protected backups, the user's AGENTS.md edit and frozen
runtime provenance. Populate real organization dictionaries before normal
requester profile onboarding. TEST ONLY entries and the successful test account
are explicitly synthetic; its local-device primary binding remains active for
inspection. Draft PRs are published; deployment does not imply branch merge.
ALT live acceptance remains intentionally excluded.

The following candidate handoff is historical.

For the current candidate: obtain fresh canonical CI and accepted bundle;
repeat bound safe diagnostic/lifecycle and Admin source/reason UI checks;
complete the separate VM120 chain; restore staging databases/config/releases
and test enrollment, then stop staging services. Retain local package 3.2.78
as explicitly requested while restoring its original enrollment and stopped
service baseline. Protected backups and redacted checkpoint/runbook are in
the existing staging evidence; do not infer production telemetry unchanged.

The following earlier handoff is historical.

Accept provider CI and run fresh full canonical CI on the updated exact SHA lock.
Then deploy both reviewed independent staging services and run the complete
Windows/tray/browser/ticket lifecycle, fixture conflict and restore checks.
The approved runtime sudo/secret-input channel is pending and blocks staging
deployment; installed staging services and Windows enrollment remain untouched.
The disposable PostgreSQL cluster `/tmp/endpoint-binding-cxpOwN` was stopped
after automated checks; its SSH tunnel is also stopped. MSI 3.2.76 and its
canonical canary/preflight scripts are staged on Windows but not installed.
No production deployment and no ALT live acceptance are authorized by this task.

# Previous checkpoint: 2026-09-27 Helpdesk Production Readiness v1

Current accepted rollout (2026-09-27): frozen runtime candidate
`bd3090bd72633a83be5e5f83a894ac959306cf74` passed exact-SHA full CI
36316004862 (18 layers; one existing frontend timing failure passed the
same-SHA failed-job rerun). The accepted artifact, schema 145 and immutable
manifest bind fresh staging and production receipts under
`artifacts/release/bd3090bd72633a83be5e5f83a894ac959306cf74/`.
Staging T-000033 and production T-000003 completed all 17 business steps,
including requester reply/support visibility, real existing Windows 3.2.75
agent diagnostic terminal success, and requester-confirmed closure. Staging
T-000034 completed the core flow during actual Endpoint unavailability.
Quiesced production backup and actual isolated restore passed at schema 145.
Production runs the independent HTTPS/WSS Helpdesk release `bd309...-offline1`,
with one server process/worker/backend and zero restarts on this release.
Release/full, business/success and backup/restore markers are readable by the
Helpdesk account. Actual Tech Panel has zero blockers and two warnings:
inventory scheduler unknown and no configured minimum agent version.

All functional changes are merged and remote-verified in
`codex/helpdesk-process-model` at
`581bdd22d46ba92e2bd64fcc6d0504d125471cbe`; its tree equals the tested runtime
candidate. Subsequent documentation commits are not the deployed runtime SHA.
Production remains running as authorized. Helpdesk and Endpoint staging
services are stopped, temporary actors disabled and memberships removed;
Windows original protected production enrollment is restored.
The initial admin handoff exists only in root-owned mode-0600
`/etc/helpdesk/initial-admin-handoff.json`; rotate after first operator login.

31 historical risk dispositions are verified, five remain open/nonblocking
for the accepted v1 scope. SCALE-036 is explicitly accepted only for exactly
one active server process, worker and backend; any HA/scaling/topology change
reopens the blocker. A 72-hour post-rollout observation has not elapsed.
Packaging unit checks do not claim an actual MSI install/repair drill, and
HTTP facade replay checks do not claim agent ACK/crash replay acceptance.
The older checkpoints below are historical and superseded by this rollout.


Latest acceptance checkpoint (2026-09-27 10:20 UTC): exact candidate
`fbf415f96c11d28508bca7df43b502c31dbf5997` passed full CI run 36310079198,
all 18 required layers and the accepted immutable web bundle. Staging installed
that candidate at schema 145; its PostgreSQL backup and actual isolated restore
passed. Existing Windows 3.2.75 agent diagnostic completed successfully through
the actual browser, Helpdesk facade and strict HTTPS Endpoint API (T-000029;
safe diagnostic_v1 result available). The requester confirmed the solution and
the DB audit found no duplicate events/messages or high/critical integrity
events. A separate T-000030 completed the same business cycle during actual
Endpoint unavailability; its browser had no console/page/HTTP errors and real
WSS frames. The temporary outage override was removed and synthetic actors
disabled. Detailed redacted receipts are in artifacts/staging-fbf-*.

The browser correction is merged and remotely verified on
`codex/helpdesk-process-model` at
`8c4b35fc469b50af3f01caeffed53e8e2179c6f2`; its Git tree equals the tested
candidate tree. This does not grant the merge SHA exact-SHA production CI.
DNS now resolves helpdesk.sosnadmin.local to 192.168.100.19. Production remains
on its previous release, with its historical insecure bootstrap profile and
HTTP-only Helpdesk Nginx site; secure configuration/TLS preparation is not a
deployment claim.

Remaining release work: finish current-revision historical risk dispositions,
before issuing an accepted manifest. The user explicitly accepted SCALE-036
as open/nonblocking only for exactly one server process, one worker and one
backend. HA/active-active/multiple workers/scaling remain prohibited. The
production evidence gate now rejects missing or unsupported staging/production
topology and records the accepted target topology in the immutable manifest.
Eighteen new regression cases failed before implementation; 42 release policy
tests now pass. This is a release gate, not a continuous runtime ownership
monitor or an HA correctness claim. Freeze a new SHA, require exact-SHA full
CI and renew staging acceptance before production. Then use the
canonical independent Helpdesk production release/configuration procedure,
verified production backup/recovery and HTTPS/WSS/business/Windows checks.

Scenario A checklist remains partial: the fresh cases proved support messages,
requester visibility and confirmed closure, but a separate requester reply
followed by support visibility (steps 9/10) still needs final-candidate evidence.
Do not promote the whole business smoke from these partial receipts alone.
Pinned Endpoint packaging/updater regressions: 52 passed locally; this is not
an actual MSI install/repair/upgrade claim. After validation, Helpdesk staging
and Endpoint staging API/worker are stopped; Windows agent is Running with its
original protected production enrollment restored. The scoped single-instance
risk disposition is explicitly approved and recorded in the historical
registry; changing topology automatically fails the release gate again.
No database ownership guard or runtime HA mechanism has been implemented.

Windows live diagnostic follow-up: the existing Windows 3.2.75 staging agent
is enrolled to the supported Endpoint provider. T-000028 mapping verification
returned 200, but the browser run returned 400: the client omitted the required
caller idempotency key. Separately, the empty Endpoint parameter schema exposed
an erroneous `type` input. The UI now retains actor/ticket-scoped intent keys
across uncertain responses and reloads, clears only the accepted key, and
renders no fields for empty object schemas. Both regressions failed before the
fix; 17 diagnostic tests, production web build and workspace verification pass.
No schema or provider contract change is required. This follow-up invalidates
the previous frozen candidate for final acceptance: new exact-SHA CI, staging
Windows completion and release evidence remain required. Production is not yet
deployed; the existing multi-instance blocker remains open.

Server-event retry races: two real PostgreSQL cases pass in 552.75 seconds.
Both retries complete a negative preliminary SELECT before insertion; the
existing revision-132 indexes still preserve one event for event_id and
message_id. The temporary role/database/tunnel were removed. This closes the
concurrency evidence gap locally; exact final-SHA CI acceptance remains required.

Diagnostic actor length: a real isolated PostgreSQL regression on revision
144 failed with StringDataRightTruncationError for a valid 100-character
support login. The facade stores the login in a 36-character diagnostic
session column. Revision 145 and the ORM widen that column to 100 without
truncating attribution or changing authorization. Fresh-migration PostgreSQL
verification passes all three cases in 590.02 seconds, including both existing
durability cases; temporary role/database/tunnel cleanup was verified.
Push CI for 3317ec678e866c1ce0fcd8b50eff967cb2400d30 was strictly accepted
across 18 layers. Its reviewed historical-risk dispositions are 24 verified,
nine open and three unverified; full release acceptance remains blocked.

Endpoint operation durability follow-up: two new PostgreSQL regressions pass
in 563.45 seconds. A failure after local link insertion rolls back operation,
diagnostic session/step and link before any remote request. A simulated worker
exit after remote create leaves its committed lease and replay key; a separate
worker reclaims after expiry and reuses the same key. The provider is a stub
implementing the published idempotency contract, so this does not prove real
Endpoint/Windows delivery. Temporary role/database/tunnel cleanup was verified;
Helpdesk staging was independently confirmed inactive with MainPID=0.
Current-source event/chat boundaries passed six checks, and the overlong-login
boundary passed one check. Real Windows and full release acceptance remain open.

Runtime database logging follow-up: a configured-engine regression reproduced
bound SQL parameter disclosure in formatted errors. The runtime engine now
enables hide_parameters=True. This changes error/log representation only;
SQL execution, pool options and transaction behavior remain unchanged.
The combined 43-case focused suite and workspace verifier pass. New exact-SHA
full CI remains required before release acceptance.

Security logging follow-up: a synthetic IntegrityError regression confirmed
that a UI-user creation conflict logged SQL parameters including password_hash.
The repository now emits a constant conflict message after rollback and raises
the existing ValueError without displaying the underlying exception chain.
Duplicate-login refusal and authorization behavior are unchanged. The combined
39-case focused suite and workspace verifier pass. New exact-SHA CI is required
before release acceptance.

CONSENT-021 current-boundary follow-up: failed operation transitions were
ignored for approval/denial (two unit failures). Missing/changed subjects were
also silently accepted (six further unit failures). The service now raises
safe OPERATION_STATE_CONFLICT/409; the browser handler rolls back the decision
and ticket event. Eleven consent unit cases and the combined 38-case suite
pass. The real PostgreSQL CAS-conflict/retry suite passed two cases in 556.84
seconds after correcting an oversized fixture device ID to a UUID. The initial
fixture failure is retained separately. Both runs verified temporary-role
absence and zero residual owned databases. Full new-SHA CI/live/risk acceptance
remains pending; no Endpoint configuration or production operation changed.

ACCOUNT-033 compatibility follow-up: CI 36288251203 for 535ab028 failed
two existing unregistered-requester emergency/profile-optional cases. The
correction keeps an authenticated actor with no resolved person and no
person claim unlinked. A new unit case failed before the fix; the focused
identity/initialization/idempotency suite passes 27 cases. Five real
PostgreSQL cases passed in 637.01 seconds, covering both failing controls
and foreign-ID/unavailable/retry regressions. Temporary role absence and
zero residual owned databases were verified. New full CI/live/risk proof
remains pending; the previous red CI artifact is preserved, not accepted.

ACCOUNT-033 current-boundary repro: legacy create with a forged
browser_no_device person ID persisted a foreign requester and emitted a Customer
History event. The two-case isolated run had one pass/one fail in 544.32 seconds;
temporary role cleanup was verified. The working-copy fix verifies server
identity before assigning any requester/person/context fields, rejects mismatch
with rollback/403 and converts identity lookup failure to typed rollback/503.
Seven new no-DB cases initially failed; the combined 26-case suite now passes.
Three direct create-flow fixtures now supply real verified UI-login identities.
Seven expanded PostgreSQL cases, including history, unavailable/retry and normal
requester/on-behalf controls, passed in 667.59 seconds; temporary role cleanup
was verified. New exact-SHA CI/live proof remains open.

CREATE-011 was published as f5f85ecc5b8c5dd4adabf20f77ac727c1312b1aa.
Its first full CI failed at the no-DB harness test's historical 169-table count;
migration 144 correctly adds table 170. The focused cleanup/idempotency suite
passes 57 cases after updating count/order and asserting web_support coverage.
Local full no-DB coverage had 838 passes and one separate guard failure caused
by an ignored old pc_agent/dist build; no pc_agent Python source is tracked.
The clean CI guard passed before the cleanup-count failure. Preserve that
local build and the guard; do not report the local full run as passing.
Follow-up c68bbaec0877c4cab7ec4790a05c5ae7a2a52f37 passed full exact-SHA CI:
18 effective layers and all 25 idempotency cases passed in the downloaded,
strictly validated artifact. The identity correction above requires its own
new exact-SHA CI; live acceptance and full risk closure remain open.

CREATE-011 working-copy implementation adds actor/key/payload hashes and a
ticket link through forward migration 144. The canonical requester POST now
requires an Idempotency-Key, reserves it in the ticket transaction, rechecks
current ticket access on replay and rejects changed bodies/deleted-ticket
tombstones. The browser persists account/intent-scoped pending keys through
failure and refresh; a conflict allows an explicit separate intent. Initial
PostgreSQL coverage passed eight cases in 688.17 seconds with fresh migrations
and verified temporary database/role/tunnel cleanup. That run used the earlier
optional-header wrapper; mandatory-key validation and removal of the redundant
wrapper followed it. Twenty-five focused no-DB checks, 39 frontend checks,
TypeScript/build and all 19 requester Chromium fixture cases pass. The expanded
PostgreSQL run completed with 18 passes and one incorrect test expectation:
the form/device preflight legitimately returns 403, not 400. Only that test
expectation changed; its two parameter cases then passed in a fresh isolated
database in 549.35 seconds, covering all 19 selected cases across the runs.
Temporary role cleanup was verified after both runs. Final exact-SHA CI and
live staging acceptance are still required; this is not risk closure.

HISTORY-023 was reproduced during CREATE-011 authorization preparation:
`RequesterIdentityResolver.get_ticket` searched only the latest 300 tickets.
The working-copy correction shares the existing access predicate with a direct
ID/code query. Three no-DB regressions reproduced the bounded lookup and now
pass; the 21-case lookup/reference suite passes. Two isolated PostgreSQL checks
passed in 537.96 seconds: an old ticket after 301 newer requests and
neutral/legacy authorization, including revoked active identity. Temporary
database/role/tunnel cleanup was verified. The published HISTORY-023 commit
`5a02c89be3a7f9d905db26786542f15bc1be5dc1` passed full exact-SHA CI with 18
effective layers and all five lookup cases. CREATE-011 implementation is
described above; this prerequisite alone does not close that risk.

Latest live checkpoint (2026-09-27; historical for subsequent changes): candidate
`4536db17a341a8d3d6f03af61017b95349c4f47c` passed full exact-SHA CI,
canonical staging installation, backup/restore and requester/support core
cycles T-000017/T-000018, including a real Endpoint adapter outage. Temporary
overrides were removed, synthetic accounts disabled and Helpdesk staging stopped.
This proves core behavior only; full Windows integration and risk closure remain
incomplete. The original June 25 audit was recovered and all 36 retained risk
definitions mapped. CREATE-012 was reproduced on that candidate: mandatory
routing/SLA/OLA exceptions were swallowed. The working-copy fix now returns a
safe 503 after transaction rollback. Unit regressions and eight isolated
PostgreSQL API checks passed; temporary test database/role cleanup was verified.
TEST-040 requester fixtures now follow valid closure states; all 17 browser
fixture scenarios passed. Earlier CI/live evidence does not accept a subsequent SHA.

The separate public-create route also reproduced CREATE-012/CREATE-013:
required initialization errors were swallowed and token issuance followed the
ticket commit. The next bounded fix issues the public session and constructs
the response in the caller's transaction. Five unit regressions failed before
the correction; six isolated PostgreSQL checks passed afterward, including
rollback after session insertion/serialization and successful public authorization.
Temporary test database/role/tunnel cleanup was verified.

SUPPORT-025 command-center/summary failure regressions reproduced false 200
empty responses; the bounded fix returns safe 503 and shows unavailable UI
states instead of empty-task/zero-summary claims. A refetch failure preserves
cached tasks with a warning. Twelve server checks, nine component checks,
TypeScript/build and a controlled real-browser degradation scenario passed.
SUPPORT-026 malformed `limit` is fixed for support queue/summary; other
historically listed handlers still need current-condition verification.

WORKFLOW-016/017 were reproduced in the current handlers: take-in-work ignored
assignment rejection and queue mutations swallowed required OLA failures.
The bounded correction rolls back these mutations before a safe error response;
mass queue changes preserve earlier successful items and roll back the failed
item. Eleven HTTP regressions failed before the fix; the focused no-DB suite
passed afterward. Fifteen isolated PostgreSQL checks passed: failure leaves
status, assignment, queue, timers and events unchanged; a mixed mass action
keeps the earlier successful item. Normal status/queue controls also passed.
Temporary database/role/tunnel cleanup was verified. Published b9cb055 passed
all 18 full CI layers, but these newer workflow changes still require their
own exact-SHA CI and live acceptance.

CREATE-014 was reproduced with two cases: a display name alone satisfied
emergency `contact_required`. Preview/create share the corrected check; seven
focused contact regressions passed, preserving profile phone/e-mail and
explicit contact fields. This is not proof of contact deliverability or live
acceptance. The combined focused no-DB suite passed all 22 checks.

WORKFLOW-015 was reproduced: a stale `from_status` reached policy execution.
The working-copy correction locks/refreshes the row before side effects and
maps stale explicit transitions to a safe 409. Automatic reply transitions
choose their target under the lock and skip unavailable/duplicate fallbacks.
Review also identified `autoflush=False`; locked reads now explicitly flush
pending same-transaction writes before refresh. Twenty-six focused no-DB checks
passed. The expanded isolated PostgreSQL run passed six checks: competing
different/same-target transitions have one winner and one status event, a
pending assignment survives with autoflush disabled, and normal reply, wait
ledger and quality-reopen controls succeed. Temporary database/role/tunnel
cleanup was verified. All 36 original conditions are now preserved in the
historical registry with the audit hash/line provenance and unchanged statuses.
No current-SHA release acceptance is claimed from these focused results.

Windows integration is independently blocked: Endpoint staging release
`1c96bdc18bc05fc7730435d12da730b8bbb42502` differs from the verified locked
provider `abdd5c7ef596bc54277e74ca96cc929a43e07049`, and the Windows test VM is
currently connected to production Endpoint. See the runbook's unresolved staging
provider boundary. Endpoint remains unchanged; no production acceptance was run.

Production Readiness v1 baseline:
`f2ad220f04e72a86eff00ea13f59a32dcd615b42`

Branch: `codex/helpdesk-production-readiness-v1`. Full exact-SHA CI and live
staging gates are required. See the active implementation checklist below.
Prior cutover evidence is historical and does not waive readiness gates.

# Historical: 2026-09-03 Helpdesk / Endpoint legacy cutover

## Goal

Complete the cross-repository cutover in
`2026-09-03-helpdesk-endpoint-legacy-cutover-plan.md`: Endpoint Platform is
the only endpoint-agent control plane; Helpdesk retains ticket/process and
browser UI responsibilities only.

## Scope and constraints

- Execute the E1–E4 and H1–H5 atomic release train, preserving the Endpoint
  headless runtime and the managed Remote Assist module source.
- Keep the legacy Helpdesk schema as non-runtime historical residue; no
  destructive schema drops or automatic downgrades.
- Produce exact-SHA, contract-digest, package-digest, targeted-test and
  real-agent release evidence.  The historical full suite is intentionally
  not a gate.
- Existing user changes outside this isolated worktree are out of scope.

## Current state

- The accepted Helpdesk baseline is
  `origin/codex/helpdesk-process-model` at
  `a5f1d2311406f6565460aa31cc9708d469479601`. It includes both the plan
  baseline and the required UI-removal commit
  `e88022956e4670278d151d0af1238f806b1a231a`.
- The isolated integration branch is `codex/legacy-cutover-integration`.
  It has not been merged or pushed. Its current fixes remove stale admin
  rollout metadata, align the browser capability test, make parallel-layer
  completion ordering deterministic, clean `registry_person_identities` in
  the `registry_access` test profile, and project primary-device presence
  through the supplied state provider with a safe `unknown` fallback. It also
  physically removes the legacy local `run_tool`/GUI-agent debug surfaces,
  `/ws_ui_test`, and the local UIA agent harness; those absences are guarded
  by `test_endpoint_diagnostic_cutover_guards.py`.
- A user-authorized full CI diagnostic run is still executing on frozen
  commit `5cee2bd2ecdbaf2a6a8c4acf33162aab644aa2b9`. It predates the two
  latest cleanup/presence fixes and is therefore evidence for further
  diagnosis, not release acceptance for the current branch.
- The current Helpdesk lock was verified against the clean Endpoint `main`
  checkout at `22060e2bd3eae9fff874a64d01d80d18be9ff576`: the raw Git-blob
  OpenAPI SHA-256 is `2982924427c731b83cfbd203e2fc86533c6e7b0fb4ec234cacd2d96f838fc04f`.
  Windows checkout CRLF conversion must not be used as contract-digest
  evidence.
- The local Helpdesk deletion gate passed on the integration worktree:
  45 no-DB cutover/route/boundary/resolver/static-page tests are green;
  `python -m compileall -q server scripts`, `npm --prefix webapp run build`,
  and `python scripts/verify_workspace.py --workspace .` are green. Static
  legacy matches are limited to retained migration history and
  negative-test/audit assertions; active runtime imports are absent.
- The Endpoint `main` cancel-contract check is green locally: 189 contract
  and operation-route tests passed, generated contract artifacts are current,
  and `python -m compileall -q endpoint_contracts endpoint_server pc_agent`
  passed. This is local contract evidence only; it does not substitute for
  immutable package or real-agent canary acceptance.
- The Endpoint headless-boundary subset also passed with a JUnit result of
  59 tests, zero failures, errors, or skips. It covers the excluded GUI,
  Helpdesk client and legacy WebSocket surfaces alongside the supported
  headless lifecycle and verification entrypoints.
- The current local ALT package subset produced 104 passes and 14 expected
  platform skips (POSIX ownership/FIFO checks, Linux assembly/harness, and
  RPM inspection). The obsolete plan reference
  `pc_agent/tests/test_linux_release_bundle.py` is absent; its current
  coverage is in `tests/build/test_linux_headless_artifact.py`,
  `tests/deploy/test_alt_agent_bundle_install.py`, and
  `tests/packaging/test_alt_rpm_contract.py`. The skipped checks remain
  required on the approved ALT worker before release acceptance.
- The Endpoint Windows package/runtime test directory passed locally with 128
  tests and zero failures, errors, or skips. The required dedicated-VM MSI
  installation, service, reconnect and rollback canary is still outstanding.
- Immutable package bytes have now been independently verified without an
  installation: the staging ALT RPM built from
  `572f3a0249bd4a49035cc97177279fbbf1e90068` is
  `endpoint-agent-3.2.38-alt3.x86_64.rpm` with SHA-256
  `78abe5ecf63fe594aef2eddd4b25657236ff5231413d7996bbb8d9ebd541950c`;
  `rpm -K`, metadata and the forbidden legacy-payload scan are green. The
  locally retained `EndpointAgent-3.2.38-x64.msi` has SHA-256
  `1b377298939121c5e669d90ad91606a627ff073e5ac1bfc0bd0bbe82ad7c4b90`,
  matching its sidecar's same source revision and initial-runtime tree hash.
  Neither package was installed or published by this verification.
- A read-only preflight on the approved ALT staging host confirmed that
  `endpoint-agent.service` is active but none of
  `ENDPOINT_AGENT_DEPLOYMENT_ENVIRONMENT`, `CANARY_ENVIRONMENT`, or
  `CANARY_APPROVED` is configured. The marker-bound staging canary therefore
  remains fail-closed; no remote configuration, service, or test data was
  changed.

## Next steps

1. Let the frozen CI run finish and use its exact tracebacks to identify any
   remaining defects; rerun only the relevant targeted DB layers on the
   current commit after the parent-owned tunnel is free.
2. Reconcile the prepared Endpoint cancel/headless release train with the
   final Helpdesk contract lock, generated artifacts and targeted gates.
3. Do not merge either integration branch until targeted gates, package
   evidence and the approved real-agent canaries satisfy the cutover plan.

# Helpdesk Bug Remediation and Live Detection Master Plan

## 2026-09-27 Production Readiness v1 — active

Production Readiness v1 baseline:
`f2ad220f04e72a86eff00ea13f59a32dcd615b42`

- Branch: `codex/helpdesk-production-readiness-v1`, based on fetched remote
  default `codex/helpdesk-process-model`. Earlier accepted/deployed revisions
  below are historical evidence, not the current RC identity.
- Scope: release/security/database/CI/live staging readiness only. Endpoint is
  read-only. Windows live acceptance only; ALT acceptance is excluded.
- Production deployment is not authorized by this task. Stop after verified
  staging acceptance and frozen RC evidence; no readiness claim with open gates.
- Preserve the user's pre-existing `AGENTS.md` edits outside task commits.

### Repo-grounded implementation plan

1. Baseline/current audit: update this section and extend current-head risk
   validation around `known_bug_registry.current_head.json`; historical
   fixed-local records never become current verification automatically.
2. Provider lock: establish deployed Endpoint SHA using read-only release
   evidence, then update `integration/endpoint_contract.lock.json` and run
   `scripts/validate_endpoint_contract_lock.py` plus adapter/contract/boundary
   suites. Unknown provider SHA blocks integration acceptance.
3. Security: update `deploy/helpdesk/helpdesk.env.example`, Nginx template,
   host installer and `server/config.py`; add a secret-free standalone config
   preflight with regression tests for cookie/HTTP/bind/proxy policy failures.
4. Database: add verified custom-format backup and isolated restore drill to
   existing deployment/migration entrypoints; reuse Tech Panel marker paths.
   Test backup/verification failure prevents migration and restore cleanup.
5. CI/artifacts: extend canonical workflow and
   `scripts/release_candidate_preflight.py`; require full exact-SHA CI,
   exact-SHA web bundle, lock, current risk audit and required staging evidence.
6. Live staging: real requester/support browser lifecycle, persisted database
   and audit checks using synthetic accounts, then safe Windows Endpoint
   diagnostic and reversible dependency degradation. No mocks replace gates.
7. Operations/manifest/runbook: reuse `server/tech/snapshot.py`, existing release
   and backup/restore/smoke markers; document strict TLS, production commands,
   code/schema/restore rollback and the post-deploy 72-hour pilot checklist.

Migration impact: requester idempotency requires revision 144; preserving full
diagnostic actor logins requires revision 145. Neither migration removes data.
The consent-delivery investigation below requires no further schema change. Deployment
impact: unsafe configuration and missing backup/evidence become fatal before
migration. Rollback impact: symlink rollback is insufficient after incompatible
schema changes; no automatic Alembic downgrade or Endpoint rollback.

### Consent delivery follow-up — current investigation

- Frozen checkpoint `8989e7afdb67b02e7bc0364e17e861346a3e1158` passed exact-SHA
  full CI, canonical staging install/schema 145, backup/isolated restore, real
  requester/support core, core continuity during an adapter outage and Tech Panel
  identity/DB/dependency checks. It is still not production-ready: Windows
  staging alignment and blocking/unverified risks remain open. Staging is stopped.
- Real isolated PostgreSQL reproduced a reconciler claim before consent approval.
  A separate no-DB regression reproduced approval of a historical orphan. The
  second PostgreSQL case initially failed on a missing required fixture field;
  that fixture failure is preserved separately and is not behavioral evidence.
- The correction limits claims to delivery/cancellation states and requires a
  pending durable Endpoint link before approval. Denial, requester scope, event
  rollback and Endpoint-only execution remain intact. Boundary docs are updated.
  Focused no-DB checks passed (38 tests), as did all four real PostgreSQL
  recovery/orphan/CAS cases (616.64 seconds). Waiting/denied/unknown states were
  not claimed. Temporary test role, databases and tunnel were removed. The
  provider is modeled here; this is not actual Windows/agent acceptance.
  A clean tracked snapshot with current consent files also passed all cutover
  guards and consent no-DB cases (28 tests); ignored local packaging is preserved.
- A changed candidate must obtain its own exact-SHA CI and current staging proof;
  the accepted 8989 artifacts remain evidence for 8989 only. Endpoint is unchanged.

### Initial verified checkpoint

- Fetched default baseline: `f2ad220f04e72a86eff00ea13f59a32dcd615b42`.
- GitNexus group status: all three indexes/contracts current, zero commits
  behind, no missing repositories. No manual sync was run.
- Open PR #2 is historical documentation, not readiness implementation.
- Last GitHub evidence is Endpoint contract workflow only; full CI is unproven.
- Existing bug registry is historical (`fd232bb9...`), with P0/P1 live evidence
  pending. Current readiness is **BLOCKED**, not production-ready.
- Production provider identity, live staging, TLS, backup/restore, Windows
  operation and degraded acceptance remain unverified.
- `scripts/production_readiness_audit.py --refresh-source
  known_bug_registry.current_head.json --commit <full-sha> --audit
  artifacts/release/<full-sha>/risk-audit.json` creates a current-SHA audit with
  all historical dispositions unverified. Re-run without `--refresh-source`
  after supplying actual verification; unresolved high-priority records fail.
- Workspace scanner now prunes dependency trees and other worktrees before
  descent. Focused scanner/risk tests and scoped workspace verification passed.

### Provider re-lock checkpoint

- Production symlink (read-only SSH) points to
  `/opt/endpoint-platform/releases/endpoint-platform-abdd5c7ef596`.
- Exact revision: `abdd5c7ef596bc54277e74ca96cc929a43e07049`. Compared 207
  deployed source/config files with raw Git blobs: zero digest mismatches.
  53 non-shipped tool/test/frontend-source files were absent; no manifest or
  Git metadata was present in the deployed immutable release.
- Raw canonical OpenAPI SHA-256:
  `cc1a47c8343091c0bef5942e9a0f5254f7d73cf07d02063ae24a21eedf34d8f1`.
- Exact clean provider checkout validator passed. Consumer contract/HTTP/port/
  cutover no-DB run: 66 passed, 1 failed. The failed boundary test scans local
  ignored `pc_agent/dist` packaging dependencies left from an older checkout;
  this is not green boundary acceptance. Re-run from clean committed source.
- DB/provider/Gateway/Windows/live compatibility remains required; re-lock
  alone is not integration acceptance or production readiness.
- Staging SSH and Windows VM SSH work. Staging sudo requires runtime approval
  credentials; no password was retrieved, stored or printed. Live DB gates
  are pending the approved secret channel.

### Security checkpoint

- Production env/Nginx templates now require HTTPS/WSS, secure cookie, explicit
  loopback and proxy policy. Host installer validates external root-owned TLS
  material. Runtime/deploy/systemd share the same transport policy.
- 31 config/deployment tests, 7 no-DB auth tests, example-env validation and
  scoped workspace verification passed. These are local checks, not deployed
  TLS/browser acceptance; production configuration was not changed.

### Database safety checkpoint

- Production migration entrypoint now requires exact packaged release identity
  and verified custom backup before Alembic. Deployment stops Helpdesk writers;
  failed backup/migration leaves them stopped for reviewed recovery.
- Restore helper validates backup digest/size, uses a random isolated database,
  compares restored pre-migration schema revision and cleans up on failure.
- 22 focused backup/migration/deployment tests and workspace verification
  passed. Real PostgreSQL backup/restore, migration and fresh-DB CI remain
  unverified pending runtime credentials. No production migration ran.

### CI and artifact checkpoint

- Added `Helpdesk production readiness` workflow and mandatory aggregate job
  `production-readiness` (GitHub branch protection requires administrator action).
  It runs canonical full CI and the existing real provider contract workflow.
- Production preflight requires exact-SHA full CI/web metadata, secure config,
  current risk audit, clean pinned provider and actual staging acceptance.
  Only successful validation creates an immutable bounded release manifest.
- Web typecheck/production build passed locally using Node 24.15.0 and
  pnpm 10.33.0. Build metadata/digest checks are covered by focused tests.
  Full CI/live staging evidence is not yet green.
- Clean-checkout full CI on `933c9669...` passed workspace/build, 454 web unit
  tests, fixture E2E and inventory/risk/contamination/coverage/mutation audits.
  Scripts collection failed on the `server` module/package name collision.
  Shared policy moved to `shared/production_security.py`; full scripts layer
  must be rerun. Clean-checkout Endpoint boundary run: 67 passed.
- After moving shared policy, full local scripts collection passed: 241 tests.
  This does not turn the earlier exact-SHA full CI red artifact green.
- Real staging HTTPS login page rendered in Playwright; console 0 errors and
  0 warnings. Synthetic login, ticket flow and Windows/degraded flow remain
  unverified; no runtime credentials are present in the named environment inputs.
- No services were started/restarted/stopped during read-only discovery; the
  pre-existing active staging service was left in its original state.
- Remaining implementation/live gates: full business-flow automation, real
  backup/restore and provider acceptance, Windows/degraded acceptance, actual
  operational release/schema/dependency evidence and final green manifest.
  No accepted release manifest has been fabricated.

## 2026-08-31 Staging secure admin-session access

- **Goal:** make the isolated Helpdesk staging admin login usable through the
  approved HTTPS origin without weakening the `httpOnly; Secure` session
  cookie, and prevent direct HTTP access from misleading future operators.
- **Scope:** only `osn-admin@192.168.101.118` staging. Production and the
  Endpoint repository are excluded.
- **Status:** `root-cause-confirmed` (auth/account-session + deployment
  configuration).
- **Evidence:** the staging login endpoint accepted the account and created a
  UI session, while browser access through `http://192.168.101.118:8666`
  returned to the login form. The TLS listener presents a certificate for
  `helpdesk-staging.sosnadmin.local`; the hostname resolves to the staging
  host and the same login page opens there with no browser console errors.
  The direct `:8666` listener remains externally reachable even though the
  versioned deployment template requires loopback application binding behind
  Nginx.
- **Root cause:** a secure cookie cannot be persisted by a browser on the
  direct HTTP origin. This is not a credential failure and must not be
  “fixed” by disabling secure cookies.
- **Fix policy:** keep secure cookies enabled; publish the HTTPS FQDN as the
  sole admin origin, bind the application port to loopback, and have the
  staging Nginx vhost redirect HTTP to the FQDN. Apply the environment/unit/
  Nginx change only through the reviewed staging release procedure, then
  verify a fresh browser login and the absence of an external `:8666`
  listener. Root privilege is currently required for those staging resources.
- **Blocking impact:** this blocks the real locked Endpoint acceptance and
  ALT/Windows staging canaries because the required admin browser session
  cannot be established safely through the current direct HTTP endpoint.
- **Latest verification:** the administrator successfully opened the legacy
  admin workspace through the HTTPS FQDN. The Endpoint Recipes screen then
  returned the fail-closed state
  `endpoint_module_external_service_token_missing`; no Endpoint recipe
  operation was created and no canary was started.
- **Next steps:** obtain approved staging-operator execution for the
  environment/systemd/Nginx change and the temporary scoped Endpoint module
  credential/feature configuration, run the browser login regression through
  the HTTPS FQDN, then resume the locked acceptance and canary sequence.

## 2026-08-31 Product webapp staging cutover

- **Goal:** serve the product React `/app/admin` route from the immutable
  Helpdesk staging release, keeping `?legacy=1` only as a rollback escape.
- **Status:** `implementation-verified-locally`; the release archive now builds
  the bundle from an exact Git commit snapshot and packages it under
  `webapp/dist`, so dirty local files cannot diverge from the released server
  source.
- **Verification:** archive-layout regression plus exact-commit/dirty-worktree
  regression passed; static cutover handlers passed.
- **Remaining gate:** commit, push and reviewed staging deployment through
  `scripts/deploy_helpdesk_release.py`, followed by the configured cutover
  flags and a browser check at `/app/admin`. Deployment needs the approved
  staging-operator privilege; no manual staging patch is permitted.

## 2026-08-31 Fixture-builder release-gate baseline

- **Goal:** restore a truthful, executable critical-behavior fixture pack so
  the full CI release gate can validate its test references.
- **Scope:** Helpdesk test-data pack and its audit regression only; no runtime,
  route, database, Endpoint Platform, staging, or production change.
- **Root cause:** `critical_behavior_v1.json` still named five tests from the
  retired local Knowledge runtime and UI. The strict fixture audit failed on
  base `2d355954`, proving the defect predates the immutable webapp release.
- **Decision:** keep the product webapp release as separate PR #26 and replace
  the stale references with the current external-Knowledge boundary contract
  tests. The pack therefore validates fail-closed external-port behavior,
  removal of local lookup/fallback, and documented redacted historical
  projections instead of claiming a removed local Knowledge UI.
- **Verification:** targeted audit regression and strict fixture audit are
  green. Re-run the full isolated CI on the release PR after this separate
  baseline PR merges.

## 2026-08-28 Endpoint Read-only Capability Batch v2 — Helpdesk

- **Goal:** consume the Endpoint-owned versioned capability catalog through a fail-closed typed port, project only bounded capability-specific evidence, replace the Endpoint Recipe Workbench allowlist with the catalog, and freeze fully replaced legacy network-module rollouts only after real ALT and Windows acceptance.
- **Scope:** Helpdesk PR-HD1 (`codex/module-capability-projections-v2`), PR-HD2 (`codex/module-workbench-capability-catalog-v2`) and PR-HD3 (`codex/legacy-module-freeze-v1`). Endpoint Platform is read-only in this session; production is excluded.
- **Constraints:** Browser calls only Helpdesk BFF. No shared database/FK, DeviceOutbox, ToolService, Helpdesk WebSocket, legacy fallback, dual dispatch, raw service name, raw result, code, command, path, URL or credential may cross this boundary.
- **Decisions:** Closure PR #23 merged as `4fc93772`; all three Helpdesk branches start at that SHA. HD1/HD2 wait for Endpoint PR-EP1/EP2 contract merge SHA and an updated immutable lock. HD3 implementation/freeze waits for successful ALT and Windows canaries.
- **Current State:** HD1 is implemented locally against the immutable provider
  lock: `integration/endpoint_contract.lock.json` pins Endpoint
  `dcd2d5287fa53b7ae61d582344d231d7384599c9` and OpenAPI digest
  `dce611029f974a0442d0f04b7d4f54fa805b1e73f9831edf0f1f8c955a4a74b5`.
  Succeeded operation-detail projections require the provider-authoritative
  `expected_step_count` and complete zero-based child sequences. The
  fixed `GET /api/v1/module-capabilities` adapter accepts only the six locked,
  fail-closed DTO descriptors and the authenticated typed BFF is web-only
  (there is deliberately no `/api/admin/endpoint-modules/capabilities` alias).
  Its closed result projector writes `endpoint_module_result_snapshot_v2` while
  retaining existing v1 snapshots and historical evidence unchanged.
- **Next Steps:** execute HD2 against the typed BFF, followed by real
  acceptance, canaries and HD3. Do not enable endpoint execution before those
  separate gates.
- **Handoff:** preserve the fixed catalog route and provider lock; do not add a
  generic proxy, browser-to-Endpoint call, catalog mock, hardcoded capability
  authority, ToolService/DeviceOutbox/legacy-WebSocket fallback or dual dispatch.

## 2026-08-27 Module Platform Canary Closure v1

- **Goal:** close the staging-only Module Platform canary: merge the 15 Endpoint
  canary fixes into Endpoint `main`, harden Helpdesk reconciliation, deploy both
  mainlines, run one published ticket recipe, prove the exact cross-repository
  invariants, then restore flags and revoke the scoped service credential.
- **Scope:** Endpoint and Helpdesk staging only (`192.168.101.118`), with the
  designated ALT and Windows agents. Production `192.168.100.19` is excluded.
- **Constraints:** no direct Endpoint operation creation from the acceptance
  runner, no shared database/FK, no DeviceOutbox, ToolService, legacy WebSocket,
  dual dispatch, fallback, raw credential, or raw agent-output evidence.
- **Decisions:** retain newly deployed mainline releases after closure; rollback
  restores only temporary module flags and access. Credential revocation is
  verified before the root-only token file is removed. Evidence is redacted and
  copied from staging to the operator workstation outside Git.
- **Current State:** Endpoint `main` is now `59b1e7e` after a conflict-free
  merge of exactly 15 canary commits; full CI passed `1970 passed, 36 skipped`.
  Helpdesk lease/retry/monotonicity hardening and its focused suite (`30
  passed`) are ready. At the time of this historical canary record, its
  provider lock pinned that Endpoint SHA; it is not the current shared
  `integration/endpoint_contract.lock.json` value, which is recorded in the
  2026-08-28 HD1 state above. Local real-provider acceptance is fail-closed by
  its stale Windows `example.test` DB-tunnel setting and moves to isolated
  staging rather than using a fallback.
- **Next Steps:** merge Helpdesk hardening into its default mainline, deploy
  both verified SHAs to staging, then run the one ticket recipe and close the
  rollback, credential, backup, and acceptance-document gates.
- **Verification:** required commands and evidence schema are in
  `docs/superpowers/plans/2026-08-27-module-platform-canary-closure-v1.md`.
- **Handoff:** do not claim closure until the repeated reconciliation has zero
  delta, credential revocation is proven, and the off-host manifest digest is
  recorded in the final Helpdesk document.

## 2026-08-26 Endpoint Module Platform v1

- **Status:** Endpoint EP1 is complete locally: typed contracts, independent
  server/agent policy foundations, bounded agent primitives, a closed runtime
  registry, default-false feature gates and safe capability discovery
  projection. EP2 is now executable locally behind its default-false Endpoint
  gate: immutable published recipe versions expand only on Endpoint into
  durable parent/child operations; Gateway WSS delivers one typed primitive at
  a time, accepts safe typed child results, stops on failure, and expires every
  pending child at the parent deadline. HTTP pull never materializes these
  commands. No production flag, migration, deployment, or Helpdesk-native
  execution path has been enabled.
- **Goal:** move declarative module ownership/execution to Endpoint while
  retaining the legacy Workbench/runtime until explicitly migrated.
- **Constraints:** no Endpoint direct browser call, shared DB/FK, DeviceOutbox,
  ToolService, legacy WebSocket, dual dispatch, automatic fallback, arbitrary
  code, or production deployment.
- **Decisions:** Endpoint is canonical for recipe/module lifecycle and commands;
  Helpdesk is canonical for actors/tickets/facade/evidence. The exact boundary
  is `docs/segmentation/MODULE_PLATFORM_BOUNDARY.md`; legacy classifications
  live in `docs/segmentation/LEGACY_MODULE_MIGRATION_MATRIX.csv`.
- **Current Helpdesk boundary:** commits `4f1a82db` and `53e3041b` add a
  separate frozen `EndpointModulePort`, default-false composition and a typed
  HTTPS catalog/version/operation adapter. It does not retain recipes or use
  diagnostics, ToolService, DeviceOutbox, legacy WebSocket or an automatic
  fallback. Commits `71d4592c`, `4b49fe22` and `73606573` add the forward-only
  local operation-link schema and nullable-device facade exception; they have
  not been applied to any database. Revision `142` unifies that temporary
  staging schema into the established `EndpointOperationLink` lifecycle and
  removes the unused second table. The module reconciler remains default-off
  until both external port and explicit `ENDPOINT_MODULE_EXECUTION_MODE=endpoint`
  are set; it stores only safe completed results and creates one idempotent
  `endpoint.module.recipe` evidence record. The authorized Module Workbench
  BFF now exposes admin authoring/version lifecycle and support ticket-run
  routes through that port; it keeps the legacy Workbench separate, gives
  auditors metadata-only access, and creates the local facade using only the
  server-owned ticket mapping. The legacy Admin shell now has a separate
  `Endpoint recipes` subtab that builds only declarative allowlisted recipes
  and uses only the BFF; it does not expose `user_function_body` or any
  legacy module API. Real-browser and cross-repository acceptance remain
  pending.
- **Next steps:** complete Endpoint compatibility/lab-evidence wiring, then
  execute staged browser and real-agent acceptance for the already-wired
  Helpdesk reconciler, audit/ticket evidence projection, RBAC and browser
  workbench.
  Keep legacy paths isolated; no endpoint-native BFF fallback or dual dispatch
  is permitted.
- **Verification:** Helpdesk Windows acceptance is already in mainline at
  `62b734ddf5b65a9978524c1c0af31bdf9ad53d2d`. Endpoint contracts and server
  policy foundations passed `tests/contracts tests/operations` (335 passed,
  4 skipped) before Gateway contract expansion; the refreshed Gateway contract
  suite passed (280 passed). The current EP1 capability/configuration gate
  passed 391 tests with 1 skipped, and the agent-policy runtime/transport gate
  passed 49 tests. No Module Platform runtime or canary verification has run
  yet. The current Endpoint module Gateway/operation suites passed 40 tests;
  Gateway child-delivery/result/reconnect coverage passed separately. Full
  canary and Helpdesk browser verification remain pending. The new Helpdesk
  port/adapter boundary passed its targeted contract/HTTP suite (46 passed)
  and `python scripts/verify_workspace.py` completed locally without errors.

> For agentic workers: execute this plan task-by-task. Keep this file as the active source of truth, update it after each meaningful checkpoint, and store detailed proof under `artifacts/live/<run_id>/`.

## 2026-08-26 Endpoint Operations cross-platform real-agent acceptance

- **Status:** ALT and Windows real-agent staging canaries are accepted after
  rollback; the canonical Windows record is
  `docs/verification/WINDOWS_HEADLESS_AGENT_CANARY_ACCEPTANCE.md`.
- **Accepted transport boundary:** Endpoint Operations transport is accepted
  cross-platform for the bounded `context.diagnostic.collect` slice. The
  command reached agents only through the Endpoint Gateway WSS path; Helpdesk
  performed no legacy agent, `DeviceOutbox`, or `ToolService` dispatch.
- **Runtime facts:** the successful Windows diagnostic ran against Helpdesk
  `80ed96e79fad1fad80093c8107b44a9ba0addfe1`; post-canary strict-CA tooling is
  `b338b5886b1069bffc92edf4990b090fda5987c3`. Both canaries are staging-only
  evidence and do not authorize a production change.
- **Retained components:** the legacy agent runtime, legacy `/ws`,
  `DeviceOutbox`, and agent account-session paths remain. Their deletion is
  explicitly deferred until their individual cutover prerequisites are met.
- **Not completed:** consent migration, Remote Assist migration, legacy agent
  `/ws` deletion, `DeviceOutbox` deletion, and agent account-session deletion.
- **Next package:** typed read-only Endpoint capabilities; do not expand the
  operation/command scope before its separate contract and acceptance evidence.
- **Operator action:** encrypted off-host archive of the Windows protected
  evidence is pending. Record its archive SHA-256 outside Git before claiming
  evidence archival complete.

## 2026-08-20 Helpdesk co-hosting on Endpoint Platform production host

- **Status:** clean Helpdesk baseline deployed and running on 2026-08-20.
- **Goal:** deploy Helpdesk as an independent production service on
  `osn_admin@192.168.100.19`, next to (but isolated from) Endpoint Platform.
- **Confirmed decisions:** create a fresh Helpdesk PostgreSQL database and only
  a new administrator; migrate no Helpdesk data; do not register or preserve
  legacy agents; agents will use a future replacement auth/connection method.
  Keep Helpdesk and Endpoint as separate repositories, databases, service
  users, systemd units, release trees, runtime directories, and Nginx vhosts.
- **Endpoint contract:** use only the existing HTTPS Endpoint Operations API
  with an explicitly enabled feature and a separate scoped service identity.
  No direct Endpoint import or database access is permitted.
- **Bootstrap constraint:** the initial IP-only access is temporary and
  network-restricted. The final production gate requires a DNS name, trusted
  TLS certificate, `REQUIRE_HTTPS=true`, and `REQUIRE_WSS=true`; insecure
  transport is never the steady-state design.
- **Deployment record:** immutable release
  `fb203b6026dde49a2673f0126a7a727d597aebe4` is active at
  `/opt/helpdesk/current`; Alembic revision is `136`. The dedicated
  `helpdesk-server.service` and `helpdesk-control.service` are enabled and
  active, bind only to loopback, and are exposed through the restricted
  temporary IP bootstrap at `http://192.168.100.19:8080`. The fresh database
  has no UI users or devices; no legacy Helpdesk data or agents were copied.
- **Verification record:** focused deployment tests (19 passed), documentation
  link check, Helpdesk API/Nginx smoke (200), Nginx syntax, service enablement
  and Endpoint service health passed. `verify_workspace.py` did not complete
  in the available local run and is not counted as a passing gate.
- **Remaining gates:** create the initial administrator, obtain the separate
  Endpoint service credential and acceptance, then complete FQDN/TLS/secure
  cookie cutover and the new agent connection/auth rollout.

## 2026-08-17 Helpdesk Endpoint Integration v1

- **Status:** implementation completed locally and merged into
  `codex/helpdesk-process-model`. Focused endpoint, standard PostgreSQL and
  workspace-verifier gates passed; no deployment or production migration ran.
  The full CI baseline remains blocked by four pre-existing non-Endpoint
  DB-cleanup-profile audit gaps.
- **Goal:** implement exactly one external vertical slice,
  `endpoint.context.diagnostic.collect` → Endpoint
  `context.diagnostic.collect`, without Helpdesk WebSocket/DeviceOutbox agent
  dispatch.
- **Starting baseline:** `062703ab291645123e01d3732939c1dfebe43339` on
  `codex/helpdesk-process-model`; current Alembic head at planning time is
  `134`.
- **Decisions:** Endpoint Platform owns endpoint-agent operations/control
  plane; Helpdesk owns tickets, diagnostics, UI, local facade `Operation`, and
  safe evidence. Endpoint refs/correlation are opaque and non-authorizing; no
  cross-service imports, DB FK, automatic fallback, or dual dispatch.
- **Default state:** Endpoint unavailable and diagnostic execution `legacy`.
  `endpoint` mode is explicit, fail-closed, asynchronous, and reconciles
  external operations into safe local diagnostics.
- **Constraints:** legacy agent `/ws`, `DeviceOutbox`, runtime/tables and
  `/ws_ui` remain. No production deployment/migration, service credential
  change, test-agent action or agent rollout is in scope.
- **Next steps:** before any deployment, rehearse migrations on the release
  candidate and validate the four allowed HTTPS Endpoint API routes against an
  integration fixture or approved Endpoint Platform environment. Keep
  `docs/segmentation/HELPDESK_ENDPOINT_RESIDUAL_INVENTORY.md` current whenever
  a residual component's ownership changes.
- **Verification gate:** Endpoint contract/adapter/device/link/reconciler/
  provider/cutover guard tests; affected diagnostics/operations/ticket/API/
  `/ws_ui`/migration suites; workspace verifier and diff check; browser
  evidence plus webapp build only if the UI changes.
- **Handoff:** accepted boundary:
  `docs/segmentation/HELPDESK_ENDPOINT_OPERATION_BOUNDARY.md`; approved design:
  `docs/superpowers/specs/2026-08-17-helpdesk-endpoint-integration-design.md`.

## 2026-08-09 Helpdesk segmentation milestone (PR-0 / PR-1 / PR-6)

- **Completed locally:** ownership ADR/API target, neutral domain ports, AST import guard, ticket/support/problem/Registry detachment, and removal of the in-process Knowledge runtime, routes, UI, agent client, local AI runtime, content packs and active ORM mappings.
- **Current behavior:** `KnowledgePort` is explicitly unavailable (`knowledge_unavailable`) with no local DB/HTTP fallback; removed local Knowledge paths return normal `404`; ticket creation, routing, support work and closure remain available.
- **Retained history:** all old Alembic migrations and physical Knowledge/AI tables, `ticket_kb_links` rows and sanitized legacy `knowledge_attempts` remain untouched and read-only. No schema migration, data deletion, deploy or remote mutation was run for this milestone.
- **Evidence:** focused port/import-boundary/ticket/support/problem/Registry/removed-route tests, Python compilation, default collection and webapp build are recorded in the task reports under `.superpowers/sdd/2026-08-09-helpdesk-segmentation-pr0-pr1-pr6/`. DB-backed subsets have a documented local timeout and are not claimed green.
- **Next gates:** PR-7 may add a versioned external Knowledge API adapter only after service/auth/scope/redaction acceptance. PR-11 may delete retained schema only after acceptance, with a separately reviewed forward-only migration, backup/rollback plan and no local fallback restoration.

## 2026-08-10 Registry retirement decision

- **Confirmed ownership:** `ui_users`, Helpdesk web sessions and RBAC remain
  Helpdesk-owned. Local `registry_*`, device-registration, account/pairing
  data and Registry-linked ticket/consent FKs are retirement targets only
  after a RegistryPort external cutover.
- **Required sequence:** PR-2 immutable refs/snapshots; PR-8 local adapter and
  import boundary; PR-9 external Registry API with shadow-read acceptance;
  PR-11 forward-only schema deletion with clone rehearsal, backup/restore
  rollback and a maintenance window. Alembic downgrade is explicitly excluded.
- **Design record:**
  `docs/superpowers/specs/2026-08-10-registry-retirement-design.md`.

## Goal

Build a reliable bug remediation and live detection loop for the helpdesk system. Already-known P0/P1 defects from the deep audit must be verified against current `HEAD`, fixed with regression coverage and real evidence, then the stabilized system can be used for broader live bug hunting.

The intended release state is:

- all known P0/P1 bugs are verified-fixed, verified-non-product, or explicitly accepted as release-blocking known limitations;
- every live bug found later is recorded, triaged, deduplicated and routed into a remediation wave before any fix work starts;
- all 17 critical behavior scenarios pass with exact-context live evidence;
- release gates reject shallow, stale, mismatched or missing proof.

## Current State

- **Status:** active master plan reset on 2026-06-26 after user review of the previous `PLANS.md` structure.
- **Branch at plan update:** `codex/helpdesk-process-model`.
- **Scope classification:** cross-cutting. The plan spans webapp, server APIs, PostgreSQL, Observer, Protocol V3/agent runtime, live tooling, CI and release gates.
- **Plan source:** rebuilt from the uploaded deep audit, live bug-detection plan, remediation/observer plan and the latest restructuring request.
- **Primary rule change:** broad live bug hunt is deferred until static-confirmed known P0/P1 defects are remediated or explicitly dispositioned.
- **Audit drift note:** the deep audit reviewed an older GitHub `HEAD`; Phase 0 must verify every deep-audit ID on the current local tree before code changes.
- **Release state:** not assumed green. Treat current release readiness as unknown until Phase 0 records exact commit, deployed commit, schema head, CI state, Observer baseline and live evidence readiness.
- **Latest remediation checkpoint, 2026-06-26:** Phase 1 code slices fixed `ID-001`, `ID-002`, `CLAIM-003`, `AGENT-AUTH-004`, `PAIR-005`, `SESSION-006`, `EVENT-007`, `EVENT-008`, `CHAT-009`, `CHAT-010`, `CLOSE-018`, `PUBLIC-AUTH-034`, `AUTH-029`, `ACCOUNT-033` and adjacent `AUTH-030` locally. Focused automated/no-DB regression checks and direct helper assertions are green where runnable, migration `132` is the Alembic head, and `known_bug_registry.current_head.json` records all 41 IDs. P0/P1 release disposition remains blocked until live/stand evidence is collected where required.

## Stop Conditions

Stop implementation or live execution and update this plan before continuing when any of these occurs:

- Broad live bug hunt is requested while any static-confirmed P0/P1 known bug is neither verified-fixed, verified-non-product, nor explicitly accepted as a release-blocking known limitation.
- Exact context is unknown: local commit, deployed commit, branch, schema head, environment or release run id cannot be proven.
- A run exposes cross-account access, cross-device access, public-token bypass, auth/session confusion, role confusion or unredacted secret leakage.
- A required evidence layer is missing for a P0/P1 fix or release-gate scenario.
- Browser/API/DB/Observer/agent evidence disagree on the same outcome.
- New active critical/high Observer events appear during a fix or live run.
- Data contamination invalidates a run marker, ticket marker, device marker or cleanup proof.
- Stand/deployment state is manually patched outside project release/deploy/runtime scripts.
- Multi-instance deployment is requested while process-local outbox/session delivery risks remain unresolved.

## Known Defect Registry

The deep audit IDs below are the initial known-defect registry. Current `HEAD` status is intentionally conservative until Phase 0 writes `known_bug_registry.current_head.json` with one of: `open`, `reproduced`, `not-reproduced`, `already-fixed`, `blocked`.

| Bug ID | Priority | Group | Current HEAD status | Fix status | Regression test | Verification | Release blocker |
|---|---:|---|---|---|---|---|---|
| `ID-001` | P0 | identity/account boundary | reproduced on current HEAD | fixed-local, live-evidence-pending | `test_requester_identity_does_not_link_by_unverified_email_alias`; `test_effective_identity_does_not_link_by_email_alias_without_ui_login` | focused pytest green; live/API/DB evidence missing | yes, until live evidence |
| `ID-002` | P0 | identity/account boundary | reproduced on current HEAD | fixed-local, live-evidence-pending | `test_ui_users_repo_rejects_case_variant_login` | focused pytest green; Alembic `130 -> 131` green; live evidence missing | yes, until live evidence |
| `CLAIM-003` | P1 | public claim/session | reproduced on current HEAD | fixed-local, focused-tests-green | `test_requester_public_ticket_claim_is_single_winner_under_race` | focused pytest green; live/stand evidence missing | yes, until live evidence |
| `AGENT-AUTH-004` | P1 | pairing/session delivery | reproduced on current HEAD | fixed-local, focused-tests-green | `test_handshake_rebind_keeps_token_on_original_device_when_fingerprint_mismatches`; `test_handshake_rebind_uses_expected_original_token_binding` | no-DB handshake pytest green; live/stand evidence missing | yes, until live evidence |
| `PAIR-005` | P1 | pairing/session delivery | reproduced on current HEAD | fixed-local, focused-tests-green | `test_registration_pairing_pickup_waits_for_deliverable_session_before_consuming`; API contract updated in `test_registration_pairing_approval_surfaces_confirmed_binding_to_agent`; agent gate compatibility tests updated | no-DB pairing FSM pytest green; focused pc_agent pytest green; DB API pytest attempted but fixture hung locally; live/stand evidence missing | yes, until live evidence |
| `SESSION-006` | P1 | pairing/session delivery | reproduced on current HEAD | fixed-local, focused-tests-partial | `test_approved_login_request_session_token_survives_worker_restart_until_first_poll`; `test_account_session_delivery_no_db.py` | direct helper assertions green; compile green; local pytest runner hung before result; live/stand evidence missing | yes, until live evidence |
| `EVENT-007` | P1 | chat/timeline | reproduced on current HEAD | fixed-local, focused-tests-green | `test_ticket_events_repo_no_db.py::test_get_events_orders_timeline_by_created_at_before_agent_seq` | no-DB pytest/direct regression green; compile green; live/stand evidence missing | yes, until live evidence |
| `EVENT-008` | P1 | chat/timeline | reproduced on current HEAD | fixed-local, focused-tests-green | `test_ticket_events_server_idempotency_unique_indexes_are_migrated`; `test_add_event_treats_server_idempotency_unique_conflicts_as_duplicates` | no-DB pytest green; Alembic head/history green; DB-backed migration contract hung locally | yes, until live evidence |
| `CHAT-009` | P1 | chat/timeline | reproduced on current HEAD | fixed-local, focused-tests-green | `test_web_support_send_message_rejects_unknown_visibility_before_db`; `test_chat_message_unknown_visibility_is_hidden_from_requester_timeline` | no-DB API/projection pytest green; DB-backed endpoint pytest hung locally; live/stand evidence missing | yes, until live evidence |
| `CHAT-010` | P2 | chat/timeline | reproduced on current HEAD | fixed-local, focused-tests-green | `test_web_support_send_message_rejects_long_message_id_before_db`; `test_web_support_message_retry_rejects_same_message_id_with_different_payload`; `test_requester_ticket_message_rejects_long_message_id_before_db`; `test_requester_ticket_message_retry_rejects_same_message_id_with_different_payload` | no-DB endpoint pytest green; DB-backed retry happy-path pytest hung locally | no, unless release-impacting |
| `CREATE-011` | P1 | ticket create/workflow | open, verify in Phase 0 | not-started | required | missing | yes |
| `CREATE-012` | P1 | ticket create/workflow | open, verify in Phase 0 | not-started | required | missing | yes |
| `CREATE-013` | P1 | ticket create/workflow | open, verify in Phase 0 | not-started | required | missing | yes |
| `CREATE-014` | P2 | ticket create/workflow | open, verify in Phase 0 | not-started | required | missing | no, unless release-impacting |
| `WORKFLOW-015` | P1 | ticket create/workflow | open, verify in Phase 0 | not-started | required | missing | yes |
| `WORKFLOW-016` | P1 | ticket create/workflow | open, verify in Phase 0 | not-started | required | missing | yes |
| `WORKFLOW-017` | P1 | ticket create/workflow | open, verify in Phase 0 | not-started | required | missing | yes |
| `CLOSE-018` | P1 | public claim/session | reproduced on current HEAD | fixed-local, focused-tests-green | `test_public_ticket_session_rejects_terminal_ticket_even_if_not_revoked` | focused pytest green; live/stand evidence missing | yes, until live evidence |
| `TOOL-019` | P1 | tool/operation lifecycle | open, verify in Phase 0 | not-started | required | missing | yes |
| `MODULE-020` | P1 | tool/operation lifecycle | open, verify in Phase 0 | not-started | required | missing | yes |
| `CONSENT-021` | P1 | tool/operation lifecycle | open, verify in Phase 0 | not-started | required | missing | yes |
| `PLAYBOOK-022` | P2 | tool/operation lifecycle | open, verify in Phase 0 | not-started | required | missing | no, unless release-impacting |
| `HISTORY-023` | P1 | history/context | open, verify in Phase 0 | not-started | required | missing | yes |
| `HISTORY-024` | P2 | history/context | open, verify in Phase 0 | not-started | required | missing | no, unless release-impacting |
| `SUPPORT-025` | P1 | support/admin truthfulness | open, verify in Phase 0 | not-started | required | missing | yes |
| `SUPPORT-026` | P2 | support/admin truthfulness | open, verify in Phase 0 | not-started | required | missing | no, unless release-impacting |
| `INSTALL-027` | P1 | installer/update | open, verify in Phase 0 | not-started | required | missing | yes |
| `INSTALL-028` | P1 | installer/update | open, verify in Phase 0 | not-started | required | missing | yes |
| `AUTH-029` | P1 | identity/account boundary | reproduced on current HEAD | fixed-local, focused-tests-green | `test_ui_users_repo_failed_attempts_are_atomic_across_stale_sessions` | focused pytest green; live/stand evidence missing | yes, until live evidence |
| `AUTH-030` | P2 | identity/account boundary | reproduced on current HEAD | fixed-local, focused-tests-green | `test_web_session_register_rejects_login_longer_than_db_limit` | no-DB registration pytest green | no, unless release-impacting |
| `TOKEN-031` | P2 | pairing/session delivery | open, verify in Phase 0 | not-started | required | missing | no, unless release-impacting |
| `ASSIGN-032` | P2 | ticket create/workflow | open, verify in Phase 0 | not-started | required | missing | no, unless release-impacting |
| `ACCOUNT-033` | P1 | identity/account boundary | reproduced on current HEAD | fixed-local, focused-tests-green | `test_unverified_other_account_does_not_resolve_declared_person` | focused pytest green; live/stand evidence missing | yes, until live evidence |
| `PUBLIC-AUTH-034` | P1 | public claim/session | reproduced on current HEAD | fixed-local, focused-tests-green | `test_public_ticket_authorize_rate_limits_invalid_code_attempts` | no-DB handler pytest green; live/stand evidence missing | yes, until live evidence |
| `PAIR-035` | P2 | pairing/session delivery | open, verify in Phase 0 | not-started | required | missing | no, unless release-impacting |
| `SCALE-036` | P1 | scaling/protocol risk | open, verify in Phase 0 | not-started | required | missing | yes |
| `PROTOCOL-037` | P1 | scaling/protocol risk | open, verify in Phase 0 | not-started | required | missing | yes |
| `TOOL-038` | P1 | tool/operation lifecycle | open, verify in Phase 0 | not-started | required | missing | yes |
| `TEST-039` | P0 | test/release assurance | open, verify in Phase 0 | not-started | required | missing | yes |
| `TEST-040` | P1 | test/release assurance | open, verify in Phase 0 | not-started | required | missing | yes |
| `RELEASE-041` | P0 | test/release assurance | open, verify in Phase 0 | not-started | required | missing | yes |

## Current Implementation Mismatch

These gaps must stay visible so existing scripts are not mistaken for completed live-proof infrastructure:

- browser runner = probe-only;
- operation lifecycle = malformed-outbox placeholder;
- native agent = connected-state placeholder;
- evidence pack lacks `stand`;
- validator is structural, not a full semantic pack validator;
- fallback live credentials still exist in browser script.

## Immediate Guardrails

- Keep `WEB_SELF_REGISTRATION_ENABLED=false` until `ID-001` and `ID-002` have live evidence and migration audit is clean.
- Do not run broad live bug hunts until Phase 2 is green.
- Do not run multi-instance server deployment while process-local DeviceOutbox/session state remains an active risk.
- Treat release as blocked until all 17 critical scenarios have passing `pc_client.live_evidence.v2` manifests and exact release summary.
- Maintain the fail-closed guard for unknown chat visibility before broader chat refactoring.
- Make public-session verification depend on ticket state as defense in depth.
- Reject high-risk dispatch when `tool_call_started`/outbox transaction is not persisted.
- Make support UI distinguish DB outage from an actually empty queue.
- Create or update bug records for all deep-audit IDs before changing implementation.

## Done Criteria For Already Known Bugs

For each known bug, `verified-fixed` requires all applicable evidence below:

1. Pre-fix proof on current `HEAD` or a documented `not-reproduced` / `already-fixed` disposition.
2. Regression test that fails before the fix or a documented reason why red-first proof is impossible.
3. Small code fix with no unrelated behavior change.
4. Focused green tests for the touched layer.
5. Negative and concurrency tests for auth, account, workflow, idempotency, ticket state, public-token, operation or session-delivery bugs.
6. Observer checker update or Observer assertion where the defect affects integrity, security, lifecycle or release evidence.
7. Real UI/API/DB evidence and agent evidence when the agent participates.
8. Clean run marker, cleanup proof and no cross-test contamination.

## Known Bug Remediation Waves

Phase 1 fixes follow this order. P2 items in the same area may be fixed in the wave when they are cheap, directly adjacent or needed for a clean P0/P1 proof, but they do not block starting the next P0/P1 slice unless Phase 0 promotes them.

| Wave | Area | IDs |
|---|---|---|
| A | identity/account/session/public access | `ID-001`, `ID-002`, `AUTH-029`, `AUTH-030`, `ACCOUNT-033`, `CLAIM-003`, `CLOSE-018`, `PUBLIC-AUTH-034`, `AGENT-AUTH-004`, `PAIR-005`, `SESSION-006`, `TOKEN-031`, `PAIR-035` |
| B | ticket create/event/timeline/workflow | `EVENT-007`, `EVENT-008`, `CHAT-009`, `CHAT-010`, `CREATE-011`, `CREATE-012`, `CREATE-013`, `CREATE-014`, `WORKFLOW-015`, `WORKFLOW-016`, `WORKFLOW-017`, `ASSIGN-032` |
| C | tool/operation/consent/module | `TOOL-019`, `MODULE-020`, `CONSENT-021`, `PLAYBOOK-022`, `TOOL-038` |
| D | history/support/admin | `HISTORY-023`, `HISTORY-024`, `SUPPORT-025`, `SUPPORT-026` |
| E | installer/update | `INSTALL-027`, `INSTALL-028` |
| F | scale/protocol/test/release assurance | `SCALE-036`, `PROTOCOL-037`, `TEST-039`, `TEST-040`, `RELEASE-041` |

## Phase 0 - Baseline and Current-HEAD Verification

**Goal:** verify the known audit findings against current local `HEAD`, record release context and determine whether stand/data are safe enough for remediation.

**Work:**

- Bootstrap UTF-8 and rebuild stale context:
  `.\scripts\bootstrap_shell_utf8.ps1`
- Run intake and focused context:
- Record exact local commit, deployed commit, branch, expected schema head, actual schema head, environment and release run id.
- Collect a read-only DB report for:
  case-colliding UI logins, UI accounts without verified `ui_login`, ambiguous person-to-web-account links, closed tickets with active public sessions, consumed pairings without account session, approved login requests without deliverable secret, duplicate event/message IDs, `in_progress` without assignee, queue/OLA mismatch.
- Run baseline Observer integrity scan and record active/suppressed critical/high/error events.
- For every deep-audit ID, verify current `HEAD` and write a row to `known_bug_registry.current_head.json`.
- Assign each ID status: `open`, `reproduced`, `not-reproduced`, `already-fixed`, or `blocked`.
- Sort P0/P1 IDs by fix order and copy that order back into this plan.
- Create or update bug cards for IDs that reproduce or remain open.

**Exit criteria:**

- `known_bug_registry.current_head.json` exists.
- All 41 IDs have a current `HEAD` status.
- P0/P1 bugs are sorted in implementation order.
- False positives and blocked-by-stand/data items are explicitly marked.
- The stand is either cleared for remediation evidence or marked blocked with exact blocker reason.

## Phase 1 - Remediate Already Known P0/P1 Bugs

**Goal:** close already-known P0/P1 defects before searching broadly for new live defects.

Broad live bug hunt starts only after all static-confirmed P0/P1 known bugs are either verified-fixed, verified-non-product, or explicitly accepted as release-blocking known limitations.

For every bug in this phase:

`pre-fix evidence -> regression test -> fix -> focused tests -> DB/API/UI verification -> Observer assertion -> status verified-fixed`

### Wave A - Identity / Account / Registry

Minimum order:

1. `ID-001` - fixed locally, live evidence pending
2. `ID-002` - fixed locally, live evidence pending
3. `AUTH-029` - fixed locally, live evidence pending
4. `AUTH-030` - fixed locally by adjacent login-length alignment
5. `ACCOUNT-033` - fixed locally, live evidence pending

Required direction:

- Introduce `normalized_login` or a functional unique index on `lower(user_login)`.
- Normalize login before auth lookup and token subject creation.
- Remove fallback web-account resolution through email, Windows login or AD identity.
- Add durable verified web-account-to-person link.
- Route email/AD matches through claim/conflict flow.
- Align login max length across DTO, handler and DB.
- Make failed-attempt increments atomic.
- Migration must detect collisions, quarantine ambiguous accounts, backfill verified links and fail preflight on unresolved P0 collisions.

### Wave B - Claim / Public Session / Pairing

Minimum order:

1. `CLAIM-003` - fixed locally; live evidence pending
2. `CLOSE-018` - fixed locally; live evidence pending
3. `PUBLIC-AUTH-034` - fixed locally; live evidence pending
4. `AGENT-AUTH-004` - fixed locally; live evidence pending
5. `PAIR-005` - fixed locally; live evidence pending
6. `SESSION-006` - fixed locally; pytest fixture/runner evidence pending
7. `TOKEN-031`
8. `PAIR-035`

Required direction:

- Use row locks or conditional updates for public ticket claim.
- Keep agent token, fingerprint and rebind checks in one transaction.
- Enforce device-scoped token max count with advisory lock or serializable transaction.
- Verify public sessions against revoked, expiry, ticket ownership and terminal-state policy.
- Make close/revoke atomic or enforce deny-by-closed-state defense in depth.
- Model pairing states as `created -> browser_confirmed -> awaiting_approval -> approved_pending_delivery -> delivered -> consumed`.
- Do not consume before a deliverable session exists.
- Enforce one active pairing per device/purpose.
- Use a durable encrypted one-time token envelope.
- Make delivery claim atomic with `delivered_at IS NULL`.
- Prove polling works across workers and restarts.

### Wave C - Create / Chat / Timeline / Workflow

Minimum order:

1. `EVENT-007` - fixed locally; live evidence pending
2. `EVENT-008` - fixed locally; DB-backed migration/live evidence pending
3. `CHAT-009` - fixed locally; DB-backed endpoint/live evidence pending
4. `CHAT-010` - fixed locally; DB-backed retry/live evidence pending
5. `CREATE-011`
6. `CREATE-012`
7. `CREATE-013`
8. `WORKFLOW-015`
9. `WORKFLOW-016`
10. `WORKFLOW-017`

Required direction:

- Add `Idempotency-Key` support for ticket create, messages, close/feedback/reopen, run tool/playbook, consent decision, assignment/status/queue mutation.
- Add durable idempotency storage with actor/scope, request hash, `in_progress/completed/failed`, response snapshot, TTL and unique scope/key.
- Add DB constraints for event/message IDs and agent event uniqueness.
- Use `ON CONFLICT` for server event insert paths.
- Separate agent replay ordering from UI timeline ordering.
- Add monotonic `timeline_seq` or robust keyset pagination.
- Add cursor pagination for ticket/event/history APIs.
- Convert routing/SLA/OLA side effects to durable outbox/reconciliation, not silent success.
- Ensure unverified accounts cannot receive `requester_person_id`.
- Add or enforce `tickets.version`.
- Use CAS for status mutations.
- Row-lock assignment/load policy.
- Enforce `in_progress -> assignee required`.
- Keep queue/OLA changes transactional or visibly pending.

### Wave D - Tool / Operation / Consent / Module

Minimum order:

1. `TOOL-019`
2. `MODULE-020`
3. `CONSENT-021`

Required direction:

- Canonical transaction order: `operation + tool_call_started + device_outbox + observer correlation -> commit -> sender dispatch`.
- High-risk tools fail closed.
- Preserve initiating actor attribution and store service principal separately.
- Require idempotency for tool/playbook runs and consent decisions.
- Add `approved_pending_dispatch` plus recovery worker for consent after dispatch outage.
- Show module owner conflict before run.
- Remove legacy execution paths or route them through the unified service.

### Wave E - Support/Admin Degradation

Minimum order:

1. `SUPPORT-025`
2. `SUPPORT-026`

Required direction:

- DB outage returns explicit `503` or `200 degraded=true` with stale timestamp.
- UI shows a visible degraded/error banner and retry action.
- UI must not show zero counts as trustworthy when a source is incomplete.
- Query values are typed and bounded.
- Permission matrix is enforced for auditor/support/admin mutations.
- Invalid internal-note visibility fails closed and preserves draft text.
- Partial operation state is explicit if retained.
- Raw IDs remain secondary metadata.

### Wave F - Agent Installer/Update

Minimum order:

1. `INSTALL-027`
2. `INSTALL-028`

Required direction:

- Add update journal with phases and durable rollback marker.
- Use temp file, flush/fsync and atomic replace for `current.json`.
- Backup/restore DB for failures after verify/publish starts.
- Use SQLite online backup API.
- Add crash recovery for each intermediate phase.
- Formalize installer/portable deployment, signed artifacts, install/uninstall/repair contract and data directory ACL.

**Exit criteria:**

- Every static-confirmed P0/P1 ID in Phase 1 has status `verified-fixed`, `verified-non-product`, or `accepted-release-blocking-limitation`.
- Regression tests and evidence links are recorded in the defect registry.
- No new high/critical Observer event remains active after remediation.
- No release-blocking known bug is hidden behind a live-tooling gap.

## Phase 2 - Verify Known-Bug Fixes End-to-End

**Goal:** prove the system still works after known P0/P1 remediation and before new-bug discovery begins.

Required smokes:

- requester registration/profile/device-link smoke;
- requester create/chat/close smoke;
- support queue/status/message smoke;
- tool/consent smoke;
- admin registry/observer smoke;
- no P0/P1 regressions;
- no new high/critical Observer events.

**Output:**

- `known_bug_fix_verification_summary.md`;
- P0/P1 fixed bugs verified;
- system smoke green;
- list of skipped checks with explicit reason, if any.

## Phase 3 - Harden Live Bug-Hunt Tooling

**Goal:** make live evidence machine-verifiable before trusting broad scenario results.

Likely files:

- `scripts/run_live_behavior_suite.py`
- `scripts/live_evidence_pack.py`
- `scripts/validate_live_evidence.py`
- `scripts/build_live_release_summary.py`
- `webapp/scripts/live-browser-scenarios.mjs`
- `test_data_packs/critical_behavior_v1.json`
- `scripts/test_validate_live_evidence.py`
- `scripts/test_build_live_release_summary.py`
- `scripts/test_run_live_behavior_suite.py`
- `docs/LIVE_TESTING_DEBUG_RULES.md`

Work:

- Add `stand` surface support to evidence scaffold and release scenario handling.
- Add action-level browser runner support for form fill/select, ticket create, chat, internal/public support notes, status, assignment, queue changes, run tool/playbook, consent approve/deny, close/feedback/reopen, history/context/report/Observer pages.
- Add forensic browser output: screenshot, DOM assertion, console/page errors, failed network requests, target API request/response digests, server request IDs, idempotency keys, trace IDs and redaction summary.
- Add DB assertion output with redacted query digests for tickets, ticket events, operations, device outbox, registry bindings, account sessions, public sessions, SLA/OLA and history projections.
- Add Observer assertion output for trace list/detail, required root kinds, span/result consistency, integrity before/after and new critical/high/error deltas.
- Add agent assertion output for SQLite, action trace, logs, launcher/update files and UIA state.
- Extend manifests with `required_evidence`, `evidence_coverage`, `expected_outcomes` and `assertions[]`.
- Harden validator so a manifest fails when a required layer or expected outcome lacks a passing assertion or artifact.
- Remove live fallback credentials; live mode must fail unless credentials are explicitly configured.
- Ensure release summary rejects shallow manifests even when commit/environment/schema match.

**Exit criteria:** a shallow manifest for any critical scenario fails validation, and `canonical_stand_release_gate` can be scaffolded and summarized like the other scenarios.

## Phase 4 - Live Bug Hunt Execution

**Goal:** execute real domain actions to discover new bugs after known P0/P1 remediation and live-tooling hardening.

**Historical stand origin for this archived phase:** `https://example.test:9443`

Rule: new bugs found in this phase are not fixed immediately inside the bug-hunt wave. First create or update a bug card, assign priority/layer, link it from this plan or a registry, then route it into the next remediation wave.

Before every run:

- Create a unique `release_run_id`, for example `live-20260626-<commit7>-stand`.
- Create a unique scenario marker: `test_marker=<scenario_key>-<timestamp>-<short_uuid>`.
- Put the marker into safe ticket/message/custom-field/operation metadata and artifact names.
- Confirm target accounts/devices/forms: requester with completed profile and Windows primary agent, requester with Linux primary agent, incomplete-profile requester, no-primary-agent requester, support, admin, lab Windows agent and lab Linux agent.

First high-yield runs:

1. `requester_support_admin_session_switch` with session revocation and role switch.
2. Self-registration hijack attempt using a login equal to an existing Registry email.
3. Case collision: `Alice` vs `alice`.
4. `real_account_device_linking` with delayed admin approval and server restart.
5. `requester_support_chat_roundtrip` with message retry and internal-note typo.
6. `admin_publish_requester_create` with double-click create and network retry.
7. `support_queue_status_after_routing` with concurrent status/assignment.
8. `tool_run_approve_deny_timeout` with late approve after timeout.
9. `module_playbook_canary` with duplicate playbook idempotency key.
10. `windows_linux_vm_agent_runtime` with restart/replay pending command.
11. Closure flow: resolve, public token, requester confirm close, old public token denied.
12. History cutoff: requester 301st ticket and old affected-person history.

Pass/fail rules:

- `fail` if a required layer is missing, browser/API/DB/Observer disagree, new critical/high/error Observer event appears, unexpected suppression appears, auth/account boundary is unclear, secrets leak into artifacts, cleanup is missing, replay creates duplicates, stale data lacks run marker, or commit/schema preflight mismatches.
- `blocked` if the stand is unreachable, deployed commit/schema head is unknown, required agent is offline, test account is missing, DB tunnel is unavailable, Observer scan is incomplete or contamination invalidates results.
- `pass` only if every required layer and expected outcome has a passing assertion, manifest validates, Observer canary passes, cleanup passes or is not applicable, no critical/high/error delta appears and exact release context matches.

## Phase 5 - New Bug Intake, Triage and Plan Update

**Goal:** convert live-findings into an ordered remediation backlog instead of mixing discovery and fixing.

Every live bug creates or updates:

- `artifacts/live/<run_id>/bugs/<bug_id>.md`;
- `quality/active_risks.json` if P0/P1 or release-blocking;
- this plan's bug registry row or a linked registry row;
- test refs once a regression exists.

Bug intake format:

```yaml
bug_id:
source_live_run:
scenario_key:
priority:
primary_layer:
status:
release_blocker:
regression_test_required:
observer_checker_required:
fix_phase:
```

Triage work:

- classify new bugs;
- deduplicate against known IDs and prior live cards;
- assign priority and owner/candidate owner;
- list impacted scenarios;
- define required evidence;
- decide stop/release blocker status;
- add to remediation backlog;
- route to Phase 6 or defer with explicit reason.

## Phase 6 - Remediate Live-Found Bugs

**Goal:** fix the live-found backlog created in Phase 5.

Work:

- Pull the next P0/P1 or release-blocking item from the triaged backlog.
- Capture pre-fix evidence from the source live run.
- Add regression coverage and Observer checker/assertion where required.
- Fix with the smallest correct change.
- Run focused tests, negative tests and live/API/DB/Observer verification.
- Update `quality/active_risks.json`, bug cards and this plan.

**Exit criteria:** all Phase 5 release-blocking live bugs are verified-fixed, verified-non-product, deferred with explicit release limitation, or still blocking release.

## Phase 7 - Repeat Live Hunt and Regression Matrix

**Goal:** rerun fixed scenarios and add exploratory coverage without losing exact-context discipline.

Work:

- Rerun all scenarios that produced Phase 5/6 bugs.
- Rerun the 17 critical behavior scenarios.
- Add exploratory variants for identity/session, cross-role search, public links, concurrent workflow, tool consent timing, agent restart/replay and report/history boundaries.
- Confirm all new bugs follow Phase 5 intake before any fix work starts.
- Update regression matrix with scenario, bug id, test ref, evidence ref and current status.

## Phase 8 - Observer/Test Layer Expansion

**Goal:** make integrity gaps visible and prevent future shallow tests.

New or expanded Observer checker sources:

- `observer.identity_boundary`: `ui_login_case_collision`, `web_account_person_link_missing`, `web_account_person_link_ambiguous`, `external_identity_granted_without_verification`, `unverified_account_ticket_person_link`.
- `observer.registration_sessions`: `pairing_multiple_active`, `pairing_consumed_without_session`, `approved_login_request_secret_missing`, `account_session_delivery_duplicate`, `account_session_device_mismatch`.
- `observer.ticket_integrity`: `ticket_create_side_effect_incomplete`, `ticket_in_progress_without_assignee`, `ticket_queue_ola_mismatch`, `closed_ticket_active_public_session`, `ticket_multiple_terminal_events`, `ticket_event_duplicate_id`, `ticket_message_duplicate_id`, `ticket_timeline_non_monotonic`, `requester_history_projection_incomplete`.
- `observer.tool_lifecycle`: `tool_dispatched_without_started_event`, `operation_outbox_missing`, `tool_actor_attribution_mismatch`, `consent_approved_dispatch_missing`, `operation_terminal_result_missing`, `playbook_duplicate_execution_key`.
- `observer.agent_update_integrity`: `update_journal_incomplete`, `publish_failed_without_db_restore`, `current_pointer_invalid`, `handshake_version_not_confirmed`, `rollback_version_not_confirmed`.
- `observer.support_degradation`: `support_workspace_source_incomplete`, `support_empty_success_on_backend_error`, `support_summary_stale_without_banner`.

Test layer expansion:

- Unit/property: login canonicalization, profile field policy, FSM, idempotency request hashing, visibility enum, timeline cursor, update journal recovery.
- PostgreSQL integration: functional/partial indexes, row locks, CAS, two-session barriers, rollback, old-baseline migrations and partial migration retry.
- Multi-process: two server workers, approval on worker A and poll on worker B, outbox sender ownership, restart recovery.
- Protocol/agent: token validity, fingerprint mismatch, ACK after persistence/duplicate/no-op proof, malformed context NACK, terminal result replay, duplicate command handling and agent SQLite state.
- Fault injection: before/after DB write, after commit before HTTP/WS response, before outbox, after consent commit, during update pointer replace and during public token issuance.
- Load/boundary: 301 requester tickets, 1001 affected-person tickets, 501 mixed events, 2001 support tickets, 10k chat messages and malformed query values.
- Security: cross-account, cross-device, cross-queue, auditor mutation, support/admin permission matrix, self-registration abuse, public code throttling, CSRF/session cookie policy and redaction.
- Mutation smoke: login normalization, verified-link check, fingerprint check, CAS, public-session closed-state check, visibility validation, start-before-dispatch, event conflict handling and pairing one-time delivery CAS.

## Phase 9 - Release Gate

Release candidate is allowed only when:

- known bugs are fixed, verified-non-product or explicitly accepted as release-blocking limitations;
- new live bugs are triaged;
- no open P0/P1 bugs remain outside accepted release-blocking limitations;
- all 17 critical behavior scenarios have `status=pass`;
- exact-context live summary passes;
- `python scripts/verify_workspace.py` is green;
- plain full `python scripts/run_ci_suite.py` is green on the frozen commit;
- fresh migration and supported old-baseline upgrade are green;
- real-backend Playwright is green;
- fixture drift audit is green;
- Windows installer/update VM matrix is green for agent release changes;
- two-worker/restart suite is green;
- live summary matches commit, deployed commit, environment, release run id and schema head;
- Observer baseline/delta/canary are green;
- no new active critical/high integrity events exist;
- no unexpected suppressions exist;
- public token is revoked/denied after closure;
- `TD-015` or equivalent multi-instance risk blocks horizontal scaling until actually resolved.

## 17 Critical Behavior Scenarios

| Scenario | Surface | Required live action |
|---|---|---|
| `requester_support_admin_session_switch` | requester | Login as requester/support/admin, switch sessions, verify no prior account data, revoke session and deny access. |
| `real_account_device_linking` | admin | Create/lookup pairing, confirm registration, approve binding, verify requester device view and agent state. |
| `requester_support_chat_roundtrip` | support | Create ticket, send requester/support messages, retry message, verify DB/timeline/no duplicates. |
| `admin_publish_requester_create` | requester | Admin publish form, requester select form, create ticket, verify form version/policy snapshot. |
| `support_queue_status_after_routing` | support | Create routed ticket, verify queue/status/SLA/OLA in UI/API/DB. |
| `requester_support_admin_search_visibility` | requester | Search as requester/support/admin, verify ACL and no support-only leak. |
| `requester_feedback_support_qa` | support | Resolve ticket, submit feedback, reopen, verify QA view privacy. |
| `admin_problem_support_link` | admin | Create similar tickets, generate problem candidate, link evidence, verify restricted field redaction. |
| `admin_change_approval_workflow` | admin | Create change, override risk with reason, approve/reject, rollback/PIR evidence. |
| `bounded_provider_canary` | support | Run diagnostic provider, verify evidence chain, versioned output and redaction. |
| `module_playbook_canary` | admin | Install module, live-test, set preferred, run playbook, verify step order and rollback evidence. |
| `tool_run_approve_deny_timeout` | operation_lifecycle | Real consent-required tool approve/deny/timeout/late decision/cancel. |
| `windows_linux_vm_agent_runtime` | native_agent | Restart/reconnect/replay/update rollback on Windows and Linux agents. |
| `non_production_remote_assist_session` | support | Request Remote Assist, requester consent, session start/end, artifact access and audit. |
| `admin_support_trace_drilldown` | admin | Trigger known traces, verify spans/redaction/integrity no business mutation. |
| `browser_totals_against_seeded_pack` | reports | Compare browser report totals with API and DB aggregates. |
| `canonical_stand_release_gate` | stand | Verify deployed commit/schema/service health/rollback markers/exact live summary. |

## Commands

Use these as the default command set, narrowing by phase where appropriate.

```powershell
.\scripts\bootstrap_shell_utf8.ps1
python scripts/verify_workspace.py
```

Dry-run browser scenarios:

```powershell
python scripts/run_live_behavior_suite.py `
  --pack test_data_packs/critical_behavior_v1.json `
  --surfaces requester,support,admin,reports `
  --dry-run `
  --json
```

Dry-run agent/operation scenarios:

```powershell
python scripts/run_live_behavior_suite.py `
  --pack test_data_packs/critical_behavior_v1.json `
  --mode agent-operation `
  --surfaces native_agent,operation_lifecycle,protocol_v3 `
  --dry-run `
  --json
```

Validate one manifest:

```powershell
python scripts/validate_live_evidence.py `
  --manifest artifacts/live/<run-id>/manifest.json
```

Build exact release summary:

```powershell
python scripts/build_live_release_summary.py `
  --pack test_data_packs/critical_behavior_v1.json `
  --live-root artifacts/live `
  --commit <release-commit> `
  --environment stand `
  --release-run-id <release-run-id> `
  --expected-schema-head <schema-head> `
  --output artifacts/live/release-summary.json `
  --markdown-output artifacts/live/release-summary.md
```

Preflight release candidate:

```powershell
python scripts/release_candidate_preflight.py `
  --workspace . `
  --commit <release-commit> `
  --environment stand `
  --expected-schema-head <schema-head>
```

## Source Map

Sources analyzed:

- `C:\Users\admin-2\Downloads\helpdesk_deep_audit_2026-06-25.md`
- `C:\Users\admin-2\Downloads\helpdesk_live_bug_detection_plan_2026-06-25.md`
- `C:\Users\admin-2\Downloads\helpdesk_remediation_observer_test_plan_2026-06-25.md`
- `C:\Users\admin-2\Downloads\helpdesk_remediation_observer_test_plan_2026-06-25 (1).md`
- `C:\Users\admin-2\.codex\attachments\47589abc-25dd-491b-a1e2-521ee6a533c3\pasted-text.txt`

The two remediation files are byte-identical by SHA-256, so they are counted as one unique remediation source.

Start from these files when implementing or verifying the deep-audit defect groups:

- Identity/session: `server/requester/identity_service.py`, `server/web_api/session_handlers.py`, `server/app/repos/ui_users_repo.py`.
- Registration and pairing: `server/app/repos/registration_repo.py`, `server/registry/browser_pairing_service.py`, `server/registry/account_session_service.py`.
- Agent auth and tokens: `server/websocket/agent_handshake.py`, `server/app/repos/auth_tokens_repo.py`.
- Ticket create/events/workflow: `server/tickets/create_flow.py`, `server/app/repos/ticket_events_repo.py`, `server/tickets/workflow_service.py`, `server/tickets/side_effects.py`.
- Public access: `server/tickets/public_access.py`, `server/tickets/public_ticket_handlers.py`.
- Web requester/support APIs: `server/web_api/requester_handlers.py`, `server/web_api/support_handlers.py`.
- Tools and operations: `server/tools/service.py`.
- Customer history: `server/customer_history/projection_service.py`.
- Agent update and packaging: `pc_agent/launcher/installer.py`, `pc_agent/build_windows_release.py`, `pc_agent/build_windows_release_v2.py`.
- UI tests and fixture drift: `webapp/playwright.config.ts`, `webapp/tests/fixtures/support_fixture_server.py`, `webapp/tests/requester-workspace.spec.ts`.
- Quality/live contracts: `quality/active_risks.json`, `test_data_packs/critical_behavior_v1.json`, `docs/TESTING_RULES.md`, `docs/LIVE_TESTING_DEBUG_RULES.md`, `docs/WEB_FIRST_REGISTRATION_UX_CONTRACT.md`, `server/docs/OBSERVER_LAYER.md`.

## Handoff

Next recommended execution slice:

1. Run Phase 0 as read-only baseline and create `known_bug_registry.current_head.json`.
2. Update the per-bug lifecycle table with Phase 0 statuses and sorted P0/P1 order.
3. Start Phase 1 Wave A from `ID-001` / `ID-002`; do not run broad live bug hunt yet.
4. After known P0/P1 fixes, produce `known_bug_fix_verification_summary.md`.
5. Only then harden live tooling and execute broad live bug hunt.

Do not append chat transcripts or raw logs here. Store detailed evidence under `artifacts/live/<release_run_id>/` and link concise results back into this plan.


### Production Readiness v1 — live admin polling regression

Live current-candidate Tech Panel exposed recurring 404/console errors from shell polling of retired /api/web/admin/connection_requests. Remove only the shell legacy enrollment polling/entry; preserve ticket notification count and backend retirement boundary. A new component regression failed before the fix. Existing a534 staging/CI evidence remains historical for that exact SHA; the next commit requires its own full CI and new browser recording. Endpoint dependency status is not yet visible in Tech Panel and remains an operational acceptance gap.


### Production Readiness v1 — bounded Endpoint operational signal

Existing Tech Panel Runtime now includes Endpoint dependency read health using the canonical typed adapter and one saved ticket mapping. No new HTTP contract, health target, operation, agent dispatch, or monitoring subsystem. Without mapping, availability remains unknown; API read success cannot substitute for Windows acceptance. Regression coverage checks failure isolation, bounded projection, and missing-target behavior. New exact-SHA CI/live evidence remains required.

### Production Readiness v1 — current risk remediation checkpoint

The original deep audit was recovered from
`C:\Users\admin-2\Downloads\helpdesk_deep_audit_2026-06-25.md` and all 36
retained risk definitions were mapped to the current candidate evidence.
On candidate `4536db17a341a8d3d6f03af61017b95349c4f47c`, CREATE-012 was
reproduced by fault injection: routing/SLA/OLA exceptions were swallowed.
The bounded fix now stops required initialization, and both create HTTP routes
roll back before returning a safe 503. Three unit regressions failed before
the fix and passed afterward. Eight isolated PostgreSQL API checks passed:
three injected stages across both create routes leave no ticket or initial
events, while two normal creation controls succeed. Temporary database, role
and SSH tunnel were removed. TEST-040 was separately corrected and all 17
requester browser fixture scenarios passed; fixture results are not live acceptance.
The accepted 4536 CI/live evidence remains historical for subsequent changes.
Full CI and staging acceptance must be repeated on the next frozen SHA.
Other risk dispositions and the isolated Windows/provider gate remain open.

### Production Readiness v1 — public create atomicity

`/public_api/tickets/create` now rolls back required routing/SLA/OLA errors,
public-session issuance errors and response serialization errors together.
`AuthService` accepts an internal caller-owned session; `AuthTokensRepo`
flushes in that mode without committing. Standalone public authorization
retains the previous owned transaction. Five no-DB regressions failed before
the fix and passed afterward; six real PostgreSQL checks passed. Retry
idempotency remains a separate CREATE-011 requirement. Full next-SHA CI/live
acceptance and Windows/provider alignment remain pending.

### Production Readiness v1 — explicit support read degradation

Support command-center/workspace-summary exceptions return `DB_UNAVAILABLE`/503.
Queue/summary malformed limit values return `VALIDATION_ERROR`/400. Six
server regressions failed before the correction; the focused server suite
passed afterward. Component regressions initially exposed misleading empty
task/zero-count states; all nine checks pass with explicit unavailable labels
and cached-data retention on refetch failure. A current built-bundle browser
fixture run passed, with only the controlled 503 responses/resource errors,
no unexpected responses or page exceptions, and a screenshot inspected for
Russian text. These are focused regressions, not next-SHA live acceptance.

### Production Readiness v1 — consent conflict presentation

Candidate 2df69b1e passed its exact full CI, contract artifact and isolated
backup/restore. Its actual staging orphan-consent approval returned 409 and
rolled back consent/event/operation state correctly, but the requester ticket
page incorrectly displayed the solution-confirmation error. A bounded UI fix
uses consent context and safe delivery/state-conflict messages. Three component
regressions failed before the change; all 93 requester tests pass afterward,
and the frontend build/workspace checks pass. Fresh candidate CI and actual
browser acceptance remain required. The synthetic orphan was denied through
the browser and all three temporary accounts were disabled; staging was stopped.

Admin cutover 2026-10-01: final 2cf828af full CI and actual Windows/browser staging accepted and restored. The user subsequently authorized merging all cutover and seven Sonar commits into main; PR 39 now targets main. Pre-merge review reproduced accepted Python-only conditional/comment regex groups and a bounded mirrored validation fix adds publication, saved-form and browser regressions. Fresh candidate full CI and main integration are the remaining gates. Production deployment/data deletion remain excluded.

2026-10-12 Endpoint tools workspace: approved catalog/parameters/result/passport and
six-profile collection workflow implemented in an isolated task branch. Context
now orders requester, Endpoint computer and agent before collapsed Observer details;
critical error counts remain visible. Account/workspace preferences independently
collapse navigation and the ticket list; search/selection persist and hidden list
controls unmount. Functional PostgreSQL gates passed for admission, leases,
permissions and retained evidence; frontend unit/type/build checks passed. Browser
screenshots and runtime acceptance remain pending. Staging deployment must wait for
Guided Request Studio147 to merge into main, then attach unreleased148 to that
accepted migration chain. No production or staging service was deployed by this work.

Guided Request Studio v2 P10 fidelity: inline category creation reuses existing
category CRUD in the purpose step; category save selects the new node without
losing scenario edits, including edits made while its API response is pending.
Wizard navigation and scenario actions are disabled while the category form is
open. Component RED/GREEN and typecheck pass; browser validation is in progress.
Full P10 actual staging A–J and canonical CI remain open.
Inline category final browser gate: 4 viewports PASS (10.1s), no console/network
errors or body overflow. Independent review and deferred-response regression
pass; Chromium /v HTML patterns fixed. Full P10 remains in progress.

Guided Studio P10 sections/preview fidelity: named sections are now rendered in
requester/simulator/selected-step preview through a shared display-only renderer.
Group titles use additive bounded DTO metadata, preserve old keys and validate
consistency; the builder assigns/renames groups by title. Preview uses existing
requester controls; full-branch preview opens server simulation. Reviewer found
missing simulator unknown-answer controls; RED/GREEN and browser now verify
explicit null. Server 146 PASS; frontend 72 PASS; owned PostgreSQL selected-policy
publication/session/ticket creation 1 PASS (67.70s); 32-question browser all four
viewports PASS (10.9s); build/typecheck PASS. Full P10 remains in progress.

Guided Studio P10 staging: candidate 8fd099ee installed with schema 147 and a
verified pre-migration backup. Strict HTTPS synthetic login/catalog and installed
catalog at three required desktop viewports pass. Original exact-SHA CI failed
one simulator test; one unchanged-SHA diagnostic rerun is underway. Synchronous
unknown checkbox snapshots prevent reading mutable DOM in deferred updates;
null/omission tests and focused 21/full 650 frontend checks pass, build and scoped
workspace pass, review has no blocking findings. Original CI RCA remains unproven.
Actual printer A-J, final exact-SHA CI/security/Sonar and full acceptance remain open.

P10 exact CI 47012713 passes 650 frontend tests and Endpoint contracts; the full
gate exposed a stale cleanup count/prefix. RED reproduced 171 versus 173;
focused harness GREEN 42 passed after preserving exact Studio runtime entries.
Owned staging pilot draft configured through the wizard; readiness checks 192
outcomes and correctly blocks missing closure/visibility registry policies and
draft categories despite Health=ok. No publication/tickets; staging stopped.

P10 instruction escape: explicit current-result equality to review grants the
server-projected support action without claiming acknowledgment. Required facts
and canonical submit checks remain enforced; old graphs retain their behavior.
RED 8 / GREEN 8, focused backend 107, full no-DB 1279 and frontend 25 pass;
full frontend 654, build/typecheck and 12 requester fixture browser cases pass. Independent review
has no blockers. Actual installed acceptance and final quality gates remain open.

P10 raw-SQL concurrency regression: accept only PostgreSQL cycle constraint or
deadlock abort, preserve exactly one commit and exact tree shape, then retry the
losing edge after winner commit and require 23514. Independent review PASS;
canonical isolated PostgreSQL persistence suite 9 PASS (773.26s), including
147→146→147 legacy sentinel preservation. Temporary DB/role cleanup confirmed.
Final exact-SHA CI remains required before candidate installation/publication.

P10 J publication correction: blocker actions select the source block and focus
the missing transition target, or open and focus the relevant processing policy
after registry loading. Navigation leaves the draft unchanged. Four RED tests
confirmed the missing actions; focused GREEN and installed acceptance are
recorded in the progress ledger. Full P10 acceptance remains open.

P10 routing availability correction: a policy's nonempty queue ID could pass
readiness even when its target was absent/inactive. Match IDs against active
queues in the locked publication snapshot; scenario preview refreshes and share
locks the current queue, and submit repeats this guard. Actual scenario creation
checks its routed queue before downstream initialization/playbooks, covering
interleaved routing-policy changes. Four RED tests; focused 39 and full backend
no-DB 1285 PASS for the initial guard; three PostgreSQL checks PASS. Additional
boundary RED 2/GREEN 14 and interleaved PostgreSQL RED confirmed the remaining
race. Final focused 54 and full no-DB 1287/1 skipped PASS; nine PostgreSQL
scenario/publication/legacy-create regressions PASS (274.81s), scoped role absent
and no residual owned DBs. Independent review, workspace and diff checks PASS.
Latest exact-candidate CI and installed A–J remain required.

P10 long requester page: actual eacd57c5 tablet D exposed Continue below the
viewport; A/B/C UI and DB passed but do not accept D or a later candidate.
Separate native disabled fieldsets keep actions sticky while questions remain
in document flow. The new-request shell uses horizontal clip for both canonical
and trailing-slash URLs, avoiding an intermediate vertical scroll ancestor.
Longform browser RED reproduced the missing primary action. Exact candidate CI,
fresh installed pilot and final cleanup remain required. Sonar is deferred by
the user's explicit instruction; no Sonar PASS or production admission is inferred.

2026-10-12 Endpoint tools staging preview: user authorized immediate test deployment
before Guided Request Studio merges. Dedicated codex/endpoint-tools-staging-preview
combines the installed Guided2f2a2ec with the reviewed tools candidate; unreleased148
follows147. Preserve staging data and services for inspection. Main/production
publication and live Agent execution remain separate acceptance steps.


# 2026-10-13 Studio live authoring bug fixes

Reproduced on installed staging in a separate browser tab without changing the
user's map: deletion confirmation hidden below the inspector, decision rules
only accessible via arrows, entrance following its question, and first-step
controls obscured by expanded guidance. Added visible deletion dialog with
explicit detach/redirect, inline decision/check branches and fallback, independent
entrance geometry, stable legacy layout on deletion, visible unset start marker,
start navigation, larger labeled connection handles, first-step fit and a page
selector in preview with a link to canonical server simulation. No client evaluator.
RED regression checks for deletion/conditions became GREEN. Focused Studio unit
checks: 114 PASS. Browser authoring/geometry/preview/simulation-focus checks: 22 PASS
at 1366/1920/820 and 1440 where applicable. TypeScript/Vite build, scoped workspace
verification and diff check PASS. Live staging verification remains required
following the reviewed staging installation; production/publication excluded.


Live server follow-up: a true decision branch reached a ticket result but the
canonical template required impact_scope/work_continuity. The old handler hid
this behind generic VALIDATION_ERROR. Simulation now separates reached route
from blocked processing; explicit canonical required-question import preserves
conditions and still requires the existing server form/policy checks. No
requester/publication guard changes, catalog writes or real ticket creation.
# Catalog restoration from supplied references — 2026-10-13

- Scope: admin section → optional category → service; one full-width compact
  list with resizable tree/inspector. Maps have their own administration tab.
- Reuse canonical Offering/RequestTemplate/policy paths. Multiple named entrances
  remain separate catalog services backed by one shared map/type. Preserve CAS,
  active published snapshots, drafts, and existing route creation/testing.
- Implemented inline section/category/service editing, category/search metadata
  validation, shared-entry creation, four inspector groups, global Catalog return,
  and removal of the duplicate map-library Catalog tab.
- Verification: focused frontend/backend checks and fixture browsers at
  1366×768, 1920×1080, and 820×1180; exact results and staging evidence recorded
  in the task receipt after the canonical staging installer completes.
- Staging only; no production/Endpoint changes, automatic catalog publication,
  schema migration, or real ticket submission.

# Catalog navigation follow-up — 2026-10-13

- Remove the separate maps tab; open linked maps directly from the service inspector.
- Repeat ordinary forms and named scenario entrances in the section/category tree;
  fetch unfiltered pages independently of center filters and retain CAS/dirty guards.
- Keep form, new-map and shared-entrance creation under `Создать услугу`.
- Validation: focused Studio unit/build/browser checks and staging UI checks;
  exact results and installed identity recorded in the task receipt under `tmp`.
- Scope: staging only; no requester ticket creation or catalog publication.

# Studio processing navigation — 2026-10-14

- Reproduced on staging service `123555`: policy remediation focused the right
  selector inside general Start settings, making its purpose and destination unclear.
- Separate service-processing inspector; requested control first, highlighted and
  focused, explanatory text for eight kinds, accurate server-inheritance wording.
- Preserve canonical policy references, server readiness checks and draft data.
  Repeated remediation, preview exit, unavailable registry and selection are covered.
- Staging only; no automatic policy selection, service publication or database change.
  Focused tests/build/workspace and installed browser results recorded in the task receipt.

# Studio closure and visibility rule editing — 2026-10-14

- Existing Forms workspace policy controls are a read-only preview; direct Studio
  actions now open the reusable real closure/visibility fields in a modal.
- Existing registry publish endpoint, generated internal code, no inherited scope
  target; edited shared rules become separate copies, preserving extra config.
- Explicit review, publish rule, apply to service draft, save/test/publish service.
  No second policy store/engine or automatic service publication.
- Checks cover both kinds, registration/assignment separation, error/dirty/read-only
  behavior and canonical resolver proof that unbound rules do not alter inheritance.
- Staging browser acceptance and exact release identity recorded in task receipt.

# 2026-10-15 Studio rule clarity and answer branches

Scope: Russian names and per-field accessible explanations for inline closure/
visibility rules, readable result/field choices preserving canonical values and
legacy extras. Existing Forms Builder callers retain their prior controls.
Decision/check branches open immediately; choice branches begin with equality
against an answer, and map question cards show their type. Canonical runtime
remains unchanged. Own staging draft only; user map drafts and active rules excluded.
Checks: frontend181 and runtime53 pass, including v1/v2 select/radio routing to
mail/VPN instructions and fallback. Final build/workspace and exact-SHA staging
browser acceptance follow. No schema, policy engine or storage changes.

# 2026-10-15 Collapsible branches and chained decisions

Bounded Studio UX: independent branch disclosures with human condition/target
summaries, expand/collapse all, automatic opening of a newly added branch. Pure UI
state does not edit scenario data. Remove redundant outer route disclosure.
Allow inserting decisions into existing edges while preserving condition,
priority, processing facts and former continuation as the new fallback. Existing
cycle guards and canonical server execution remain unchanged. No migration/API.
Browser reproduced prior insertion refusal in a fresh owned draft; the earlier
verification map has user changes and is excluded from further writes.
Checks: Studio155 and server runtime65 pass, including chained decisions with
select/radio, fallback and Back/change-answer in v1/v2. Final build/workspace and
exact-SHA staging browser acceptance follow in task receipt.
Browser follow-up found sibling React keys colliding between block editor and
route editor after decision insertion. Give route instances a separate key
namespace; add switching regression. Final Studio suite156 pass after repair.


# 2026-10-15 Studio publication to main

Publish the accumulated Studio implementation, versioned user guide and archived
interactive prototype without operational scratch files, credentials or caches.
Align unit and browser fixtures with the approved single service/map model:
catalog map titles, explicit map opening, category creation in the catalog,
processing navigation, entry labels and service creation without a form wizard.
Keep legacy diagnostic safety, template publication confirmation, auditor access,
dirty guards, complete simulation answers and immutable-version workflows covered.
No runtime behavior, production/staging deployment or Endpoint operation changes.
Checks: full unit suite792 passed in hosted CI; local no-DB server1452 passed,
1 skipped; scripts272 passed; required fast audit layers passed. Full fixture,
migration/DB and exact-SHA workflow results are recorded in the publication receipt.

# 2026-10-27 SSO, WorkTime and agent pilot — historical handoff

This handoff records the earlier `bd4f41df` documentation checkpoint. It is
superseded by the current checkpoint at the top of this file and Current evidence
in the linked execution plan. In particular, the backup/restore success below
is historical: the two-hour freshness TTL and old parent lease expired and were
not reused. The approved fresh v6 storage cycle has since completed, as recorded
in the current top checkpoint; no second resize is authorized by this history.

Goal/scope: deliver the supplied two-repository SSO/Helpdesk/Endpoint/DLP/WorkTime
specification in reviewed stages. The user authorizes separate server and signed
agent deployments, Windows domain-PC and ALT tests. No fleet, GPO, bulk account
migration or organization-wide monitoring rollout.

Current state: Helpdesk736f3ae8 has all18 exact-revision CI layers green, staged
schema151 and4 pinned-provider cross-repository acceptance tests passing. Earlier
business/WSS/backup receipts are retained under their actual revisions; all six
current deployment receipts and an owned mutating lifecycle remain open.
Production Helpdesk release gates remain open. Endpoint production62fb4c83/
schema0042 is healthy with SSO/WorkTime disabled. Native signed Windows3.2.158 is installed and READY; ALT
Foundation/UserSensor3.2.158 is installed, selectedCore156 awaits singleton OTA.
Core158 canary and signed ALT kit are published without rollout targets. Windows
Setup158 is not the administrative delivery default. Three-client provider/MFA/
refresh checks passed, but AD-disable testing exposed deletion of the imported
pilot subject/OTP by the enabled-only LDAP filter. The pilot is re-enabled;
reviewed retention/MSAD source fixes await private recovery qualification. The
original subject/OTP metadata is verified in a separate restored candidate;
public Keycloak is unchanged and application flags remain off.

Next steps: qualify and independently review private Keycloak recovery before
any public database switch or further AD-disable test. Query-safe Nginx logging
is verified on both hosts; the Helpdesk application logger is staged736 only.
Bounded staging backups and both real off-host restores now pass. Independent
reconciliation accepted nine artifacts, source/dump bindings and private ACLs;
the actual v5 final verifier confirms unchanged apps and strict TLS health.
The proposed test-only `.118` root-LV expansion awaits user approval: LV/ext4
remain 52609155072 bytes and no resize/attempt marker exists. Production `.19`
is outside the storage proposal. Earlier guard refusals are preserved.
Windows120 remains on original81/production origin with handoff not started and
Windows gate not_run. Await valid existing Endpoint admin credentials through a
private channel, then finish current deployment gates, application identity-link/
revocation checks, singleton Core158 update and measured-return notifications.
Keep real failed/partial receipts; never substitute fixture evidence for live gates.

Verification/handoff: see docs/superpowers/plans/2026-10-27-sso-worktime.md for
commit/deployment and private redacted evidence locations. Preserve unrelated
local files and original dirty Endpoint checkout; work only in the approved
Endpoint sso-worktime-20261027 worktree. Mandatory independent subagent reviews
continue at each gate. The task is not complete.

## Helpdesk phase-one UX — 2026-11-02

Scope: preserve registration, existing profiles and question/SLA semantics;
remove MFA for every Helpdesk role and manual resolution-code prerequisites;
automate processing preview and created-ticket opening; simplify support entry
and ordinary resolution/closure; add four common Studio maps.

Baseline: `9a79f6cfba8cfe37649a62e0077a82ff8637ac9f`, branch
`codex/ui-support-001`. Source changes and per-task review are implemented;
integrated review, isolated PostgreSQL, browser fixtures and exact-release
staging acceptance are complete. Runtime candidate:
`fb7d326c7e568f616d2829ec0c7a1bd318cc6f0e`. No production deployment or push.
Registration remains controlled by its existing flag. Unknown AD identities
must be explicitly linked; never infer roles or ownership from a matching login.
The user explicitly selected a new `admin-2` administrator; canonical exact-AD
binding and real password-only browser login passed without changing old accounts.

Verified: final full frontend947 tests; last layout35 focused tests; actual
browser35 cases; isolated PostgreSQL49 integrated and3 catalog tests; build,
TypeScript, workspace verification and reviews. Four maps and closure1.0.2
published canonically, preserving old24 versions/40 drafts/65 ticket snapshots.
Seven owned live Other/Studio tickets66–72 passed creation, support start/reply,
public result and atomic code-free closure; requester result and voluntary rating
passed. Final network173 responses without failures and warning/error logs empty.
Exact runtime/source digests, strict TLS health200 and serviceactive verified.
Staging remains running as explicitly requested; temporary viewport was reset.

Next pilot preparation: decide registration/provisioning policy, complete real
profiles/identity links, review historical test catalog and synthetic operator
roster before real employee traffic. No bulk deletion or production change.

Tracking: `docs/superpowers/plans/2026-11-02-helpdesk-phase1.md` and
`.superpowers/sdd/2026-11-02-helpdesk-phase1/progress.md`. Preserve unrelated
preexisting entries and distinguish fixture evidence from actual staging gates.
Final acceptance: `docs/UX_PHASE1_ACCEPTANCE_2026-11-02.md`.


## Support follow-up — 2026-11-02

User comments exposed legacy active tickets without owners and invisible public
messages in long SLA-heavy histories. Fixed in committed/deployed runtime
`376b46c012160473fe2ebc40a0185784f692e487`:
`fix(support): require self-claim and show recent conversations`.

Status-preserving self-claim is explicit and validates expected ownership/scope
under lock. Resolution requires the current assignee for administrators too.
Public/private conversation reads filter before LIMIT and select the latest
window; History keeps diagnostics. Old replay ordering and stored events remain.

Verified:90 focused backend noDB,6 real isolated PostgreSQL,76 frontend and15
support browser cases; TypeScript/build, workspace verification and review pass.
Real admin support browser: T7 claim assigns admin before exposing resolution;
T60 restores old messages and shows a new reply immediately and after reload.
Final164 network events without failures, warn/error console empty; exact SHA,
13 source digests, TLS health200 and serviceactive verified. Staging left running.
No production deployment, push, role/schema/dependency change or Endpoint action.
Report: `docs/UX_SUPPORT_FOLLOWUP_2026-11-02.md`; evidence in task tmp directory.


## Requester onboarding — 2026-11-04

- Goal: guided employee registration with completed profile, generated login and a ready requester home; ticket creation remains a separate explicit action.
- Scope: Helpdesk staging only, keep running; one shared 30-department catalog; archive exact synthetic choices and retain historical links.
- Decisions: ФИО → отдел и контакты → пароль, ipetrov/ipetrov2; no required location; no AD account/employee import or privilege grant.
- Current State: server/UI implementation and migration152 verified locally. Frontend160 files/955 passed, latest focused11 passed; current build and browser5 passed. Original extended DB60 passed/2 obsolete-fixture failures, corrected with focused chat1 and current DB4 green129.59s; all temporary DB roles cleaned. Signup DB5 and catalog DB1 passed; noDB/API87 passed. Final independent review clean.
- Review fixes: package catalog outside ignored runtime data, strict anonymous schema, exact pending-payload replay, actual-login password validation, and contact edits retaining an existing archived department.
- Completed: commits d4a5b8774900502721180938c1988cdf30e7361a, fc3117756335c045894db9bdefa79b97184115b9 and deployed app 153dc3faf16f2759469c84758f131d58a4f538ca. Fresh backup, migration152, audited 30-department publication and repeat no-op verified. Live signup201/user-only, complete persistent profile, home before manual ticket form, zero ticket POSTs and browser errors. Final service active/health200, source21 digests match, OIDC initiation no MFA request; fresh AD credential login not repeated. Staging remains running.
- Next Steps: complete; acceptance receipt docs/UX_REGISTRATION_ACCEPTANCE_2026-11-04.md. No production deploy or push.
- Handoff: docs/superpowers/specs/2026-11-04-requester-registration-design.md; docs/superpowers/plans/2026-11-04-requester-registration.md; private progress/evidence in .superpowers/sdd/2026-11-04-requester-registration and tmp/onboarding-20261104. Production unchanged.

## Requester usability follow-up — 2026-11-05

- Goal: resolve four concrete browser comments: one department field, password visibility, one catalog search with category children, and actionable device-code instructions; investigate WorkTime login.
- Scope/constraints: requester UI only; no server/auth/API/schema/dependency changes; preserve drafts, explicit scenario choice, retry/ownership guards and unrelated local changes. Staging only; leave running.
- Decisions: existing React controls and server search, accessible department combobox, independent password toggles, expanded published problem leaves; two supplied tray/menu images, no code screenshot.
- Current State: complete. App ecd784075a2d758125ae5568ff2b682aeb57c639 deployed canonically after fresh verified backup. Source28 digests/strict TLShealth200/serviceactive and both PNG200 verified. Focused41/build pass; browser27 earlier +3 final pass1366/1920/390. Independent final review clean. Live real-session catalog/guide and public registration/toggles pass, console0, no account/ticket/binding writes. WorkTime separate AD/OIDC identity requirement confirmed from current runtime and login page; local Helpdesk-account login requires a separate trust contract, not implemented here.
- Next Steps: task complete; leave staging running. Acceptance and WorkTime findings: docs/UX_REQUESTER_FOLLOWUP_2026-11-05.md. Production/Endpoint code unchanged, no push/PR.
- Handoff: docs/superpowers/plans/2026-11-05-requester-usability.md; tmp/requester-usability-20261105 evidence.


## Helpdesk to WorkTime login — 2026-11-05

Goal: Registered Helpdesk employees open their own WorkTime without a second login; preserve explicit AD entry.
Scope: Live source-bound single-use PKCE handoff, isolated WorkTime session, own profile and verified same-person AD continuity.
Constraints: Staging only; preserve unrelated changes and AD/DLP/admin boundaries; services remain running.
Decisions: Approved design docs/superpowers/specs/2026-11-05-helpdesk-worktime-login-design.md; native implementation, independent review and canonical frozen releases.
Current State: Complete. Helpdesk7d8dda5d814e88c40d5eac2dfa1e7324135638f3 and Endpointee86a9458a0c7976659b5dc43cc8572e3bb451df installed, revisions153/0044, flags enabled with private backups. Live bdryzhak→WorkTime day and reload required no second password; same person/data preservation verified.
Next Steps: No required implementation remains. Fresh live AD credential round trip remains user-dependent acceptance; initiation verified without MFA request.
Verification: Helpdesk18 unit/API,3 handoff DB,12 OIDC/profile DB,30 frontend; Endpoint38 identity,5 DB,23 WorkTime,143 contracts,69 targeted+2 platform skips,5 deploy guards,76 frontend. Builds/workspace/diff checks passed. Strict TLS200 and three active services confirmed.
Handoff: docs/WORKTIME_HELPDESK_ACCEPTANCE_2026-11-05.md; private evidence tmp/worktime-handoff-20261105/. Production and agent/native packages untouched; unrelated dirty state preserved.


## Requester chat context — 2026-11-05

Goal: Show status, specialist, response/resolution SLA, device and public progress beside the employee conversation.
Scope: Owner-safe detail projection and usable responsive requester chat; existing polling and actions.
Constraints: Staging only, no business/identity/grant changes, preserve unrelated dirty state and drafts.
Decisions: Shared canonical timer projection; safe handling sibling after ownership check; public events in conversation, no raw diagnostics or internal notes.
Current State: Complete. Frozen1ba7c8166e1d0317479a965dcf63b1b7d2accd3a deployed canonically; live own-ticket browser accepted.29 pure backend,2 isolated PostgreSQL/API,27 frontend, build/workspace/browser and independent review pass.
Next Steps: No required chat implementation remains. Staging stays running. Binding remains separately diagnosed configuration/environment mismatch; production acceptance is not claimed.
Verification: Fresh verified backup; nine source hashes match frozen Git, schema153 unchanged, strict TLShealth200, three services active and five business-table seals unchanged. Live console0; mobile/polling/draft/error fixtures pass; preview stopped.
Handoff: docs/REQUESTER_CHAT_ACCEPTANCE_2026-11-05.md, matching spec/plan, private tmp/requester-chat-context-20261105. Return-link0554e70b0d4c679173d502af6000cc53ac17f27f accepted; login bdryzhak confirmed. Production/agent/grants unchanged; unrelated dirty work preserved.


## Access users and staging cleanup — 2026-11-05

Goal: Explain/fix specialist names and the API placeholder; leave admin, admin-2 and bdryzhak in the working account list.
Scope: Verified Registry display names for requester/admin; active default list; reversible guarded staging cleanup, history retained.
Constraints: Staging only; no reassignment, credential reset, production/Endpoint/native changes; preserve unrelated work; leave staging running.
Decisions: admin's verified person carries an exact fixture name; clear only that label, never invent a real name. Disable known synthetic accounts, retain inactive audit access.
Current State: Complete. Guarded cleanup retains159 historical accounts but only admin/admin-2/bdryzhak active; exact admin fixture name cleared. Canonical frozen e0ff50496442801a9fc5eb143af406d02a991a23 deployed after41c751623ac9f25038c7d8ff8a0ae49cd8a51621.13 frontend,15 pure backend,7 script,3 disposable DB/API and build/workspace/browser checks pass; review clean.
Next Steps: No required work remains. Staging left running.10 source hashes/schema153/TLS200/three active services and unchanged history/protected-account seals verified; live browser rows3/overview3+2/placeholder0/console0. Preview stopped; production/Endpoint/native unchanged.
Handoff: docs/ACCESS_USERS_ACCEPTANCE_2026-11-05.md and display/cleanup procedure; private backups and evidence tmp/access-cleanup-20261105. Roles/passwords of protected accounts and ticket/identity history preserved; unrelated work unstaged.

## Requester acceptance and ticket attachments (2026-11-05)

- Goal: ordinary support resolves a ticket; only its requester accepts closure or returns it to work. Browser attachments work without a linked computer.
- Scope: Helpdesk only, isolated staging101.118; production and Endpoint unchanged. Preserve existing closed tickets, decisions, special policies and unrelated local work.
- Decisions: canonical policy registry ordinary closure1.0.3, no automatic expiry; staff guard under the ticket lock. Migration154 permits ticket-bound NULL device artifacts, keeping ownership and scope checks.
- Current state: complete. Commits f65519dae504e1ed7cbae7d549a285e745ab3bd1 and3865912ae94d8ccd720a8db27757e21681b2a643; exact latter SHA installed with schema154. Ordinary policy1.0.3 published/idempotent;51closed records and special policy preserved.
- Verification:117 focused Python tests;5 attachment PostgreSQL/HTTP/migration cases; owner accept/reject and legacy opt-out API cases; latest publication/idempotency/pending/special-policy PostgreSQL case;20 frontend tests, build and workspace check pass. Built-browser fixture verifies acceptance/rejection at1366/390 with no page errors or horizontal overflow.
- Next steps: no required work remains. Two backups verified,30source hashes/TLS200/3active services confirmed. Live requester PNG upload→file-only send→support view→download passed with matching SHA256; one artifact/message on synthetic T-000058. Real T-000075 unchanged. Console0; temporary DB/role resources absent; preview stopped. Staging left running.
- Handoff: docs/TICKET_CLOSURE_ATTACHMENTS_ACCEPTANCE_2026-11-05.md; private logs under tmp/closure-confirmation-20261105 and tmp/attachments-20261105. Production/Endpoint unchanged; full CI not requested. Downgrade154 refuses while NULL-device attachment data exists.

## Support context and screenshot viewer (2026-11-05)

- Goal: move description/answers/result into a separate right-panel Context block; show screenshot thumbnails and open them inside Helpdesk, keeping download separate.
- Actor/job: support workbench; primary job is conversation and resolving the request. Context belongs to the existing inspector, available via Сведения on narrow screens. Preserve drafts, current workflow and advanced tooling.
- Scope: frontend only, existing authenticated artifact download route; safe raster images only, no external URLs or new dependencies.
- Current state: implementation and independent review complete. Context is in the right inspector; raster thumbnail opens a centered native modal with explicit download. Canonical historical ticket_id scope preserved.
- Verification:32 component tests,15 full support browser scenarios plus4 repeated final centered-viewer/draft cases at1366/1440/1920/390 pass; build/workspace/diff checks pass. Exact228f59c0c279d8261883b720ab4a688b9529b4bb deployed canonically;9source hashes/schema154/TLS200/3active services verified. Live T-000075 Context4answers, thumbnail/full292x296 image, close/focus restoration and console0 confirmed. No message/upload/status command submitted. No required work remains; staging left running.
- Evidence: docs/SUPPORT_CONTEXT_PREVIEW_ACCEPTANCE_2026-11-05.md and tmp/context-preview-20261105. Backup verified; fixture ports closed. Production/Endpoint unchanged; unrelated edits preserved. Full CI not requested.

## Requester screenshot preview (2026-11-05)

- Goal: requester chat opens screenshots inside Helpdesk with the same thumbnail/modal and separate download as support.
- Actor/job: requester conversation; view support and own screenshots without losing a reply draft.
- Scope/decision: share ChatAttachment and its standalone stylesheet through webapp/src/components; keep canonical cookie-protected artifact route, safe MIME/URL/legacy ticket_id guards and existing requester ownership. No backend/API/schema/dependency changes.
- State: implementation/review complete.20 component tests and7 browser cases (requester1366/1920/390 plus support4widths) pass, including real HTTP download, Escape/backdrop, focus restoration, preserved draft and no overflow/console errors. Build/workspace/diff checks pass.
- Complete: exactcf51046d5f864f11fa4ea1dea40164acf2ce0a0b installed canonically after verified154 backup.10source hashes/retired viewer absence/schema154/TLS200/3active services verified. Live own requester T-000058 thumbnail/full420x100 image/same URL/close-focus/console0 confirmed. No new message/upload/status command; staging left running. No required work remains.
- Evidence: docs/REQUESTER_IMAGE_PREVIEW_ACCEPTANCE_2026-11-05.md and tmp/requester-preview-20261105. Fixture port closed; unrelated edits preserved. Production/Endpoint/native unchanged; full CI not requested.

## Chat file drop and grouped replies (2026-11-05)

- Goal/actor: requester and support can drop screenshots/files over chat, review/remove grouped attachments, and send them with text as one message. Upload is automatic; send remains explicit.
- Scope: existing authenticated upload/message endpoints and permission/lifecycle guards; no backend/schema/dependency changes. Shared drop/draft UI and scoped serial upload queue; keep partial successes and cancel stale callbacks on ticket/audience change.
- State: shared drop/group UI and scoped serial upload queue implemented in requester/support. 32 focused unit tests and 11 desktop/mobile browser scenarios passed; build/workspace checks passed. Independent review has no remaining blockers.
- Complete: exact f69b5632dddbd9adb7d6693b15bacacbc5cb2ae4 installed canonically after verified154 backup.14source hashes/schema154/TLS200/3active services pass. Live own synthetic T-000058 sent one text+PNG+TXT message; reload/image decode/overflow0/console0 verified. Only one event and two artifacts added; ticket/status counts unchanged. Staging left running; no required task work remains.
- Evidence: docs/CHAT_FILE_DROP_ACCEPTANCE_2026-11-05.md and tmp/chat-drop-20261105.11 fixture scenarios verify drops, responsive grouping, partial failure, queueing and privacy; live picker uses same queue. Fixture port closed; unrelated local changes, real tickets, production and Endpoint preserved. Full CI/backend suites not requested for frontend-only change; no push.

## Clipboard screenshots and Studio form files (2026-11-05)

- Goal: Ctrl+V screenshots join requester/support reply drafts; Studio authors can attach images/files to text-field instructions and requesters can attach files to their answers. User explicitly confirmed both Studio uses.
- Scope/constraints: reuse canonical upload/ownership/capability/storage boundaries; no background clipboard reads, remote HTML image fetch or automatic send. Preserve unrelated edits, production and Endpoint. Leave staging running.
- Chat complete: ff8db7ec972745fe0b0731a93380942b5eda157b deployed canonically after154 backup.37 unit/16 browser cases, exact7source hashes/TLS200/3active services pass; live own T58 Ctrl+V preserved text and decoded thumbnail, console0/overflow0. Cleared own draft; no chat/status command. Evidence docs/CHAT_CLIPBOARD_ACCEPTANCE_2026-11-05.md and tmp/chat-paste-20261105.
- Studio state: separate scoped assets/migration155 and atomic ticket claims implemented.137 server units,12 cleanup/reset units, isolated frontend264tests/53files (plus208Studio/copy tests) and6 final browser cases pass. Native mixed paste preserves text; explicit copy provenance rebases materials/idempotent retry. Isolated PostgreSQL:12asset/purge cases +1copy roundtrip pass;26existing scenario regressions pass. Initial older author fixture used support token(403); corrected latest author test passes. Backend/frontend/finalcopy reviews have no remaining findings; purge FK/pre-commit unlink risks resolved.
- Complete: feature dc60f34573602be834bfeebbf58424db6ccbb929 installed canonically after verified154 backup; schema155 and48non-PLANS hashes match. Current descendant860c5677f26f5aabc575089819cfa41da1782124 retains all feature files. Live own unpublished Studio PNG+TXT survive reload; image viewer HTTP200/decoded520x130/console0. No real-ticket or publication command; staging remains running. No required work remains for this attachment scope.
- Evidence: docs/STUDIO_FILES_ACCEPTANCE_2026-11-05.md and tmp/studio-files-20261105, including installed-current.json and staging-instruction-preview.png. Canonical frozen build/workspace/schema checks pass; strictTLS200/3active services/temp test roles0. First live preview overlapped another task restart; retry passed. Full CI not run; three pre-existing DB classification gaps recorded. No production/Endpoint changes or push.


## Requester home redesign (2026-11-05)

- Goal/actor: requester sees a clear create action, own recent tickets and compact profile/computer readiness; implement the first displayed white-sidebar concept on staging.
- Scope: requester shell/home/device guide, existing queries/routes/ownership/consents, no new dependencies/API/schema; preserve unrelated Studio/chat work.
- Decisions: keep profile completion gates, distinguish missing/offline/ambiguous/pending devices; retain no-device request policies. Windows guide keeps screenshots; Linux/ALT uses the existing owner-check assistance form because the current agent has no Linux code UI.
- State: implementation and independent review complete; incorrect Linux intent fixed through failing regression and browser click-through. 64 component checks, build/workspace checks, 11 initial browser cases and final5 home cases at1366/1440/1488/1920/390 pass. No unexpected browser errors/requests or horizontal overflow.
- Complete: exact881cf704f3b28cd41c9a42c71fd452e4a051c058 deployed canonically after verified154 backup;15source hashes/schema154/strictTLS200/3active services match. Live home/list/profile and Windows/Linux guide checked with console0 and HTTP200; no submission or business-count change. Staging remains available; no required task work remains.
- Handoff: docs/superpowers/plans/2026-11-05-requester-home-redesign.md; docs/REQUESTER_HOME_DESIGN_QA_2026-11-05.md; private evidence tmp/requester-home-20261105. Production/Endpoint unchanged; full CI not requested.


## Requester confirmation controls (2026-11-05)

- Goal: employee always sees solution decisions after scrolling to the end of chat.
- Cause: real T-000075 is resolved/pending; controls were before messages inside the transcript scroller while the footer showed a read-only notice.
- Fix: compact bounded footer outside history, also available in description view; existing action flags/access denial preserved. No real ticket decision submitted.
- Verification:25component cases, build/workspace checks,3browser viewport cases passed; confirmation/reopen dispatch, rating expansion, cached401/403/404, long-history scroll and no overflow covered. Independent review has no blockers.
- Complete: runtime860c5677f26f5aabc575089819cfa41da1782124 installed over independently deployed Studio dc60; verified155 backup/4source hashes/health200/3active services and unchanged business counts. Live own synthetic requester ticket confirms3buttons stay visible after scrolling. No decision submitted on T-000075. Staging remains available; production unchanged.
- Evidence: docs/REQUESTER_CONFIRM_CONTROLS_2026-11-05.md and tmp/requester-confirm-controls-20261105. Task is frozen with a private index and its own branch to avoid shared Studio staging.


## Service-name search and missing-service intake (2026-11-05)

- Goal: search actual service names, add Электронный бюджет and ЕИС, offer explicit Не знаю when no matches.
- Cause: search indexed entrances but not offering names; advertised other.unknown was absent from current31published offerings, hiding fallback.
- Changes: additive service rows expand categories without cached scenario launch; explicit public fallback entry; guarded canonical publication of2maps,3entrances each, inheriting current business-system routing/SLA/policies.
- Verification:26Python,33frontend,3browser cases and build/workspace checks pass. Reviewer lock-order/hidden-parent issues fixed with regressions. No new schema/dependencies or ticket commands.
- Complete: runtime f85af9310468780cf87768671043a1e0409684bd installed with verified155 backup,13source hashes,health200 and3active services.2maps published (33offerings); previous74versions/54drafts/76tickets preserved; repeat apply idempotent.26Python/33frontend/3browser checks pass. Real API search/fallback verified; live incomplete-profile guard retained. Staging remains active; production unchanged.
- Handoff: docs/CATALOG_SERVICE_SEARCH_2026-11-05.md; private tmp/catalog-service-search-20261105. Preserve earlier installed requester controls and shared checkout/index.


## Requester symptom search (2026-11-05)

- Goal: ordinary failure/startup/login/opening phrases find different services, keeping named systems/devices specific.
- Cause: literal per-field token matching omitted related symptom phrases and repeated one offering; no result for printer startup.
- Change: curated explicit symptom intents plus noun anchors, offering interleaving and visible offering names; no auth/profile/catalog/schema/dependency changes.
- Verification:53Python/34UI tests, build/workspace and3browser viewport cases pass. Three reviewer precision issues fixed with red/green regressions; followup has no findings.
- Complete: runtime17327fbc981ba1d3261fa0a77f0fb37b863b8550 installed; verified155backup/6source hashes/health200/3active services, unchanged catalog and business counts. Live API generic20distinct, startup7, login13; network and named systems narrowed. Staging active; production unchanged.
- Evidence: docs/CATALOG_SYMPTOM_SEARCH_2026-11-05.md and tmp/catalog-symptom-search-20261105. Shared checkout/index preserved through private freeze on ab80b1a2.


## Preserve resolution SLA on confirmation (2026-11-06)

- Goal: fix and deploy false overdue after requester acceptance, restore T-000075 from verified stop event.
- Cause: closing replaced already stopped resolution_at with closed_at; actual05Nov17:42 solution was before18:47 due, confirmed06Nov09:56.
- Change: preserve stopped SLA, retain close-only fallback and reopen reset. Admin/staging/exact-ticket fingerprinted repair with canonical update and internal audit; no bulk/schema/auth changes.
- Verification:51focusedPython and3browser viewport cases pass; workspace and independent review pass. RealPG rollback/durable audit/idempotence acceptance remains.
- Complete: runtimeb765fd6362686a28209e2aa92839363f961f21bd installed with verified155backups/5source hashes/health200. RealPG flushed-update rollback, audited T75repair and repeat-idempotence pass. Original17:42stop now within18:47target; closed/confirmation/5feedback/75other tickets/21old events preserved;1audit added.3browser viewports and live support UI pass. Staging active; production unchanged.
- Evidence: docs/SLA_CONFIRMATION_FIX_2026-11-06.md and tmp/sla-confirmation-fix-20261106. Private branch/index preserve shared work and prior requester/catalog improvements.


## Preserve requester editing spaces (2026-11-06)

- Goal: stop deleting spaces while typing a new request description and other text-like fields; staging.
- Cause: controlled input rendered normalized string trim() on each keystroke, deleting a trailing space before the next word.
- Fix: render raw editing strings, retain validation/payload/required normalization and numeric/select/checkbox behavior. No API/schema/data changes.
- Verification:3regressions red before fix;141UI tests, build/workspace,3browser viewport cases and independent review pass. Character entry, multiline and dynamic preview/answer covered.
- Complete: runtime587bc6dc3c4bca4b508ece7a5f95514c78f4a49a installed with verified155backup/4source hashes/health200/3active services.141UItests/3browser keyboard-preview-answer cases pass. Real HTTPS shell/assets match installed bytes; all business counts and T75SLArepair preserved. No ticket/profile changes; staging active, production unchanged.
- Evidence: docs/REQUESTER_TEXT_SPACES_FIX_2026-11-06.md and tmp/requester-spaces-fix-20261106. Private branch/index preserve shared work and accepted SLA/catalog changes.


## Requester reopen messages (2026-11-06)

- Goal: requester return reason/comment visible to support and requester; restore2existing T77comments without repeating workflow.
- Cause: reason persisted only in status/quality facts; normal conversation reads chat_message events.
- Fix: one stable canonical public requester message in reopen transaction, postcommit WS publication on3routes, explicit requester rollback/conflict. Operator quality notes stay private.
- Verification:50focusedPython and3browser viewports pass; build/workspace/diff and independent review pass. Recovery source-owner guard tightened with regressions.
- Complete: runtime99f7428692d9627160eac77e2316c42397716462 installed; verified code/data backups, realPG rollback and idempotent2message recovery pass. All originalT77data/76other tickets preserved. Actual support UI shows both reasons/comments with no console warnings/errors; schema155 and strictHTTPShealth200,3services active. Screenshot-step repair continues independently.
- Evidence: docs/REQUESTER_REOPEN_MESSAGES_2026-11-06.md and tmp/reopen-message-fix-20261106. Private index/branch preserve shared work and prior accepted fixes.


## Optional requester screenshots (2026-11-06)

- Goal: remove mandatory screenshot stage from all active maps; preserve pinned sessions and uploads.
- Cause: uploads persist separately but evidence_note required scalar blocks32maps.
- Fix: reviewed legacy effective-definition exception; new canonical publications remove only display stage/coordinate and rewire92edges preserving processing. Batch admin/staging/fingerprint/draft CAS guards; no session retarget or immutable rewrite.
- Verified:147focusedPython/6browser cases, workspace/diff/build and independent review pass. Fresh actual32active/47historical exact patterns accepted; different retired radio pattern guarded with no sessions. Broader legacy noDB fixture failures documented separately.
- Complete: runtime9c247da1f5ae65c5ad131eccc305e3891852486e installed; backup/realPG2publication rollback/32map canonical publication and no-op repeat verified.33active maps have no screenshotstage;77oldversions retained. Independent verified-dump comparison preserves56sessions/7assets/77tickets/18491events and other catalog/SLA rows.3actual0/1/2file sessions advance empty and canonicalpreview200oktrue, rolledback unchanged.147Python/6browserpass; actualadminprofilegate preserved. Schema155,strictHTTPShealth200,3services active. FullCI/committedtestticket/livecomplete-profile browser not performed; details in report.
- Evidence: docs/OPTIONAL_SCREENSHOTS_2026-11-06.md and tmp/optional-screenshots-20261106. Private index preserves shared HEAD/index and prior accepted fixes.


## Bell and Web Push notifications (2026-11-06)

- Goal/scope: chat messages and status changes in the shared bell and browser, including a closed tab.
- Implemented: transactional event-to-notification fanout, actor-scoped SQL reads/counts, durable payload-free VAPID queue, browser opt-in/out and notification-only worker with deduplication/session checks. No new dependencies or Endpoint contracts.
- Verified: 48 focused backend, 28 frontend and 7 full-Chromium fixture cases; build, workspace, diff, one Alembic head 156, inventory and cleanup-profile audits. Requester/support desktop/mobile screenshots inspected; independent review findings fixed.
- Complete: user selected current staging192.168.101.118. Frozen release43e81da89c021fb90de3c8770237739e71d09e23 deployed through canonical installer with selector guards/shared flock. Verified155backup/restore, actual156migration, private0600VAPIDkey, trustedHTTPShealth/worker200, source hashes and3active services. Loopback isolatedPostgreSQL replaces unusable example.test test route;69focusedDB/backend/config/deploy and8schema tests pass;3pre-existing cleanup classifications fixed separately.
- Live acceptance: actualGoogleChrome persistent temporary profile/FCM, no TLS bypass/mocks/CDPpush; both native trusted push events and browser ACKs received with Helpdesk tab closed, both events visible in bell after reopening. Opt-out passed;2synthetic tickets closed,3disposable accounts inactive, no subscriptions/deliveries retained. Production unchanged; fullCI/otherbrowserproviders/fullyterminatedbrowser not accepted.
- Handoff/evidence: docs/BROWSER_NOTIFICATIONS_STAGING_ACCEPTANCE_2026-11-06.md, docs/BROWSER_NOTIFICATIONS.md, task plan and tmp/browser-notifications-launch-20261106. Preserve concurrent/unrelated dirty changes; private release branch commits, no push.

## Notification attention and login instruction (2026-11-06)

- Scope: user-reported active-chat popups, read events retained in bell, and requested small dismissible instruction at login; current test server only.
- Cause/fix: unread-only bell query; loaded chat readiness markers and visible/focused/modal-aware shell read/probe; bounded worker confirmation plus safe read-failure fallback. New actor/scoped read_ticket action requires expected_actor_id to reject stale account tabs. Native help modal with explicit opt-in and remembered per-actor/browser dismissal; no automatic permission request.
- Verification: read-all regression failed before fix; 58 focused UI and 27 backend/real PostgreSQL plus 2 route tests pass, build/workspace pass. Browser coverage includes read-all/reopen, three instruction sizes, native ready-chat silence, emulated unfocused fallback, read-failure fallback and closed-tab push. Independent review findings corrected; final browser/release receipts follow in acceptance report.
- Complete: runtime2573425f1b85f0e5dd83450e357f0e4d36b5e061 installed via guarded canonical release, verified156backup/restore, unchanged key/env/schema, source hashes andHTTPShealth/worker200,3services active. Native Chrome/FCM active chat produces0notices andread+ACK; closed-tab message/status bothreceived+ACK, reopened bell2events thenread-all/reopenempty. Intro/opt-out pass. TestT84/T85closed,2accountsdisabled, existing1subscription retained. No production changes or new dependencies/schema.
- Evidence: docs/NOTIFICATION_ATTENTION_STAGING_ACCEPTANCE_2026-11-06.md, task plan and tmp/notification-attention-20261106. Preserve shared HEAD/index/unrelated dirty files. FullCI/otherrealproviders/fullyterminatedbrowser/OSpopupvisual not accepted; first external status wait timed out, per-type rerun passed.


## Helpdesk Git publication (2026-11-06)

- User requested publication of latest Helpdesk work, then explicitly authorized fixing the review finding and three frontend failures before sending.
- Integrate the existing private feature history through212e5e30 into codex/ui-support-001, preserving31f81cec Studio acceptance and all current source/docs. Keep prior feature commits; no history rewriting.
- Repair notification UI identity aliases across recipient dedup/self suppression, inbox reads/ACKs, browser ownership/fanout and preferences. Unknown principals remain exact-only; ambiguous identities fail closed. No new route/migration/Endpoint contract in this repair.
- Correct stale requester-shell/upload authorization fixtures, strengthen actual-start upload race assertions, and add explicit disabled push config to five browser fixtures. Private audit screenshots are plain local references.
- Verified:1072frontend/173files;32browser cases;175focusedPython/1Linux-onlyskip;95DB cases before separate schema-layer setup errors; separate8schema cases pass; final50notificationDB/policy cases pass; workspace/build/inventory/cleanup-profile/diff checks pass. Red-before/green-after identity and frontend regressions recorded. Independent frozen review has no findings.
- Git-only scope: no deployment or remote service changes; owned local fixtures/PostgreSQL stopped. FullCI/live staging/production signoff not requested. GitNexus unavailable; source/tests reviewed. Machine-local config/temp artifacts remain untracked.
- Exact commands, migration156/config implications and complete164path snapshot manifest: docs/HELPDESK_GIT_PUBLICATION_2026-11-06.md.

## Unified support ticket — 2026-11-09

- User's nine browser comments: merge ordinary dialogue with queue/next action,
  service/requester/device context, Russian quality, full SLA/tools/passport inspector.
- Keep existing mutations and authorization; preserve parallel Studio/catalog changes.
- Implemented inspector composition, compact action, collapse/risk queue, profile/device
  merge and deadline-specific history. Verification and staging receipt:
  `docs/UNIFIED_TICKET_2026_11_09.md` (updated after checks).

### Studio entry-first editor — in progress (2026-11-09)

- User requests catalogue entrances as map roots, metadata/settings in publication, no redundant incoming card for standalone navigation blocks, and simplified toolbar. Preserve schema1–4, existing services/drafts and staging-only release; no migration/runtime change.
- UI implementation and native1366/1920 regression are being verified over installed90fe32ec; task source baseline and73existing maps/drafts,111versions captured. Exact acceptance and final SHA will be recorded in docs/STUDIO_ENTRY_FIRST_STAGING_ACCEPTANCE_2026_11_09.md.

### Support queue actions — in progress (2026-11-09)

- Integrate compact localized action list/detail into the primary queue with shared search, wrapping filters and compatible advanced-route redirect. Preserve approvals, operations, assignees, services and Studio edits.
- Verification and staging receipt will be recorded in docs/SUPPORT_QUEUE_ACTIONS_STAGING_ACCEPTANCE_2026_11_09.md.


## Studio automatic readiness — 2026-11-09

- User requested removing editor create/save portal and ordering publication settings.
- Implemented five live readiness points, saved-revision checks, highlight-only action,
  generic autosave retry and preserved explicit publication consent. Kept map/assessment
  state across navigation; source-policy repair refreshes without editing the draft.
- Focused regressions, full Studio checks and1366/1920 browser evidence; immutable
  staging candidate preserves parallel work. Receipt:
  `docs/STUDIO_READINESS_STAGING_ACCEPTANCE_2026_11_09.md`.

### Support layout modes — in progress (2026-11-09)

- Three reversible queue modes retain the selected ticket/draft; support navigation previews on hover with an independent pin; SLA inspector uses width-based typography/layout. Existing schemas, operations and other workspaces remain intact.
- Checks and staging receipt: docs/SUPPORT_LAYOUT_MODES_STAGING_ACCEPTANCE_2026_11_09.md.

### Support queue rows — complete on staging (2026-11-10)

- Support List+Detail: remove top mode selector/action column; whole-row and keyboard preview keep business actions in ticket. Preserve mobile access, draft and services. Verify component/native/browser behavior and staging-only release.
- Plan and OLA contract explanation: `docs/SUPPORT_QUEUE_ROW_OPEN.md`.


## Settings separation — 2026-11-10

Goal: fix audited settings defects, separate personal/service configuration, deploy and verify staging. Plan: docs/SETTINGS_REFACTOR_2026_11_10.md. Preserve unrelated dirty checkout; create task-only immutable candidate over live staging parent. Next: regression RED/GREEN, split components/routes, checks, review, staging/browser.

### Studio OLA blocks
- 2026-11-10: Add v4 OLA policy attachments, retained-route/terminal precedence, published-rule or manual calendar-minute targets, typed fragments, server simulation/publication and guarded staging enablement. Preserve old schemas, services, drafts and support UI. Focused/backend/frontend/native/browser validation recorded in tmp/studio-ola-block-20261110 and docs/STUDIO_OLA_BLOCKS.md.

# Unified processing deadlines — 2026-11-10

One Russian «Сроки обработки» attachment combines employee and internal support settings independently. Existing SLA/OLA JSON, published services, drafts and user browser tabs are preserved. Plan: `docs/superpowers/plans/2026-11-10-unified-timing.md`. Focused checks:479 backend,445 frontend and4 native browser tests passed. Staging install and live save/reload/compatibility verification pending; production excluded.
