import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from cryptography.fernet import Fernet
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import RegistryPerson, RegistryPersonIdentity, Ticket, UiUser
from auth.password_service import hash_password
from mail_service import accounts, registration
from mail_service.config import MailConfig
from mail_service.models import MailAddress, MailDelivery
from requester.identity_service import RequesterIdentityResolver


pytestmark = pytest.mark.db_cleanup("full")
PASSWORD = "test-requester-password"


@pytest.fixture
def sessions(test_engine):
    return async_sessionmaker(test_engine, expire_on_commit=False)


@pytest.fixture
def mail_config():
    return MailConfig(
        "localhost", 465, "implicit", "portal@example.test", "https://portal.example.test",
        Fernet(Fernet.generate_key()),
    )


async def _link_ticket(session, contact_id, *, authenticated=True, requester_id="email-intake", **values):
    from mail_service.models import MailInboundTicket

    ticket = Ticket(
        ticket_id=str(uuid4()), title="Mail intake test", description="Mail content",
        status="new", requester_id=requester_id, **values,
    )
    session.add(ticket)
    await session.flush()
    session.add(MailInboundTicket(
        ticket_id=ticket.ticket_id, contact_id=contact_id, mailbox="intake@example.test", authenticated=authenticated,
    ))
    return ticket


async def _confirm_registration(session, config, login, email):
    request_id = str(uuid4())
    await registration.issue_code(session, config, request_id, email)
    delivery = await session.scalar(select(MailDelivery).where(
        MailDelivery.login == request_id, MailDelivery.kind == "registration_code",
    ))
    code = config.cipher.decrypt(delivery.secret).decode()
    challenge = await registration.check_code(session, request_id, email, code)
    assert await registration.confirm_registration_address(session, challenge, login, False)


async def _prepare_profile_confirmation(session, config, login, email):
    assert await accounts.set_address(session, config, login, PASSWORD, email)
    delivery = await session.scalar(select(MailDelivery).where(
        MailDelivery.login == login, MailDelivery.kind == "confirm",
    ))
    return config.cipher.decrypt(delivery.secret).decode()


@pytest.mark.asyncio
@pytest.mark.parametrize("confirm_with", ["registration", "profile"])
async def test_proof_opens_old_and_new_mapped_mail(sessions, mail_config, confirm_with):
    from mail_service.models import MailInboundContact

    email = f"sender-{confirm_with}@example.test"
    login, other = "mail-requester", "mail-outsider"
    contact_id = uuid4().hex
    async with sessions.begin() as session:
        session.add_all(UiUser(user_login=user, password_hash=hash_password(PASSWORD)) for user in (login, other))
        session.add(MailInboundContact(id=contact_id, email=email, state="pending"))
        await session.flush()
        old = await _link_ticket(session, contact_id, created_at=datetime.now(timezone.utc) - timedelta(days=30))
        unverified = await _link_ticket(session, contact_id, authenticated=False, requester_id=login)
        await _confirm_registration(session, mail_config, other, "unrelated@example.test")
        if confirm_with == "profile":
            token = await _prepare_profile_confirmation(session, mail_config, login, email)

    async with sessions.begin() as session:
        resolver = RequesterIdentityResolver(session)
        assert await resolver.get_ticket(actor_id=login, ticket_id=old.ticket_code) is None
        assert await resolver.get_ticket(actor_id=other, ticket_id=old.ticket_id) is None
        assert await resolver.get_ticket(actor_id=login, ticket_id=unverified.ticket_id) is None
        if confirm_with == "registration":
            await _confirm_registration(session, mail_config, login, email)
        else:
            assert await accounts.use_link(session, "confirm", token)

    async with sessions.begin() as session:
        resolver = RequesterIdentityResolver(session)
        fresh = await _link_ticket(session, contact_id)
        contact = await session.get(MailInboundContact, contact_id)
        assert contact.owner_login == login
        assert await resolver.get_ticket(actor_id=login, ticket_id=old.ticket_code) is None
        contact.state, contact.target_kind = "mapped", "external"
        assert (await resolver.get_ticket(actor_id=login, ticket_id=old.ticket_code)).ticket_id == old.ticket_id
        assert {ticket.ticket_id for ticket in await resolver.list_tickets(actor_id=login)} == {
            old.ticket_id, fresh.ticket_id, unverified.ticket_id,
        }
        assert await resolver.get_ticket(actor_id=other, ticket_id=fresh.ticket_id) is None


@pytest.mark.asyncio
async def test_mapped_unverified_mail_history_requires_confirmed_address(sessions, mail_config):
    from mail_service.models import MailInboundContact, MailInboundTicket

    login, other, email = "mapped-mail-owner", "different-mail-owner", "mapped-unverified@example.test"
    async with sessions.begin() as session:
        session.add_all(UiUser(user_login=user, password_hash=hash_password(PASSWORD)) for user in (login, other))
        contact = MailInboundContact(id=uuid4().hex, email=email, state="mapped", target_kind="external")
        session.add(contact)
        await session.flush()
        imported = await _link_ticket(session, contact.id, authenticated=False, requester_id=login)
        ordinary = Ticket(
            ticket_id=str(uuid4()), title="Existing web request", description="",
            status="new", requester_id=other, custom_fields={"intake_source": "email"},
        )
        session.add(ordinary)
        await _confirm_registration(session, mail_config, other, "different@example.test")
        token = await _prepare_profile_confirmation(session, mail_config, login, email)

    async with sessions.begin() as session:
        resolver = RequesterIdentityResolver(session)
        assert await resolver.get_ticket(actor_id=login, ticket_id=imported.ticket_id) is None
        assert await resolver.get_ticket(actor_id=other, ticket_id=ordinary.ticket_id) is not None
        assert await accounts.use_link(session, "confirm", token)

    async with sessions.begin() as session:
        resolver = RequesterIdentityResolver(session)
        restored = await resolver.get_ticket(actor_id=login, ticket_id=imported.ticket_code)
        assert restored is not None and restored.ticket_id == imported.ticket_id
        assert await resolver.get_ticket(actor_id=other, ticket_id=imported.ticket_id) is None
        assert (await session.get(MailInboundTicket, imported.ticket_id)).authenticated is False


@pytest.mark.asyncio
async def test_revoked_mailbox_access_does_not_transfer_to_newly_verified_login(sessions, mail_config):
    from mail_service.models import MailInboundContact

    email = "reused@example.test"
    original, subsequent = "original-requester", "next-requester"
    contact_id = uuid4().hex
    async with sessions.begin() as session:
        session.add_all(UiUser(user_login=user, password_hash=hash_password(PASSWORD))
                        for user in (original, subsequent))
        session.add(MailInboundContact(id=contact_id, email=email, state="mapped", target_kind="external"))
        await session.flush()
        ticket = await _link_ticket(session, contact_id, requester_id=original)
        await _confirm_registration(session, mail_config, original, email)

    async with sessions.begin() as session:
        resolver = RequesterIdentityResolver(session)
        assert await resolver.get_ticket(actor_id=original, ticket_id=ticket.ticket_id) is not None
        address = await session.get(MailAddress, original)
        address.blocked = True
        assert await resolver.get_ticket(actor_id=original, ticket_id=ticket.ticket_id) is None
        address.blocked = False
        await _prepare_profile_confirmation(session, mail_config, original, "replacement@example.test")
        token = await _prepare_profile_confirmation(session, mail_config, subsequent, email)
        assert await accounts.use_link(session, "confirm", token)
        assert (await session.get(MailInboundContact, contact_id)).owner_login == original
        assert await resolver.get_ticket(actor_id=original, ticket_id=ticket.ticket_id) is None
        assert await resolver.get_ticket(actor_id=subsequent, ticket_id=ticket.ticket_id) is None


@pytest.mark.asyncio
async def test_recreated_login_does_not_inherit_mailbox_history(sessions, mail_config):
    from mail_service.models import MailInboundContact

    login, email = "reused-login", "same-address@example.test"
    async with sessions.begin() as session:
        account = UiUser(user_login=login, password_hash=hash_password(PASSWORD))
        contact = MailInboundContact(id=uuid4().hex, email=email, state="mapped", target_kind="external")
        session.add_all([account, contact])
        await session.flush()
        ticket = await _link_ticket(session, contact.id)
        await _confirm_registration(session, mail_config, login, email)
        assert await RequesterIdentityResolver(session).get_ticket(actor_id=login, ticket_id=ticket.ticket_id) is not None
        await session.delete(account)

    async with sessions.begin() as session:
        session.add(UiUser(
            user_login=login, password_hash=hash_password(PASSWORD), created_at=account.created_at + timedelta(seconds=1),
        ))
        await session.flush()
        token = await _prepare_profile_confirmation(session, mail_config, login, email)
        assert await accounts.use_link(session, "confirm", token)
        assert await RequesterIdentityResolver(session).get_ticket(actor_id=login, ticket_id=ticket.ticket_id) is None


@pytest.mark.asyncio
async def test_person_mapping_requires_current_resolved_identity(sessions, mail_config):
    from mail_service.models import MailInboundContact

    login, email = "mapped-sender", "person@example.test"
    contact_id, person_id, other_id = uuid4().hex, str(uuid4()), str(uuid4())
    async with sessions.begin() as session:
        session.add(UiUser(user_login=login, password_hash=hash_password(PASSWORD)))
        session.add_all(RegistryPerson(person_id=value, display_name="Test person", status="active")
                        for value in (person_id, other_id))
        await session.flush()
        contact = MailInboundContact(id=contact_id, email=email, state="mapped", target_kind="person", person_id=other_id)
        session.add_all([contact, RegistryPersonIdentity(
            person_id=person_id, provider="ui_login", identifier=login, normalized_identifier=login,
            verified=True, source="test",
        )])
        await session.flush()
        ticket = await _link_ticket(session, contact.id, requester_person_id=person_id)
        await _confirm_registration(session, mail_config, login, email)
        resolver = RequesterIdentityResolver(session)
        assert await resolver.get_ticket(actor_id=login, ticket_id=ticket.ticket_id) is None
        contact.person_id = person_id
        assert await resolver.get_ticket(actor_id=login, ticket_id=ticket.ticket_id) is not None
        contact.state = "blocked"
        assert await resolver.get_ticket(actor_id=login, ticket_id=ticket.ticket_id) is None


@pytest.mark.asyncio
async def test_shared_mail_uses_explicit_membership_instead_of_mailbox_proof(sessions, mail_config):
    from mail_service.models import MailInboundContact, MailInboundContactMember

    email, mailbox_owner, member_login = "shared@example.test", "shared-mailbox-owner", "shared-portal-member"
    contact_id = uuid4().hex
    async with sessions.begin() as session:
        session.add_all(UiUser(user_login=login, password_hash=hash_password(PASSWORD))
                        for login in (mailbox_owner, member_login))
        contact = MailInboundContact(
            id=contact_id, email=email, state="mapped", target_kind="organization", organization="Test team",
        )
        session.add(contact)
        await session.flush()
        ticket = await _link_ticket(session, contact.id)
        unverified = await _link_ticket(session, contact.id, authenticated=False)
        await _confirm_registration(session, mail_config, mailbox_owner, email)
        resolver = RequesterIdentityResolver(session)
        assert contact.owner_login is None
        assert await resolver.get_ticket(actor_id=mailbox_owner, ticket_id=ticket.ticket_id) is None
        assert await resolver.get_ticket(actor_id=member_login, ticket_id=ticket.ticket_id) is None
        member = MailInboundContactMember(contact_id=contact_id, login=member_login)
        session.add(member)
        assert await resolver.get_ticket(actor_id=member_login, ticket_id=ticket.ticket_id) is not None
        assert await resolver.get_ticket(actor_id=member_login, ticket_id=unverified.ticket_id) is not None
        await session.delete(member)
        assert await resolver.get_ticket(actor_id=member_login, ticket_id=ticket.ticket_id) is None
        assert await resolver.get_ticket(actor_id=member_login, ticket_id=unverified.ticket_id) is None


@pytest.mark.asyncio
async def test_mailbox_confirmed_before_first_intake_can_claim_contact(sessions, mail_config):
    from mail_service.inbound_identity import claim_verified_mailbox, lock_inbound_address
    from mail_service.models import MailInboundContact

    login, email = "verified-first", "verified-first@example.test"
    async with sessions.begin() as session:
        session.add(UiUser(user_login=login, password_hash=hash_password(PASSWORD)))
        await session.flush()
        await _confirm_registration(session, mail_config, login, email)

    async with sessions.begin() as session:
        await lock_inbound_address(session, email)
        contact = MailInboundContact(id=uuid4().hex, email=email, state="mapped", target_kind="external")
        session.add(contact)
        await session.flush()
        assert await claim_verified_mailbox(session, email) == login
        ticket = await _link_ticket(session, contact.id)
        assert await RequesterIdentityResolver(session).get_ticket(actor_id=login, ticket_id=ticket.ticket_id) is not None


@pytest.mark.asyncio
async def test_confirmation_racing_first_intake_keeps_verified_owner(sessions, mail_config):
    from mail_service.inbound_identity import claim_verified_mailbox, lock_inbound_address
    from mail_service.models import MailInboundContact

    login, email, contact_id = "concurrent-proof", "concurrent@example.test", uuid4().hex
    async with sessions.begin() as session:
        session.add(UiUser(user_login=login, password_hash=hash_password(PASSWORD)))
        await session.flush()
        token = await _prepare_profile_confirmation(session, mail_config, login, email)

    confirmation_backend = asyncio.get_running_loop().create_future()

    async def confirm():
        async with sessions.begin() as session:
            confirmation_backend.set_result(await session.scalar(select(func.pg_backend_pid())))
            return await accounts.use_link(session, "confirm", token)

    async with sessions.begin() as session:
        await lock_inbound_address(session, email)
        session.add(MailInboundContact(id=contact_id, email=email, state="pending"))
        await session.flush()
        assert await claim_verified_mailbox(session, email) is None
        intake_pid = await session.scalar(select(func.pg_backend_pid()))
        confirmation = asyncio.create_task(confirm())
        try:
            async with asyncio.timeout(5):
                confirmation_pid = await confirmation_backend
                while intake_pid not in await session.scalar(select(func.pg_blocking_pids(confirmation_pid))):
                    assert not confirmation.done(), "confirmation should wait for the sender's intake transaction"
                    await asyncio.sleep(0.01)
        finally:
            await session.commit()
            confirmed = await asyncio.wait_for(confirmation, timeout=5)
        assert confirmed

    async with sessions.begin() as session:
        assert (await session.get(MailInboundContact, contact_id)).owner_login == login


@pytest.mark.asyncio
async def test_mail_requester_downloads_only_public_chat_attachments(sessions, mail_config):
    from app.db.models import Artifact, TicketEvent
    from app.services.artifact_service import ArtifactService, FORBIDDEN
    from auth.context import AuthContext, AuthType
    from mail_service.models import MailInboundContact

    login, email = "attachment-requester", "attachments@example.test"
    async with sessions.begin() as session:
        session.add(UiUser(user_login=login, password_hash=hash_password(PASSWORD)))
        contact = MailInboundContact(id=uuid4().hex, email=email, state="mapped", target_kind="external")
        session.add(contact)
        await session.flush()
        ticket = await _link_ticket(session, contact.id)
        await _confirm_registration(session, mail_config, login, email)

        attachment_ids = {name: str(uuid4()) for name in (
            "inbound", "public_reply", "internal_note", "legacy_internal_note", "diagnostic", "unattached",
        )}
        for name, artifact_id in attachment_ids.items():
            session.add(Artifact(
                artifact_id=artifact_id, ticket_id=ticket.ticket_id, storage_path=f"{name}.pdf",
                original_name=f"{name}.pdf", mime_type="application/pdf", size_bytes=1, sha256="0" * 64,
            ))
        events = (
            ("chat_message", {"visibility": "public", "sender_role": "user", "source": "email",
                              "attachments": [{"artifact_id": attachment_ids["inbound"]}]}),
            ("chat_message", {"visibility": "public", "sender_role": "support",
                              "attachment_refs": [attachment_ids["public_reply"]]}),
            ("chat_message", {"visibility": "internal", "sender_role": "support",
                              "attachment_refs": [attachment_ids["internal_note"]]}),
            ("chat_message", {"details": {"visibility": "internal"}, "sender_role": "support",
                              "attachment_refs": [attachment_ids["legacy_internal_note"]]}),
            ("tool_call_result", {"artifacts": [{"artifact_id": attachment_ids["diagnostic"]}]}),
        )
        session.add_all(TicketEvent(ticket_id=ticket.ticket_id, event_type=kind, payload=payload)
                        for kind, payload in events)

    async with sessions.begin() as session:
        service = ArtifactService(session)
        actor = AuthContext(login, "user", AuthType.UI_TOKEN)
        for name in ("inbound", "public_reply"):
            artifact, reason = await service.get_artifact_for_download(attachment_ids[name], actor)
            assert artifact is not None and artifact.artifact_id == attachment_ids[name]
            assert reason is None
        for name in ("internal_note", "legacy_internal_note", "diagnostic", "unattached"):
            assert await service.get_artifact_for_download(attachment_ids[name], actor) == (None, FORBIDDEN)


async def _shared_mail_ticket(session, *logins):
    from mail_service.models import MailInboundContact, MailInboundContactMember

    contact = MailInboundContact(
        id=uuid4().hex, email="shared-attachments@example.test", state="mapped",
        target_kind="organization", organization="Test team",
    )
    session.add(contact)
    session.add_all(UiUser(user_login=login, password_hash="fixture") for login in logins)
    await session.flush()
    session.add_all(MailInboundContactMember(contact_id=contact.id, login=login) for login in logins)
    return await _link_ticket(session, contact.id), contact.id


@pytest.mark.asyncio
async def test_mail_attachment_draft_is_private_to_uploader_until_sent(sessions, test_client_light, monkeypatch, tmp_path):
    from app.db.models import Artifact
    from tests.test_ticket_attachment_upload_db import form, headers
    from uploads import handlers

    uploader, colleague = "draft-uploader", "draft-colleague"
    monkeypatch.setattr(handlers, "UPLOAD_DIR", tmp_path)
    async with sessions.begin() as session:
        ticket, _ = await _shared_mail_ticket(session, uploader, colleague)

    uploaded = await test_client_light.post("/api/upload", headers=headers(uploader), data=form(ticket.ticket_id))
    assert uploaded.status == 200, await uploaded.text()
    draft = await uploaded.json()
    async with sessions.begin() as session:
        artifact = await session.get(Artifact, draft["artifact_id"])
        account = await session.get(UiUser, uploader)
        assert artifact.mail_requester_upload_login == uploader
        assert artifact.mail_requester_upload_created_at == account.created_at

    owner_preview = await test_client_light.get(draft["url"], headers=headers(uploader))
    assert owner_preview.status == 200, await owner_preview.text()
    assert await owner_preview.read() == b"browser proof"
    assert (await test_client_light.get(draft["url"], headers=headers(colleague))).status == 403
    send_path = f"/api/web/requester/tickets/{ticket.ticket_id}/message"
    message = {"attachment_refs": [draft["artifact_id"]]}
    assert (await test_client_light.post(send_path, headers=headers(colleague), json=message)).status == 400
    published = await test_client_light.post(send_path, headers=headers(uploader), json=message)
    assert published.status == 200, await published.text()
    public = await test_client_light.get(draft["url"], headers=headers(colleague))
    assert public.status == 200, await public.text()
    assert await public.read() == b"browser proof"
    assert (await test_client_light.post(send_path, headers=headers(colleague), json=message)).status == 200


@pytest.mark.asyncio
async def test_mail_requester_message_rejects_internal_and_prior_account_drafts(
    sessions, test_client_light, monkeypatch, tmp_path,
):
    from app.db.models import Artifact, TicketEvent
    from mail_service.models import MailInboundContactMember
    from tests.test_ticket_attachment_upload_db import form, headers
    from uploads import handlers

    login = "mail-recreated-uploader"
    monkeypatch.setattr(handlers, "UPLOAD_DIR", tmp_path)
    internal_id = str(uuid4())
    async with sessions.begin() as session:
        ticket, contact_id = await _shared_mail_ticket(session, login)
        session.add(Artifact(
            artifact_id=internal_id, ticket_id=ticket.ticket_id, storage_path="internal.txt", original_name="internal.txt",
            mime_type="text/plain", size_bytes=1, sha256="0" * 64,
        ))
        session.add(TicketEvent(ticket_id=ticket.ticket_id, event_type="chat_message", payload={
            "sender_role": "support", "visibility": "internal", "attachment_refs": [internal_id],
        }))

    send_path = f"/api/web/requester/tickets/{ticket.ticket_id}/message"
    rejected = await test_client_light.post(send_path, headers=headers(login), json={"attachment_refs": [internal_id]})
    assert rejected.status == 400, await rejected.text()
    uploaded = await test_client_light.post("/api/upload", headers=headers(login), data=form(ticket.ticket_id))
    assert uploaded.status == 200, await uploaded.text()
    draft = await uploaded.json()

    async with sessions.begin() as session:
        original = await session.get(UiUser, login)
        created_at = original.created_at
        await session.delete(original)
    async with sessions.begin() as session:
        session.add(UiUser(user_login=login, password_hash="fixture", created_at=created_at + timedelta(seconds=1)))
        await session.flush()
        session.add(MailInboundContactMember(contact_id=contact_id, login=login))

    assert (await test_client_light.get(draft["url"], headers=headers(login))).status == 403
    rejected = await test_client_light.post(
        send_path, headers=headers(login), json={"attachment_refs": [draft["artifact_id"]]},
    )
    assert rejected.status == 400, await rejected.text()
    async with sessions.begin() as session:
        assert not await session.scalar(select(TicketEvent.id).where(
            TicketEvent.ticket_id == ticket.ticket_id, TicketEvent.payload["visibility"].astext == "public",
        ))
