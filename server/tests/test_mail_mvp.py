
import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select, update


pytestmark = pytest.mark.db_cleanup("full")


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
