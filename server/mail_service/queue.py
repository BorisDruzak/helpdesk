
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import uuid4

from sqlalchemy.dialects.postgresql import insert

from mail_service.models import MailDelivery


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


async def enqueue(session, kind: str, login: str, event_key: str, *, expires_at: datetime, **fields) -> str | None:
    statement = insert(MailDelivery).values(
        id=uuid4().hex, kind=kind, login=login,
        dedupe_key=digest(f"{kind}:{login}:{event_key}"),
        expires_at=expires_at, **fields,
    ).on_conflict_do_nothing(index_elements=["dedupe_key"]).returning(MailDelivery.id)
    return await session.scalar(statement)


async def queue_public_request(session, config, login: str) -> None:
    now = utcnow()
    # Coalesce on a fixed window regardless of whether the login exists.
    await enqueue(
        session, "recovery_request", "", f"{int(now.timestamp()) // 300}:{login}",
        expires_at=now + timedelta(minutes=5), secret=config.cipher.encrypt(login.encode()),
    )
