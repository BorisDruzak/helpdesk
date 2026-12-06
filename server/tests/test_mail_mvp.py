
import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select, update


pytestmark = pytest.mark.db_cleanup("full")


@pytest.mark.asyncio
@pytest.mark.parametrize("address_state", ["confirmed", "legacy_confirmed", "unconfirmed", "absent"])
async def test_local_requester_login_requires_mail_acknowledgment_without_verifying_address(
    test_engine, test_app_light, monkeypatch, address_state,
):
    from aiohttp.test_utils import TestClient, TestServer
    from cryptography.fernet import Fernet
    from sqlalchemy.ext.asyncio import async_sessionmaker

    import config as config_module
    from app.db.models import UiToken, UiUser
    from auth.password_service import hash_password
    from auth.rate_limit import reset_rate_limits
    from mail_service.config import MailConfig
    from mail_service.models import MailAddress, MailDelivery
    from web_api.mail_handlers import CONFIG_KEY

    reset_rate_limits()
    monkeypatch.setattr(config_module, "AUTH_UI_DB_USERS_ENABLED", True)
    monkeypatch.setenv("KOORDINATA_MAIL_REQUIRE_LOGIN_CONSENT", "1")
    test_app_light[CONFIG_KEY] = MailConfig(
        "localhost", 465, "implicit", "portal@example.test", "https://portal.example.test",
        Fernet(Fernet.generate_key()), ticket_mail=True,
    )
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    login, password = "smtp-login-case", "test-requester-password"
    stored_login = "SMTP-Login-Case" if address_state == "legacy_confirmed" else login
    credentials = {"login": login, "password": password}
    confirmed_at = datetime.now(timezone.utc) if address_state in {"confirmed", "legacy_confirmed"} else None
    async with sessions.begin() as session:
        session.add(UiUser(user_login=stored_login, password_hash=hash_password(password), actor_role="user"))
        await session.flush()
        if address_state != "absent":
            session.add(MailAddress(login=stored_login, email="login@example.test", version="1", confirmed_at=confirmed_at))

    async with TestClient(TestServer(test_app_light)) as client:
        capabilities = await client.get("/api/web/session/capabilities")
        assert (await capabilities.json())["data"]["ticket_email_login_consent_required"] is True
        rejected = await client.post("/api/web/session/login", json=credentials)
        assert rejected.status == 400
        assert (await rejected.json())["error_code"] == "TICKET_EMAIL_CONSENT_REQUIRED"
        assert not rejected.cookies
        spoofed = await client.post("/api/web/session/login", json={**credentials, "ticket_email_consent": "true"})
        assert spoofed.status == 400
        invalid = await client.post("/api/web/session/login", json={**credentials, "password": "wrong-password"})
        assert invalid.status == 401
        async with sessions.begin() as session:
            assert await session.scalar(select(UiToken).where(UiToken.user_login == login)) is None
        accepted = await client.post("/api/web/session/login", json={**credentials, "ticket_email_consent": True})
        assert accepted.status == 200 and accepted.cookies

    async with sessions.begin() as session:
        address = await session.get(MailAddress, stored_login)
        if address_state == "absent":
            assert address is None
        else:
            assert address.confirmed_at == confirmed_at
            assert address.ticket_notifications is (confirmed_at is not None)
        assert await session.scalar(select(MailDelivery.id).where(MailDelivery.login == stored_login)) is None


@pytest.mark.no_db
def test_email_registration_fields_and_public_support_reply_projection():
    from web_api.dto.session import WebRequesterRegisterRequest
    from mail_service.ticket_events import is_public_support_reply
    from shared.redaction import REDACTED, redact_sensitive_payload

    assert {"email", "email_code"} <= set(WebRequesterRegisterRequest.model_fields)
    assert redact_sensitive_payload({"email_code": "01234567"}) == {"email_code": REDACTED}
    assert is_public_support_reply({"visibility": "public", "sender_role": "support", "sender_actor_id": "support"})
    assert not is_public_support_reply({"visibility": "internal", "sender_role": "support", "sender_actor_id": "support"})
    assert not is_public_support_reply({"visibility": "public", "sender_role": "user", "sender_actor_id": "requester"})
    assert not is_public_support_reply({"visibility": "public", "sender_role": "support"})
    assert not is_public_support_reply({"sender_role": "support"})


@pytest.mark.asyncio
async def test_signup_code_proves_email_and_is_consumed_with_account(test_engine):
    from cryptography.fernet import Fernet
    from auth.requester_registration import RegistrationEmailRequired, register_requester
    from mail_service.config import MailConfig
    from mail_service.models import MailAddress, MailDelivery, MailRegistrationCode
    from mail_service.registration import InvalidRegistrationCode, issue_code
    from tests.test_requester_registration_db import fixture

    maker, payload = await fixture(test_engine, with_mail=False)
    email = "signup@example.test"
    config = MailConfig("localhost", 465, "implicit", "portal@example.test", "https://portal.example.test",
                        Fernet(Fernet.generate_key()))
    async with maker.begin() as session:
        with pytest.raises(RegistrationEmailRequired):
            await register_requester(session, payload)
    async with maker.begin() as session:
        await issue_code(session, config, payload["request_id"], email)
        await issue_code(session, config, payload["request_id"], email)
        deliveries = (await session.scalars(select(MailDelivery).where(MailDelivery.kind == "registration_code"))).all()
        assert len(deliveries) == 1
        code = config.cipher.decrypt(deliveries[0].secret).decode()
        assert len(code) == 8 and code.isascii() and code.isdigit()

    async with maker.begin() as session:
        with pytest.raises(InvalidRegistrationCode):
            await register_requester(session, {**payload, "email": email})
        wrong_code = f"{(int(code) + 1) % 100_000_000:08d}"
        with pytest.raises(InvalidRegistrationCode):
            await register_requester(session, {**payload, "email": email, "email_code": wrong_code})
    async with maker.begin() as session:
        challenge = await session.get(MailRegistrationCode, payload["request_id"])
        assert challenge.failed_attempts == 1 and challenge.consumed_at is None
        with pytest.raises(InvalidRegistrationCode):
            await register_requester(session, {**payload, "email": "other@example.test", "email_code": code})
        created = await register_requester(session, {**payload, "email": email, "email_code": code, "email_notifications": True})
        address = await session.get(MailAddress, created["user_login"])
        assert address.email == email and address.confirmed_at and address.ticket_notifications
        assert challenge.consumed_at
        replay = await register_requester(session, {**payload, "email": email, "email_notifications": True})
        assert replay["user_login"] == created["user_login"] and replay["replayed"]
        with pytest.raises(InvalidRegistrationCode):
            await register_requester(session, {**payload, "request_id": str(uuid4()), "email": email, "email_code": code})


@pytest.mark.asyncio
async def test_signup_code_limits_attempts_and_expiry(test_engine):
    from cryptography.fernet import Fernet
    from sqlalchemy.ext.asyncio import async_sessionmaker
    from mail_service.config import MailConfig
    from mail_service.models import MailDelivery, MailRegistrationCode
    from mail_service.registration import InvalidRegistrationCode, MAX_ATTEMPTS, check_code, issue_code

    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    request_id, other_request = str(uuid4()), str(uuid4())
    email = "code-limits@example.test"
    config = MailConfig("localhost", 465, "implicit", "portal@example.test", "https://portal.example.test",
                        Fernet(Fernet.generate_key()))
    async with sessions.begin() as session:
        await issue_code(session, config, request_id, email)
        await issue_code(session, config, other_request, email)
        assert await session.get(MailRegistrationCode, other_request) is None
        job = await session.scalar(select(MailDelivery).where(MailDelivery.login == request_id))
        code = config.cipher.decrypt(job.secret).decode()
        wrong_code = f"{(int(code) + 1) % 100_000_000:08d}"
        for _ in range(MAX_ATTEMPTS):
            with pytest.raises(InvalidRegistrationCode):
                await check_code(session, request_id, email, wrong_code)
        with pytest.raises(InvalidRegistrationCode):
            await check_code(session, request_id, email, code)
        challenge = await session.get(MailRegistrationCode, request_id)
        assert challenge.failed_attempts == MAX_ATTEMPTS
        challenge.failed_attempts = 0
        challenge.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        with pytest.raises(InvalidRegistrationCode):
            await check_code(session, request_id, email, code)


@pytest.mark.no_db
def test_staging_recipient_scope_and_systemd_credentials(monkeypatch, tmp_path):
    from cryptography.fernet import Fernet
    from mail_service.config import load_config

    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))
    monkeypatch.setenv("KOORDINATA_MAIL_ENABLED", "1")
    monkeypatch.setenv("KOORDINATA_MAIL_SMTP_HOST", "localhost")
    monkeypatch.setenv("KOORDINATA_MAIL_FROM", "portal@example.test")
    monkeypatch.setenv("KOORDINATA_MAIL_ORIGIN", "https://portal.example.test")
    monkeypatch.setenv("KOORDINATA_MAIL_RECIPIENT_ALLOWLIST", "pilot@example.test")
    (tmp_path / "koordinata-smtp-user").write_text("portal@example.test\n", encoding="utf-8")
    (tmp_path / "koordinata-smtp-password").write_text("test-app-credential\n", encoding="utf-8")
    (tmp_path / "koordinata-mail-key").write_bytes(Fernet.generate_key() + b"\n")
    config = load_config()
    assert config.username == "portal@example.test"
    assert config.password == "test-app-credential"
    assert config.allows_recipient("pilot@example.test")
    assert not config.allows_recipient("other@example.test")
    monkeypatch.setenv("KOORDINATA_MAIL_RECIPIENT_ALLOWLIST", "")
    with pytest.raises(ValueError, match="Invalid Koordinata mail configuration"):
        load_config()


@pytest.mark.asyncio
async def test_ownership_reset_links_are_bound_and_single_use(test_engine, monkeypatch):
    from app.db.models import UiToken, UiUser
    from auth.password_service import hash_password, verify_password
    from mail_service import accounts
    from mail_service.models import MailAddress, MailDelivery, MailLink
    from sqlalchemy.ext.asyncio import async_sessionmaker

    monkeypatch.setenv("KOORDINATA_MAIL_ENABLED", "1")
    monkeypatch.setenv("KOORDINATA_MAIL_SMTP_HOST", "localhost")
    monkeypatch.setenv("KOORDINATA_MAIL_FROM", "portal@example.test")
    monkeypatch.setenv("KOORDINATA_MAIL_ORIGIN", "https://portal.example.test")
    from cryptography.fernet import Fernet
    monkeypatch.setenv("KOORDINATA_MAIL_KEY", Fernet.generate_key().decode())
    from mail_service.config import load_config
    config = load_config()

    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    async with sessions.begin() as session:
        session.add_all([
            UiUser(user_login="mail-first", password_hash=hash_password("previous-password")),
            UiUser(user_login="mail-second", password_hash=hash_password("previous-password")),
        ])
    async with sessions.begin() as session:
        session.add(UiToken(token_hash="a" * 64, token_prefix="fixture", user_login="mail-first", actor_role="user"))
        assert await accounts.set_address(session, config, "mail-first", "previous-password", "first@example.test")
        address = await session.get(MailAddress, "mail-first")
        assert address.confirmed_at is None
        await accounts.issue_recovery(session, config, "mail-first")
        assert not await session.scalar(select(MailDelivery.id).where(MailDelivery.kind == "reset"))
        proof = await session.scalar(select(MailDelivery).where(MailDelivery.kind == "confirm"))
        token = config.cipher.decrypt(proof.secret).decode()
        assert not await accounts.use_link(session, "reset", token, "replacement-password")
        assert await accounts.use_link(session, "confirm", token)
        assert not await accounts.use_link(session, "confirm", token)
        assert await accounts.set_address(session, config, "mail-second", "previous-password", "first@example.test")
        second_proof = await session.scalar(select(MailDelivery).where(
            MailDelivery.kind == "confirm", MailDelivery.login == "mail-second",
        ))
        second_token = config.cipher.decrypt(second_proof.secret).decode()
        assert not await accounts.use_link(session, "confirm", second_token)

    async with sessions.begin() as session:
        await accounts.issue_recovery(session, config, "mail-first")
        proof = await session.scalar(select(MailDelivery).where(MailDelivery.kind == "reset"))
        token = config.cipher.decrypt(proof.secret).decode()
        await session.execute(update(MailLink).where(MailLink.id == proof.link_id).values(
            expires_at=datetime.now(timezone.utc) - timedelta(seconds=1),
        ))
        assert not await accounts.use_link(session, "reset", token, "replacement-password")
        await accounts.issue_recovery(session, config, "mail-first")
        proof = await session.scalar(select(MailDelivery).where(
            MailDelivery.kind == "reset", MailDelivery.link_id != proof.link_id,
        ))
        token = config.cipher.decrypt(proof.secret).decode()
        wrong = token[:-1] + ("A" if token[-1] != "A" else "B")
        for _ in range(accounts.MAX_LINK_ATTEMPTS):
            assert not await accounts.use_link(session, "reset", wrong, "replacement-password")
        assert not await accounts.use_link(session, "reset", token, "replacement-password")
        await accounts.issue_recovery(session, config, "mail-first")
        proof = await session.scalar(select(MailDelivery).join(MailLink, MailLink.id == MailDelivery.link_id).where(
            MailDelivery.kind == "reset", MailLink.failed_attempts == 0,
            MailLink.expires_at > datetime.now(timezone.utc),
        ))
        token = config.cipher.decrypt(proof.secret).decode()

    async def reset_once():
        async with sessions.begin() as session:
            return await accounts.use_link(session, "reset", token, "replacement-password")

    assert sorted(await asyncio.gather(reset_once(), reset_once())) == [False, True]
    async with sessions.begin() as session:
        assert (await session.get(UiToken, "a" * 64)).revoked_at is not None
        assert not await accounts.use_link(session, "reset", token, "other-replacement-password")
        first = await session.get(UiUser, "mail-first")
        second = await session.get(UiUser, "mail-second")
        assert verify_password("replacement-password", first.password_hash)
        assert verify_password("previous-password", second.password_hash)


@pytest.mark.no_db
def test_mail_is_disabled_by_default(monkeypatch):
    from mail_service.config import load_config
    monkeypatch.delenv("KOORDINATA_MAIL_ENABLED", raising=False)
    assert load_config() is None


@pytest.mark.asyncio
async def test_public_recovery_responses_match_and_revoked_address_invalidates_link(
    test_engine, test_app_light,
):
    from aiohttp.test_utils import TestClient, TestServer
    from cryptography.fernet import Fernet
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.db.models import RegistryPerson, RegistryPersonIdentity, UiUser
    from auth.password_service import hash_password
    from mail_service import accounts
    from mail_service.config import MailConfig
    from mail_service.models import MailDelivery
    from mail_service.worker import MailWorker
    from tests.conftest import TEST_UI_USER_PREFIX
    from web_api.mail_handlers import CONFIG_KEY

    config = MailConfig("localhost", 465, "implicit", "portal@example.test", "https://portal.example.test",
                        Fernet(Fernet.generate_key()))
    test_app_light[CONFIG_KEY] = config
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    login, imported_login = "mail-profile", "mail-imported"
    headers = {"Authorization": f"Bearer {TEST_UI_USER_PREFIX}{login}"}
    async with sessions.begin() as session:
        person_id = str(uuid4())
        session.add_all([
            UiUser(user_login=login, password_hash=hash_password("valid-password")),
            UiUser(user_login=imported_login, password_hash=hash_password("different-password")),
            RegistryPerson(person_id=person_id, display_name="Test", full_name="Test", email="imported@example.test"),
        ])
        await session.flush()
        for provider, identifier in (("ui_login", imported_login), ("email", "imported@example.test")):
            session.add(RegistryPersonIdentity(
                person_id=person_id, provider=provider, identifier=identifier,
                normalized_identifier=identifier, verified=True, source="admin_manual",
            ))

    async with TestClient(TestServer(test_app_light)) as client:
        for identifier in (login, imported_login, "unknown-account"):
            response = await client.post("/api/web/session/mail/recovery", json={"login": identifier})
            assert response.status == 202
            assert await response.json() == {"accepted": True}
        worker = MailWorker(config, sessions)
        assert [await worker.process_one() for _ in range(3)] == [True, True, True]
        assert not await worker.process_one()
        response = await client.post("/api/web/profile/mail", headers=headers, json={
            "action": "set", "email": "valid@example.test", "password": "valid-password",
        })
        assert response.status == 200
        assert (await response.json())["confirmed"] is False
        async with sessions() as session:
            proof = await session.scalar(select(MailDelivery).where(MailDelivery.kind == "confirm"))
            confirmation = config.cipher.decrypt(proof.secret).decode()

        response = await client.get("/api/web/session/mail/confirm")
        assert response.status == 405
        response = await client.post("/api/web/session/mail/confirm", json={"token": confirmation})
        assert response.status == 200
        async with sessions.begin() as session:
            await accounts.issue_recovery(session, config, login)
            proof = await session.scalar(select(MailDelivery).where(MailDelivery.kind == "reset"))
            reset = config.cipher.decrypt(proof.secret).decode()

        response = await client.post("/api/web/profile/mail", headers=headers, json={
            "action": "revoke", "password": "valid-password",
        })
        assert response.status == 200
        assert (await response.json())["email"] is None
        response = await client.post("/api/web/session/mail/reset", json={
            "token": reset, "password": "replacement-password",
        })
        assert response.status == 400
        assert reset not in await response.text()
