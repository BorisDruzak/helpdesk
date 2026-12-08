"""Poll the configured mailbox and checkpoint messages after their DB commit."""
import asyncio

from loguru import logger
from sqlalchemy.dialects.postgresql import insert

from app.db.models import Artifact
from mail_service.inbound_transport import InboxUnavailable, InboundRejected, parse_inbound, read_inbox
from mail_service.intake import ingest_message, reject_delivery
from mail_service.models import MailInboundMailbox
from mail_service.queue import digest, utcnow


class InboundMailWorker:
    def __init__(self, config, sessions, *, state=None):
        self.config = config
        self.sessions = sessions
        self.state = state
        self.source_key = digest(repr((config.host.lower(), config.port, config.username, config.folder)))
        self.task: asyncio.Task | None = None

    def start(self) -> None:
        self.task = asyncio.create_task(self._run(), name="koordinata-mail-inbox")

    async def stop(self) -> None:
        if self.task is not None:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)

    async def _run(self) -> None:
        while True:
            try:
                await self.poll_once()
            except Exception:
                logger.warning("[mail] inbound poll could not record its state")
            await asyncio.sleep(15)

    async def _checkpoint(self):
        async with self.sessions.begin() as session:
            await session.execute(insert(MailInboundMailbox)
                                  .values(address=self.config.address).on_conflict_do_nothing())
            row = await session.get(MailInboundMailbox, self.config.address, with_for_update=True)
            row.last_poll_at = utcnow()
            return row.source_key, row.uidvalidity, row.last_uid

    async def _report_error(self, reason):
        async with self.sessions.begin() as session:
            row = await session.get(MailInboundMailbox, self.config.address, with_for_update=True)
            row.last_error = reason
        logger.warning("[mail] inbox state={}", reason)

    async def poll_once(self) -> None:
        key, validity, last_uid = await self._checkpoint()
        same_source = key == self.source_key
        try:
            batch = await asyncio.to_thread(
                read_inbox, self.config, uidvalidity=validity if same_source else None,
                last_uid=last_uid if same_source else 0,
            )
        except InboxUnavailable:
            await self._report_error("inbound_poll_failed")
            return

        if batch.initial_checkpoint is not None:
            async with self.sessions.begin() as session:
                row = await session.get(MailInboundMailbox, self.config.address, with_for_update=True)
                if (row.source_key, row.uidvalidity, row.last_uid) != (key, validity, last_uid):
                    return
                if row.uidvalidity is not None:
                    logger.warning("[mail] inbox checkpoint reset after mailbox identity changed")
                row.source_key, row.uidvalidity, row.last_uid = self.source_key, batch.uidvalidity, batch.initial_checkpoint
                row.last_success_at, row.last_error = utcnow(), None
            return

        if not batch.deliveries:
            async with self.sessions.begin() as session:
                row = await session.get(MailInboundMailbox, self.config.address, with_for_update=True)
                if (row.source_key, row.uidvalidity, row.last_uid) == (key, validity, last_uid):
                    row.last_success_at, row.last_error = utcnow(), None
            return

        for delivery in batch.deliveries:
            try:
                await self._deliver(batch.uidvalidity, delivery)
            except Exception:
                await self._report_error("inbox_message_failed")
                return

    async def _deliver(self, uidvalidity, delivery):
        message, rejection = None, delivery.rejected_reason
        if rejection is None:
            try:
                message = await asyncio.to_thread(
                    parse_inbound, delivery.raw, trusted_authserv_id=self.config.trusted_authserv_id,
                )
            except InboundRejected as error:
                rejection = error.reason
        paths = []
        completed = None
        try:
            async with self.sessions.begin() as session:
                row = await session.get(MailInboundMailbox, self.config.address, with_for_update=True)
                if row.source_key != self.source_key or row.uidvalidity != uidvalidity or row.last_uid >= delivery.uid:
                    return
                if rejection is not None:
                    await reject_delivery(session, self.config.address, uidvalidity, delivery.uid, rejection,
                                          source_key=self.source_key)
                else:
                    completed = await ingest_message(
                        session, self.config.address, uidvalidity, delivery.uid, message,
                        source_key=self.source_key, saved_paths=paths, state=self.state,
                    )
                row.last_uid = delivery.uid
                row.last_success_at, row.last_error = utcnow(), None
        except BaseException:
            if paths:
                await self._remove_rolled_back_attachments(paths)
            raise
        if completed and completed.events and self.state is not None:
            from websocket.ui_handler import push_ticket_event_committed

            for event_type, result, payload in completed.events:
                try:
                    await push_ticket_event_committed(
                        self.state, ticket_id=completed.ticket_id, event_id=result[0], created_at=result[1],
                        event_type=event_type, payload=payload, operation_id=None, agent_seq=None,
                    )
                except Exception:
                    logger.warning("[mail] committed email event broadcast failed")

    async def _remove_rolled_back_attachments(self, paths):
        # A disconnected COMMIT can already have succeeded. Confirm that no
        # durable artifact row exists before removing the file.
        try:
            async with self.sessions() as session:
                for path in paths:
                    identifier = path.stem.removeprefix("mail_")
                    if await session.get(Artifact, identifier) is None:
                        path.unlink(missing_ok=True)
        except Exception:
            logger.warning("[mail] unconfirmed attachments retained for reconciliation")
