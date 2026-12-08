from datetime import timedelta
import secrets
from uuid import uuid4

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert

from auth.password_service import hash_password, verify_password
from mail_service.inbound_identity import claim_verified_mailbox, lock_inbound_address
from mail_service.models import MailAddress, MailRegistrationCode
from mail_service.queue import digest, enqueue, utcnow


CODE_LIFETIME = timedelta(minutes=10)
RESEND_DELAY = timedelta(minutes=1)
MAX_ATTEMPTS = 5


class InvalidRegistrationCode(ValueError):
    pass


async def _lock(session, key: str) -> None:
    lock_id = int.from_bytes(bytes.fromhex(digest(key))[:8], "big", signed=True)
    await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock_id})


async def issue_code(session, config, request_id: str, email: str) -> None:
    await _lock(session, f"mail-registration-request:{request_id}")
    await _lock(session, f"mail-registration-email:{email}")
    now = utcnow()
    challenge = await session.get(MailRegistrationCode, request_id, with_for_update=True)
    if challenge and (challenge.consumed_at or challenge.issued_at > now - RESEND_DELAY):
        return
    last_sent = await session.scalar(select(func.max(MailRegistrationCode.issued_at)).where(
        MailRegistrationCode.email == email,
    ))
    if last_sent and last_sent > now - RESEND_DELAY:
        return
    code = f"{secrets.randbelow(100_000_000):08d}"
    if challenge is None:
        challenge = MailRegistrationCode(request_id=request_id)
        session.add(challenge)
    challenge.version = uuid4().hex
    challenge.email = email
    challenge.code_hash = hash_password(code)
    challenge.issued_at = now
    challenge.expires_at = now + CODE_LIFETIME
    challenge.failed_attempts = 0
    await enqueue(session, "registration_code", request_id, challenge.version,
                  version=challenge.version, expires_at=challenge.expires_at,
                  secret=config.cipher.encrypt(code.encode()))


async def check_code(session, request_id: str, email: str, code: str | None) -> MailRegistrationCode:
    challenge = await session.get(MailRegistrationCode, request_id, with_for_update=True)
    if (challenge is None or challenge.email != email or challenge.consumed_at is not None
            or challenge.expires_at <= utcnow() or challenge.failed_attempts >= MAX_ATTEMPTS):
        raise InvalidRegistrationCode
    if not code or len(code) != 8 or not code.isascii() or not code.isdigit():
        raise InvalidRegistrationCode
    if not verify_password(code, challenge.code_hash):
        challenge.failed_attempts += 1
        raise InvalidRegistrationCode
    return challenge


async def confirm_registration_address(session, challenge, login: str, notifications: bool) -> bool:
    await lock_inbound_address(session, challenge.email)
    now = utcnow()
    inserted = await session.scalar(insert(MailAddress).values(
        login=login, email=challenge.email, version=uuid4().hex,
        confirmed_at=now, ticket_notifications=notifications,
    ).on_conflict_do_nothing().returning(MailAddress.login))
    if inserted is None:
        return False
    challenge.consumed_at = now
    await claim_verified_mailbox(session, challenge.email)
    return True
