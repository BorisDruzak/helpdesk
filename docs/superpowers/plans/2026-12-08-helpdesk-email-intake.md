# Helpdesk Email Intake Implementation Plan

> Use the linked worktree and track verification with the release candidate.

**Goal** — Turn new messages delivered to the Helpdesk inbox into support tickets, preserve correspondence by email and allow later account registration with access to tickets associated with the proven address.

**Architecture** — Extend the existing Koordinata mail integration. A TLS-only IMAP adapter feeds a bounded, transactional intake service. Durable sender/contact and message records support identity attribution, deduplication, threading and selective portal access. Existing ticket creation, routing, events, attachments, requester authorization and SMTP outbox remain the service boundaries.

**Approved behavior** — One configured inbox, email-only contacts retained without user accounts, operator mapping to employee/contact/organization, source and triage visible in the operator workspace, and ownership established independently through mailbox proof. Shared addresses represent the organization or team. Grant organizational history through explicit membership. Intake defaults to disabled until a test mailbox and sender policy are configured.

## 1. Inbound adapter and message safety

- [ ] Use `server/mail_service/inbound_transport.py` for TLS, size bounds, UIDVALIDITY and UID discovery with a persisted checkpoint supplied by its caller. Use UID FETCH BODY.PEEK and avoid changing flags or deleting mail. Test behavior with fake protocol responses and MIME fixtures.
- [ ] Configure the inbox and credential on the service host. Use a dedicated test inbox. Establish an initial checkpoint explicitly on first connection so existing inbox messages are not turned into requests by default.
- [ ] Decode one From mailbox, subject, text, inline images and attachments. Use a bounded plain-text rendering of HTML and RFC message identifiers. Classify automatic replies, delivery reports, list messages and suspicious/oversized input with explicit outcomes.
- [ ] Trust mail authentication only at an explicitly configured gateway boundary. Verify gateway insertion/stripping semantics in staging. Senders with no gateway verdict go to review. After operator mapping, replies use the exact mapped address and a Helpdesk-generated thread identifier. Portal history requires the independent mailbox proof or shared membership.

## 2. Durable contacts, messages and ticket workflow

- [ ] Extend `server/mail_service/models.py` and add a single Alembic revision. Model contact identity, separate operator attribution and possession proof, inbox readiness/checkpoint, message deduplication and audited processing outcomes. Preserve original mail transport address and contact assignment on each ticket through a foreign-key association.
- [ ] In `server/mail_service/intake.py`, use one DB transaction for message receipt, ticket/event creation and outbound confirmation. Deduplicate both inbox deliveries and repeated message IDs scoped to the sender. A known thread can accept replies only from the registered participant, with either trusted delivery or a matching opaque identifier from a Helpdesk reply sent to the mapped address. Test duplicates, collisions, retry, unrelated From and late/closed replies.
- [ ] Save source `email` and unset classification. Route to the first line or common queue and make manual triage discoverable. Keep system acknowledgements distinct from first response SLA. Use safe artifact storage and ticket-scoped access controls. Add operator categorization if the existing path does not cover catalog-backed intake.
- [ ] Reuse the SMTP outbox for registration acknowledgements and public operator replies with mail thread headers. For email-only contacts keep the two-way workflow independent of user registration. Add a test proving internal comments, automatic mail and untrusted directions cannot result in an outbound reply.

## 3. Mapping and portal access

- [ ] Admin endpoints at `/api/web/admin/mail-intake` (GET status); `/api/web/admin/mail-intake/contacts` (GET with q/limit/offset); `/api/web/admin/mail-intake/contacts/{contact_id}` (PUT). Reuse service settings access and audit. No endpoint returns credentials.
- [ ] Operator endpoints at `/api/web/support/tickets/{ticket_id}/mail-contact` (GET/PUT). Reuse ticket read/write scope plus operator rights. GET returns `{contact: null|Contact, requires_triage: boolean}`. A contact serializes `id, email, state, target_kind, display_name, person_id, organization, department, updated_at, updated_by`. PUT accepts `state, target_kind, display_name, person_id, organization, department`. States are `pending`, `mapped`, `blocked`; kinds are `person`, `external`, `organization` or null. For an internal person, use Registry IDs and resolve official attributes on the server. Keep transport contact separate from authenticated requester ownership.
- [ ] At the requester authorization boundary, expose historical and future personal tickets only to the same eligible account with a proven, current association. Confirmed registration/profile proof uses the existing Koordinata mechanism. Keep shared organization access explicitly scoped. Test create, retroactive history, wrong/unverified address, account address change, shared contact, and verification/association races.

## 4. Operator and administrator UI

- [ ] Extend the existing «Интеграции → Почта» page with receiving status, sender list, search and edit controls. Show test result and a precise message for server-side provisioning.
- [ ] Add origin, pending check, mapping and triage affordances to operator tickets. Reuse directory search and existing permissions, empty/error states, and common queue filtering. Test the admin and operator happy paths, failures, permissions and layout. Browser acceptance uses the project workflow.

## 5. Staging and release

- [ ] Cover migration upgrade, compatibility/downgrade policy, PostgreSQL integration, focused API/UI tests, workspace check, DEV-SCANNER SonarQube + Semgrep, and security-sensitive whole-branch review. Bind evidence to the exact candidate.
- [ ] Verify on isolated staging with an approved test inbox: send, create, map, send again, receive and reply, prevent duplicates, prove address and open history, and reject unauthorized access. Exercise rollback before production. Verify no preexisting mail is imported.
- [ ] Deliver through the documented immutable Helpdesk release procedure after the release gate. Verify live health, feature configuration and a controlled mail smoke using the approved mailbox. Preserve rollback evidence and account for isolated services and test records.
