from types import SimpleNamespace
from uuid import uuid4

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import RegistryDepartment, RegistryPerson, Ticket, UiUser
from app.repos.ticket_admin_config_repo import TicketAdminConfigRepo
from auth import middleware as auth_middleware_module
from auth.context import AuthContext, AuthType
from tests.conftest import TEST_UI_ADMIN_TOKEN, TEST_UI_SUPPORT_TOKEN

pytestmark = [pytest.mark.asyncio, pytest.mark.db_cleanup("full")]

ADMIN = "/api/web/admin/mail-intake"
DIRECTORY = "/api/web/support/mail-contacts/people"
ADMIN_HEADERS = {"Authorization": f"Bearer {TEST_UI_ADMIN_TOKEN}"}
SUPPORT_HEADERS = {"Authorization": f"Bearer {TEST_UI_SUPPORT_TOKEN}"}


@pytest.fixture
def test_client(test_client_light):
    return test_client_light


def _ticket_path(ticket_id):
    return f"/api/web/support/tickets/{ticket_id}/mail-contact"


@pytest.mark.no_db
async def test_mail_intake_status_is_disabled_by_default(monkeypatch):
    from routes import setup_routes

    monkeypatch.delenv("KOORDINATA_MAIL_INBOUND_ENABLED", raising=False)

    @web.middleware
    async def with_admin(request, handler):
        request["auth_context"] = AuthContext("admin", "admin", AuthType.UI_TOKEN)
        return await handler(request)

    app = web.Application(middlewares=[with_admin])
    setup_routes(app)
    async with TestClient(TestServer(app)) as client:
        response = await client.get(ADMIN)
        assert response.status == 200, await response.text()
        assert await response.json() == {"status": "ok", "data": {
            "enabled": False, "configured": False, "inbox_address": None,
            "last_poll_at": None, "last_success_at": None, "last_error": None,
        }}


@pytest.mark.no_db
async def test_mail_contact_cookie_mutation_requires_same_origin(monkeypatch):
    from routes import setup_routes

    async def verify(_self, token):
        if token == "mail-test-session":
            return {"user_login": "admin", "actor_role": "admin", "type": "ui"}
        return None

    monkeypatch.setattr(auth_middleware_module.AuthService, "verify_ui_token", verify)
    app = web.Application(middlewares=[auth_middleware_module.auth_middleware])
    app["state"] = SimpleNamespace(users={})
    setup_routes(app)
    async with TestClient(TestServer(app)) as client:
        response = await client.put(
            f"{ADMIN}/contacts/{uuid4().hex}",
            headers={"Cookie": f"{auth_middleware_module.WEB_SESSION_COOKIE_NAME}=mail-test-session",
                     "Origin": "https://different.example.test"},
            json={"state": "blocked"},
        )
        assert response.status == 403, await response.text()
        assert (await response.json())["error_code"] == "CSRF_ORIGIN_MISMATCH"


async def _seed_contact(test_engine, *, scope=None):
    from mail_service.models import MailInboundContact, MailInboundTicket

    contact_id, ticket_id = uuid4().hex, str(uuid4())
    async with async_sessionmaker(test_engine).begin() as session:
        queue = await TicketAdminConfigRepo(session).create_queue(uuid4().hex, "Other queue") if scope else None
        session.add_all([
            MailInboundContact(id=contact_id, email="sender@example.test", state="pending"),
            Ticket(ticket_id=ticket_id, title="Mail request", description="Mail",
                   status="new", requester_id="email:placeholder", queue_id=queue.id if queue else None,
                   custom_fields={"intake_source": "email", "requires_manual_triage": True}),
        ])
        await session.flush()
        session.add(MailInboundTicket(ticket_id=ticket_id, contact_id=contact_id,
                                      mailbox="support@example.test", authenticated=True))
    return contact_id, ticket_id


async def test_admin_lists_and_filters_contacts_without_returning_possession_metadata(test_client, test_engine):
    contact_id, _ = await _seed_contact(test_engine)
    response = await test_client.get(f"{ADMIN}/contacts?q=SENDER&limit=1&offset=0", headers=ADMIN_HEADERS)
    assert response.status == 200, await response.text()
    data = (await response.json())["data"]
    assert data["total"] == 1
    assert {item["id"] for item in data["contacts"]} == {contact_id}
    assert set(data["contacts"][0]) == {
        "id", "email", "state", "target_kind", "display_name", "person_id", "organization",
        "department", "updated_at", "updated_by",
    }

    literal = await test_client.get(f"{ADMIN}/contacts?q=%25", headers=ADMIN_HEADERS)
    assert (await literal.json())["data"] == {"contacts": [], "total": 0}
    forbidden = await test_client.get(f"{ADMIN}/contacts", headers=SUPPORT_HEADERS)
    assert forbidden.status == 403


async def test_staff_get_and_put_keep_the_canonical_ticket_queue_scope(test_client, test_engine):
    _, ticket_id = await _seed_contact(test_engine, scope="other")
    path = _ticket_path(ticket_id)
    response = await test_client.get(path, headers=SUPPORT_HEADERS)
    assert response.status == 403, await response.text()
    response = await test_client.put(path, headers=SUPPORT_HEADERS, json={"state": "blocked"})
    assert response.status == 403, await response.text()
    response = await test_client.get(path, headers=ADMIN_HEADERS)
    assert response.status == 200, await response.text()
    data = (await response.json())["data"]
    assert data["requires_triage"] is True
    assert data["contact"]["state"] == "pending"


async def test_mapping_uses_official_registry_display_and_records_audit(test_client, test_engine, monkeypatch):
    import config
    from mail_service.models import MailInboundContactAudit

    monkeypatch.setattr(config, "REGISTRY_PORT_MODE", "local")
    contact_id, ticket_id = await _seed_contact(test_engine)
    person_id, department_id = str(uuid4()), str(uuid4())
    async with async_sessionmaker(test_engine).begin() as session:
        session.add(RegistryDepartment(department_id=department_id, name="Official Department"))
        await session.flush()
        session.add(RegistryPerson(
            person_id=person_id, display_name="Official Person", email="private@example.test",
            department_id=department_id, status="active",
        ))

    directory_result = await test_client.get(f"{DIRECTORY}?q=Official", headers=SUPPORT_HEADERS)
    assert directory_result.status == 200, await directory_result.text()
    directory = (await directory_result.json())["data"]["people"]
    assert [(item["person_id"], item["display_name"]) for item in directory] == [(person_id, "Official Person")]
    assert "private@example.test" not in str(directory)

    mismatched = await test_client.put(_ticket_path(ticket_id), headers=SUPPORT_HEADERS, json={
        "state": "mapped", "target_kind": "person", "person_id": str(uuid4()),
    })
    assert mismatched.status == 400
    response = await test_client.put(_ticket_path(ticket_id), headers=SUPPORT_HEADERS, json={
        "state": "mapped", "target_kind": "person", "person_id": person_id,
        "display_name": "Spoofed Name", "department": "Spoofed Department", "organization": "Spoofed Organization",
    })
    assert response.status == 200, await response.text()
    data = (await response.json())["data"]
    assert data["requires_triage"] is True
    contact = data["contact"]
    assert contact["display_name"] == "Official Person"
    assert contact["person_id"] == person_id
    assert contact["email"] == "sender@example.test"
    assert contact["department"] == "Official Department"
    assert contact["organization"] is None
    async with async_sessionmaker(test_engine)() as session:
        audit = (await session.scalars(select(MailInboundContactAudit).where(
            MailInboundContactAudit.contact_id == contact_id,
        ))).one()
        assert audit.actor_id == "support-test"
        assert audit.before["state"] == "pending"
        assert audit.after["person_id"] == person_id


async def test_organization_scope_survives_block_and_membership_is_explicit(test_client, test_engine):
    contact_id, _ = await _seed_contact(test_engine)
    contact_path = f"{ADMIN}/contacts/{contact_id}"
    members_path = f"{contact_path}/members"
    async with async_sessionmaker(test_engine).begin() as session:
        session.add_all([
            UiUser(user_login="active-mail-user", password_hash="test", actor_role="user", is_active=True),
            UiUser(user_login="inactive-mail-user", password_hash="test", actor_role="user", is_active=False),
        ])

    mapped = await test_client.put(contact_path, headers=ADMIN_HEADERS, json={
        "state": "mapped", "target_kind": "organization", "organization": "Shared inbox organization",
    })
    assert mapped.status == 200, await mapped.text()
    bad = await test_client.put(members_path, headers=ADMIN_HEADERS, json={"logins": ["inactive-mail-user"]})
    assert bad.status == 400, await bad.text()
    good = await test_client.put(members_path, headers=ADMIN_HEADERS, json={"logins": ["active-mail-user"]})
    assert good.status == 200, await good.text()
    head = await test_client.head(members_path, headers=ADMIN_HEADERS)
    assert head.status == 200
    stored = await test_client.get(members_path, headers=ADMIN_HEADERS)
    assert (await stored.json())["data"] == {"logins": ["active-mail-user"]}

    blocked = await test_client.put(contact_path, headers=ADMIN_HEADERS, json={"state": "blocked"})
    assert blocked.status == 200, await blocked.text()
    assert (await blocked.json())["data"]["contact"]["target_kind"] == "organization"
    conflict = await test_client.put(contact_path, headers=ADMIN_HEADERS, json={
        "state": "mapped", "target_kind": "external", "display_name": "Personal contact",
    })
    assert conflict.status == 409, await conflict.text()

@pytest.mark.parametrize(("stored_error", "visible_error"), [
    ("inbox_message_failed", "inbox_message_failed"),
    ("IMAP failure: fixture-password", "inbound_poll_failed"),
])
async def test_admin_status_uses_runtime_mailbox_without_exposing_credentials(
    test_client, test_engine, monkeypatch, stored_error, visible_error,
):
    from mail_service.inbound_transport import InboundConfig
    from mail_service.models import MailInboundMailbox
    from mail_service.queue import utcnow
    from web_api import mail_intake_handlers

    config = InboundConfig("localhost", 993, "support@example.test", "fixture-user", "fixture-password")
    monkeypatch.setenv("KOORDINATA_MAIL_INBOUND_ENABLED", "1")
    monkeypatch.setattr(mail_intake_handlers, "load_inbound_config", lambda: config)
    now = utcnow()
    async with async_sessionmaker(test_engine).begin() as session:
        session.add(MailInboundMailbox(
            address=config.address, last_poll_at=now, last_success_at=now, last_error=stored_error,
        ))

    response = await test_client.get(ADMIN, headers=ADMIN_HEADERS)
    assert response.status == 200, await response.text()
    assert await response.json() == {"status": "ok", "data": {
        "enabled": True, "configured": True, "inbox_address": "support@example.test",
        "last_poll_at": now.isoformat(), "last_success_at": now.isoformat(), "last_error": visible_error,
    }}

async def test_staff_first_mapping_requires_access_to_every_linked_ticket(test_client, test_engine, monkeypatch):
    import config
    from mail_service.models import MailInboundTicket

    monkeypatch.setattr(config, "TICKET_QUEUE_MODE", "partitioned")
    contact_id, visible_id = await _seed_contact(test_engine, scope="own")
    other_id = str(uuid4())
    async with async_sessionmaker(test_engine).begin() as session:
        own_ticket = await session.get(Ticket, visible_id)
        queues = TicketAdminConfigRepo(session)
        await queues.put_queue_member(own_ticket.queue_id, "support-test", role_in_queue="member")
        other_queue = await queues.create_queue(uuid4().hex, "Outside operator scope")
        session.add(Ticket(ticket_id=other_id, title="Another request", description="Mail",
                           status="new", requester_id="email:placeholder", queue_id=other_queue.id))
        await session.flush()
        session.add(MailInboundTicket(ticket_id=other_id, contact_id=contact_id,
                                      mailbox="support@example.test", authenticated=True))

    path = _ticket_path(visible_id)
    mapping = {"state": "mapped", "target_kind": "external", "display_name": "First mapping"}
    response = await test_client.put(path, headers=SUPPORT_HEADERS, json=mapping)
    assert response.status == 403, await response.text()
    response = await test_client.get(path, headers=SUPPORT_HEADERS)
    assert response.status == 200, await response.text()
    data = (await response.json())["data"]
    assert data["contact"]["state"] == "pending"
    assert data["can_edit_contact"] is data["can_manage_contact_state"] is False

    async with async_sessionmaker(test_engine).begin() as session:
        other_ticket = await session.get(Ticket, other_id)
        other_ticket.assignee_id = "support-test"

    response = await test_client.get(path, headers=SUPPORT_HEADERS)
    assert (await response.json())["data"]["can_edit_contact"] is True
    response = await test_client.put(path, headers=SUPPORT_HEADERS, json=mapping)
    assert response.status == 200, await response.text()
    data = (await response.json())["data"]
    assert data["contact"]["display_name"] == "First mapping"
    assert data["can_edit_contact"] is data["can_manage_contact_state"] is False


async def test_only_admin_can_block_and_remap_a_mail_contact(test_client, test_engine):
    _, ticket_id = await _seed_contact(test_engine)
    path = _ticket_path(ticket_id)
    response = await test_client.put(path, headers=SUPPORT_HEADERS, json={"state": "blocked"})
    assert response.status == 403, await response.text()

    mapping = {"state": "mapped", "target_kind": "external", "display_name": "First mapping"}
    first = await test_client.put(path, headers=SUPPORT_HEADERS, json=mapping)
    assert first.status == 200, await first.text()
    response = await test_client.put(path, headers=SUPPORT_HEADERS, json={**mapping, "display_name": "Other mapping"})
    assert response.status == 403, await response.text()

    blocked = await test_client.put(path, headers=ADMIN_HEADERS, json={"state": "blocked"})
    assert blocked.status == 200, await blocked.text()
    data = (await blocked.json())["data"]
    assert data["contact"]["state"] == "blocked"
    assert data["can_edit_contact"] is data["can_manage_contact_state"] is True
    response = await test_client.put(path, headers=SUPPORT_HEADERS, json=mapping)
    assert response.status == 403, await response.text()
    restored = await test_client.put(path, headers=ADMIN_HEADERS, json=mapping)
    assert restored.status == 200, await restored.text()

async def test_first_mapping_acknowledges_only_selected_unverified_ticket_once(test_client, test_engine, monkeypatch):
    from mail_service.models import MailDelivery, MailInboundReceipt, MailInboundTicket

    monkeypatch.setenv("KOORDINATA_MAIL_ENABLED", "1")
    monkeypatch.setenv("KOORDINATA_MAIL_INBOUND_ENABLED", "1")
    contact_id, selected_id = await _seed_contact(test_engine)
    other_id = str(uuid4())
    mailbox, sender = "support@example.test", "sender@example.test"
    async with async_sessionmaker(test_engine).begin() as session:
        link = await session.get(MailInboundTicket, selected_id)
        link.authenticated = False
        session.add(Ticket(ticket_id=other_id, title="Another request", description="Other",
                           status="new", requester_id="email:placeholder"))
        await session.flush()
        session.add(MailInboundTicket(ticket_id=other_id, contact_id=contact_id,
                                      mailbox=mailbox, authenticated=False))
        for uid, ticket_id in enumerate((selected_id, other_id), start=1):
            session.add(MailInboundReceipt(
                mailbox=mailbox, uidvalidity=1, uid=uid, ticket_id=ticket_id, sender=sender,
                message_id=f"<unverified-{uid}@example.test>", authenticated=False, outcome="created",
            ))

    mapping = {"state": "mapped", "target_kind": "external", "display_name": "Reviewed sender"}
    response = await test_client.put(_ticket_path(selected_id), headers=SUPPORT_HEADERS, json=mapping)
    assert response.status == 200, await response.text()
    data = (await response.json())["data"]
    assert data["contact"]["state"] == "mapped"
    assert data["sender_authenticated"] is False
    repeated = await test_client.put(_ticket_path(selected_id), headers=ADMIN_HEADERS, json=mapping)
    assert repeated.status == 200, await repeated.text()

    async with async_sessionmaker(test_engine)() as session:
        deliveries = (await session.scalars(
            select(MailDelivery).where(MailDelivery.inbound_contact_id == contact_id),
        )).all()
        assert len(deliveries) == 1
        acknowledgment = deliveries[0]
        assert acknowledgment.ticket_id == selected_id
        assert acknowledgment.kind == "intake_ack"
        assert acknowledgment.status == "intake_pending"
        assert acknowledgment.thread_parent == "<unverified-1@example.test>"
        assert acknowledgment.inbound_event_id is None
        assert acknowledgment.secret is acknowledgment.public_status is None
        assert (await session.get(MailInboundTicket, selected_id)).authenticated is False
