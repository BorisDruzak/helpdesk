import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import RegistryPerson, RegistryPersonIdentity, UiPasswordResetRequest, UiToken, UiUser
from auth.password_service import verify_password
from registry.password_reset_service import PasswordResetRequestService


pytestmark = [pytest.mark.asyncio, pytest.mark.db_cleanup("full")]


async def test_existing_email_request_resets_the_linked_local_login(test_engine):
    session_maker = async_sessionmaker(test_engine, expire_on_commit=False)
    password = "Fresh!Pass4860"
    async with session_maker() as session:
        session.add(RegistryPerson(person_id="reset-person", display_name="Test requester", email="staff@example.test"))
        await session.flush()
        session.add_all([
            RegistryPersonIdentity(person_id="reset-person", provider="ui_login", identifier="stafflogin",
                                   normalized_identifier="stafflogin", verified=True),
            UiUser(user_login="stafflogin", password_hash="old-hash", actor_role="user"),
            UiUser(user_login="anotherlogin", password_hash="other-hash", actor_role="user"),
            UiPasswordResetRequest(request_id="old-reset", login="STAFF@example.test", status="pending"),
            UiPasswordResetRequest(request_id="other-reset", login="anotherlogin", status="pending"),
            UiToken(token_hash="a" * 64, token_prefix="aaa", user_login="stafflogin", actor_role="user"),
        ])
        await session.commit()

        service = PasswordResetRequestService(session)
        scoped = await service.list_requests(status="pending", person_id="reset-person")
        assert [(item["request_id"], item["target_login"]) for item in scoped] == [("old-reset", "stafflogin")]
        with pytest.raises(ValueError, match="Учётная запись заявки изменилась"):
            await service.complete_request(
                request_id="old-reset", password=password, actor_id="admin", reason="Подтверждено",
                target_login="anotherlogin", person_id="reset-person",
            )
        completed = await service.complete_request(
            request_id="old-reset", password=password, actor_id="admin", reason="Подтверждено",
            target_login="stafflogin", person_id="reset-person",
        )
        await session.commit()
        assert completed["status"] == "completed"
        assert verify_password(password, (await session.get(UiUser, "stafflogin")).password_hash)
        assert (await session.get(UiUser, "anotherlogin")).password_hash == "other-hash"
        assert (await session.get(UiToken, "a" * 64)).revoked_at is not None
        assert await service.list_requests(status="pending", person_id="reset-person") == []


async def test_shared_contact_email_cannot_reset_either_account(test_engine):
    session_maker = async_sessionmaker(test_engine, expire_on_commit=False)
    async with session_maker() as session:
        for login in ("firstlogin", "secondlogin"):
            session.add(RegistryPerson(person_id=login, display_name=login, email="shared@example.test"))
        await session.flush()
        for login in ("firstlogin", "secondlogin"):
            session.add_all([
                RegistryPersonIdentity(person_id=login, provider="ui_login", identifier=login,
                                       normalized_identifier=login, verified=True),
                UiUser(user_login=login, password_hash="old-hash", actor_role="user"),
            ])
        session.add(UiPasswordResetRequest(request_id="shared-reset", login="shared@example.test", status="pending"))
        await session.commit()

        service = PasswordResetRequestService(session)
        requests = await service.list_requests(status="pending")
        assert [(item["request_id"], item["target_login"]) for item in requests] == [("shared-reset", None)]
        assert requests[0]["manual_match_allowed"] is False
        with pytest.raises(ValueError, match="Заявка больше недоступна для ручного сопоставления"):
            await service.complete_request(
                request_id="shared-reset", password="Fresh!Pass4860", actor_id="admin", reason="Проверено",
                target_login="firstlogin", person_id="firstlogin", manual_match=True,
            )
        with pytest.raises(ValueError, match="Не удалось однозначно определить"):
            await service.complete_request(
                request_id="shared-reset", password="Fresh!Pass4860", actor_id="admin", reason="Проверено",
                target_login="firstlogin", person_id="firstlogin",
            )
        assert (await session.get(UiPasswordResetRequest, "shared-reset")).status == "pending"
        for login in ("firstlogin", "secondlogin"):
            assert (await session.get(UiUser, login)).password_hash == "old-hash"

async def test_admin_can_complete_unmatched_email_for_verified_self_reported_profile(test_engine):
    session_maker = async_sessionmaker(test_engine, expire_on_commit=False)
    async with session_maker() as session:
        session.add(RegistryPerson(person_id="self-reported", display_name="Test requester", status="self_reported"))
        await session.flush()
        session.add_all([
            RegistryPersonIdentity(person_id="self-reported", provider="ui_login", identifier="confirmedlogin",
                                   normalized_identifier="confirmedlogin", verified=True),
            UiUser(user_login="confirmedlogin", password_hash="old-hash", actor_role="user"),
            UiPasswordResetRequest(request_id="manual-reset", login="unregistered@example.test", status="pending"),
        ])
        await session.commit()

        service = PasswordResetRequestService(session)
        requests = await service.list_requests(status="pending", request_id="manual-reset")
        assert requests[0]["manual_match_allowed"] is True
        assert requests[0]["target_login"] is None
        password = "Fresh!Pass4860"
        with pytest.raises(ValueError, match="Не удалось однозначно определить"):
            await service.complete_request(
                request_id="manual-reset", password=password, actor_id="admin",
                target_login="confirmedlogin", person_id="self-reported",
                reason="Личность подтверждена.",
            )
        completed = await service.complete_request(
            request_id="manual-reset", password=password, actor_id="admin",
            target_login="confirmedlogin", person_id="self-reported", manual_match=True,
            reason="Личность подтверждена.",
        )
        await session.commit()
        assert completed["status"] == "completed"
        assert verify_password(password, (await session.get(UiUser, "confirmedlogin")).password_hash)
        assert (await session.get(UiPasswordResetRequest, "manual-reset")).metadata_json["manual_match"] is True
