
import asyncio
from datetime import timedelta
from urllib.parse import quote

from cryptography.fernet import InvalidToken
from loguru import logger
from sqlalchemy import delete, select, update

from mail_service.accounts import MAX_LINK_ATTEMPTS, eligible_account, issue_recovery
from app.db.models import Ticket
from mail_service.config import inbound_enabled
from mail_service.inbound_outbound import INTAKE_MAIL_KINDS, INTAKE_PENDING, outbound_files, public_reply_event
from mail_service.models import (
    MailAddress, MailDelivery, MailInboundContact, MailInboundTicket, MailLink, MailRegistrationCode,
)
from mail_service.queue import digest, utcnow
from mail_service.registration import MAX_ATTEMPTS
from mail_service.ticket_events import ticket_mail_allowed
from mail_service.transport import DeliveryResult, send_message


class MailWorker:
    def __init__(self, config, sessions):
        self.config = config
        self.sessions = sessions
        self.task: asyncio.Task | None = None

    def start(self) -> None:
        self.task = asyncio.create_task(self._run(), name="koordinata-mail-outbox")

    async def stop(self) -> None:
        if self.task is not None:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)

    async def _run(self) -> None:
        while True:
            try:
                await self.prune()
                for _ in range(10):
                    if not await self.process_one():
                        break
            except Exception:
                logger.warning("[mail] outbox iteration failed")
            await asyncio.sleep(3)

    async def prune(self) -> None:
        now = utcnow()
        async with self.sessions.begin() as session:
            await session.execute(update(MailDelivery).where(
                MailDelivery.status.in_(("pending", INTAKE_PENDING)), MailDelivery.expires_at <= now,
            ).values(status="expired", secret=None))
            await session.execute(update(MailDelivery).where(
                MailDelivery.status == "dispatching", MailDelivery.due_at <= now,
            ).values(status="uncertain", secret=None, error_code="dispatch_unconfirmed"))
            await session.execute(delete(MailLink).where(MailLink.expires_at < now - timedelta(days=1)))
            await session.execute(delete(MailRegistrationCode).where(MailRegistrationCode.expires_at < now - timedelta(days=1)))
            await session.execute(delete(MailDelivery).where(
                MailDelivery.expires_at < now - timedelta(days=30),
                MailDelivery.status.not_in(("pending", INTAKE_PENDING, "dispatching")),
                ~select(1).where(
                    MailInboundTicket.ticket_id == MailDelivery.ticket_id,
                    MailDelivery.outbound_message_id.is_not(None),
                ).correlate(MailDelivery).exists(),
            ))

    async def _claim(self) -> str | None:
        now = utcnow()
        available = ("pending", INTAKE_PENDING) if inbound_enabled() else ("pending",)
        async with self.sessions.begin() as session:
            delivery = await session.scalar(select(MailDelivery).where(
                MailDelivery.status.in_(available), MailDelivery.due_at <= now, MailDelivery.expires_at > now,
            ).order_by(MailDelivery.due_at, MailDelivery.id).limit(1).with_for_update(skip_locked=True))
            if delivery is None:
                return None
            if delivery.kind == "recovery_request":
                try:
                    login = self.config.cipher.decrypt(delivery.secret).decode()
                except (InvalidToken, TypeError, UnicodeError):
                    delivery.status, delivery.error_code = "failed", "invalid_payload"
                else:
                    await issue_recovery(session, self.config, login)
                    delivery.status = "processed"
                delivery.secret = None
                return ""
            delivery.status = "dispatching"
            delivery.attempts += 1
            delivery.due_at = now + timedelta(minutes=5)
            return delivery.id

    async def process_one(self) -> bool:
        delivery_id = await self._claim()
        if delivery_id is None:
            return False
        if not delivery_id:
            return True
        async with self.sessions.begin() as session:
            delivery = await session.get(MailDelivery, delivery_id)
            formatted = await self._message(session, delivery)
            headers = {}
            if formatted is not None and delivery.kind in INTAKE_MAIL_KINDS:
                link = await session.get(MailInboundTicket, delivery.ticket_id)
                headers = {
                    "outbound_message_id": delivery.outbound_message_id,
                    "reply_to": link.mailbox,
                    "thread_parent": delivery.thread_parent,
                    "automatic": delivery.kind == "intake_ack",
                }
                if delivery.kind == "intake_reply":
                    event = await public_reply_event(session, delivery)
                    files, omitted = await outbound_files(session, event) if event else ((), False)
                    headers["attachments"] = files
                    if omitted:
                        recipient, subject, body = formatted
                        formatted = recipient, subject, body + "\n\nЧасть вложений недоступна для почтовой доставки."
        result = DeliveryResult("skipped", "recipient_or_link_unavailable")
        if formatted is not None and self.config.allows_recipient(formatted[0]):
            recipient, subject, body = formatted
            result = await asyncio.to_thread(send_message, self.config, recipient, delivery_id, subject, body, **headers)
        await self._finish(delivery_id, result)
        return True

    async def _message(self, session, delivery: MailDelivery) -> tuple[str, str, str] | None:
        if delivery.expires_at <= utcnow():
            return None
        if delivery.kind == "registration_code":
            challenge = await session.get(MailRegistrationCode, delivery.login)
            if (challenge is None or challenge.version != delivery.version or challenge.consumed_at
                    or challenge.expires_at <= utcnow() or challenge.failed_attempts >= MAX_ATTEMPTS):
                return None
            try:
                code = self.config.cipher.decrypt(delivery.secret).decode()
            except (InvalidToken, TypeError, UnicodeError):
                return None
            return challenge.email, "Код подтверждения почты в ИС «Координата»", (
                f"Код подтверждения: {code}\n\nКод действует 10 минут. Если вы не регистрируетесь, проигнорируйте письмо."
            )
        if delivery.kind in INTAKE_MAIL_KINDS:
            return await self._inbound_message(session, delivery)
        address = await session.get(MailAddress, delivery.login)
        user = await eligible_account(session, delivery.login)
        if user is None or address is None or address.version != delivery.version or address.blocked:
            return None
        if delivery.kind in {"confirm", "reset"}:
            link = await session.get(MailLink, delivery.link_id)
            if (
                link is None or link.consumed_at or link.expires_at <= utcnow()
                or link.failed_attempts >= MAX_LINK_ATTEMPTS or link.password_version != digest(user.password_hash)
                or (delivery.kind == "reset" and not address.confirmed_at)
            ):
                return None
            try:
                token = self.config.cipher.decrypt(delivery.secret).decode()
            except (InvalidToken, TypeError, UnicodeError):
                return None
            action = "Подтвердите адрес почты" if delivery.kind == "confirm" else "Восстановление пароля"
            url = f"{self.config.origin}/app/login#mail-{delivery.kind}={token}"
            return address.email, action, f"{action} в ИС «Координата».\n\n{url}\n\nЕсли вы не запрашивали это действие, проигнорируйте письмо."
        if not self.config.ticket_mail or not address.confirmed_at or not address.ticket_notifications:
            return None
        from app.repos.ui_actor_memberships import ui_actor_membership_ids
        from requester.identity_service import RequesterIdentityResolver

        ticket = await RequesterIdentityResolver(session).get_ticket(actor_id=delivery.login, ticket_id=delivery.ticket_id)
        if ticket is None or not ticket.ticket_code or not await ticket_mail_allowed(session, ticket, delivery.kind):
            return None
        if delivery.login not in await ui_actor_membership_ids(session, ticket.requester_id):
            return None
        code = str(ticket.ticket_code)
        url = f"{self.config.origin}/app/requester/tickets/{quote(ticket.ticket_id, safe='')}"
        if delivery.kind == "ticket_created":
            return address.email, f"Обращение {code} принято", f"Обращение {code} принято.\n\n{url}"
        if delivery.kind == "ticket_reply":
            return address.email, f"Ответ на обращение {code}", f"В обращении {code} появился ответ поддержки.\n\n{url}"
        return (
            address.email, f"Изменён статус обращения {code}",
            f"Статус обращения {code}: {delivery.public_status}.\n\n{url}",
        )

    async def _inbound_message(self, session, delivery):
        if not inbound_enabled():
            return None
        link = await session.get(MailInboundTicket, delivery.ticket_id)
        if link is None or link.contact_id != delivery.inbound_contact_id:
            return None
        contact = await session.get(MailInboundContact, link.contact_id)
        ticket = await session.get(Ticket, link.ticket_id)
        if not ticket or not contact or contact.state == "blocked" or not ticket.ticket_code:
            return None
        code = str(ticket.ticket_code)
        if delivery.kind == "intake_ack":
            if not link.authenticated and contact.state != "mapped":
                return None
            return contact.email, f"Обращение {code} принято", f"Обращение {code} принято."
        if contact.state != "mapped" or delivery.inbound_event_id is None:
            return None
        event = await public_reply_event(session, delivery)
        if event is None:
            return None
        body = event.payload.get("text")
        content = body.strip()[:12000] if isinstance(body, str) and body.strip() else "К ответу приложены файлы."
        return contact.email, f"Ответ по обращению {code}", content

    async def _finish(self, delivery_id: str, result: DeliveryResult) -> None:
        async with self.sessions.begin() as session:
            row = await session.get(MailDelivery, delivery_id, with_for_update=True)
            if row is None or row.status != "dispatching":
                return
            row.error_code = result.code
            if result.status == "retry":
                due_at = utcnow() + timedelta(seconds=15 * 2 ** (row.attempts - 1))
                if row.attempts < 5 and due_at < row.expires_at:
                    row.status = INTAKE_PENDING if row.kind in INTAKE_MAIL_KINDS else "pending"
                    row.due_at = due_at
                else:
                    row.status = "failed"
            else:
                row.status = result.status
            if row.status not in {"pending", INTAKE_PENDING}:
                row.secret = None
            if result.invalid_recipient and row.kind not in INTAKE_MAIL_KINDS:
                await session.execute(update(MailAddress).where(
                    MailAddress.login == row.login, MailAddress.version == row.version,
                ).values(blocked=True))
            if row.status in {"failed", "uncertain"}:
                logger.warning("[mail] delivery id={} state={} code={}", row.id, row.status, row.error_code)
