"""Read-only, checkpointed IMAP transport for the Koordinata inbox."""

from dataclasses import dataclass, field
import imaplib
import os
import re
import ssl

from .config import _credential, normalize_address
from .inbound_parser import (
    AUTH_SERVICE_ID,
    MAX_MESSAGE_BYTES,
    InboundAttachment as InboundAttachment,
    InboundMessage as InboundMessage,
    InboundRejected as InboundRejected,
    parse_inbound as parse_inbound,
)


_MAX_BATCH_BYTES = 32 * 1024 * 1024
_MAX_UID = 2**32 - 1
_MAX_DELIVERIES = 20
_TIMEOUT_SECONDS = 8
_SIZE_RESPONSE = re.compile(rb"\d+ \((UID \d{1,10}) (RFC822\.SIZE \d{1,10})\)", re.IGNORECASE)
_SIZE_RESPONSE_REVERSED = re.compile(rb"\d+ \((RFC822\.SIZE \d{1,10}) (UID \d{1,10})\)", re.IGNORECASE)
_BODY_LITERAL = re.compile(rb"\d+ \((?:UID (\d{1,10}) )?BODY\[\] \{(\d{1,10})\}", re.IGNORECASE)
_BODY_TRAILER = re.compile(rb"(?: UID (\d{1,10}))?\)", re.IGNORECASE)


@dataclass(frozen=True)
class InboundConfig:
    host: str
    port: int
    address: str
    username: str = field(repr=False)
    password: str = field(repr=False)
    folder: str = "INBOX"
    ca_file: str | None = None
    trusted_authserv_id: str | None = None


@dataclass(frozen=True)
class InboxDelivery:
    uid: int
    raw: bytes | None = field(default=None, repr=False)
    rejected_reason: str | None = None


@dataclass(frozen=True)
class InboxBatch:
    uidvalidity: int
    initial_checkpoint: int | None = None
    deliveries: tuple[InboxDelivery, ...] = ()


class InboxUnavailable(RuntimeError):
    """Transient or unconfirmed IMAP state. The caller must retry the poll."""


class _BoundedIMAP(imaplib.IMAP4_SSL):
    _remaining_literal_bytes = _MAX_BATCH_BYTES

    def read(self, size):
        if size > MAX_MESSAGE_BYTES or size > self._remaining_literal_bytes:
            raise InboxUnavailable("literal_limit")
        self._remaining_literal_bytes -= size
        return super().read(size)


def load_inbound_config() -> InboundConfig | None:
    if os.getenv("KOORDINATA_MAIL_INBOUND_ENABLED") != "1":
        return None
    try:
        host = os.environ["KOORDINATA_MAIL_IMAP_HOST"].strip()
        port = int(os.getenv("KOORDINATA_MAIL_IMAP_PORT", "993"))
        address = normalize_address(os.environ["KOORDINATA_MAIL_INBOUND_ADDRESS"])
        folder = os.getenv("KOORDINATA_MAIL_IMAP_FOLDER", "INBOX").strip()
        username = _credential("koordinata-imap-user", "KOORDINATA_MAIL_IMAP_USER")
        password = _credential("koordinata-imap-password", "KOORDINATA_MAIL_IMAP_PASSWORD")
        if (
            address is not None and not username and not password
            and os.getenv("KOORDINATA_MAIL_IMAP_REUSE_SMTP_CREDENTIALS") == "1"
            and normalize_address(os.getenv("KOORDINATA_MAIL_FROM")) == address
        ):
            smtp_username = _credential("koordinata-smtp-user", "KOORDINATA_MAIL_SMTP_USER")
            if normalize_address(smtp_username) == address:
                username = smtp_username
                password = _credential("koordinata-smtp-password", "KOORDINATA_MAIL_SMTP_PASSWORD")
        authserv_id = os.getenv("KOORDINATA_MAIL_INBOUND_TRUSTED_AUTHSERV_ID", "").strip()
        if (
            not host or any(character.isspace() for character in host)
            or not 1 <= port <= 65535 or address is None
            or any(not item or not item.isascii() or any(ord(char) < 32 for char in item)
                   for item in (folder, username, password))
            or (authserv_id and not AUTH_SERVICE_ID.fullmatch(authserv_id))
        ):
            raise ValueError
    except (KeyError, OSError, UnicodeError, ValueError):
        raise ValueError("Invalid Koordinata inbound mail configuration") from None
    return InboundConfig(
        host, port, address, username, password, folder,
        os.getenv("KOORDINATA_MAIL_IMAP_CA_FILE") or None,
        authserv_id or None,
    )


def _quoted(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _metadata(mailbox, name: str) -> int:
    _, data = mailbox.response(name)
    if len(data) != 1 or not isinstance(data[0], bytes) or not re.fullmatch(rb"[0-9]{1,10}", data[0]):
        raise InboxUnavailable("mailbox_metadata_unconfirmed")
    number = int(data[0])
    if not 1 <= number <= _MAX_UID:
        raise InboxUnavailable("mailbox_metadata_unconfirmed")
    return number


def _search(mailbox, start: int, end: int) -> list[int]:
    status, data = mailbox.uid("SEARCH", None, "UID", f"{start}:{end}")
    if status != "OK" or len(data) != 1 or not isinstance(data[0], bytes):
        raise InboxUnavailable("search_unconfirmed")
    values = data[0].split()
    if any(not re.fullmatch(rb"[0-9]{1,10}", token) for token in values):
        raise InboxUnavailable("search_unconfirmed")
    return sorted({uid for uid in map(int, values) if start <= uid <= end})


def _fetch_size(mailbox, uid: int) -> int:
    status, data = mailbox.uid("FETCH", str(uid), "(UID RFC822.SIZE)")
    if status == "OK":
        sizes = []
        for entry in data:
            if not isinstance(entry, bytes):
                continue
            match = _SIZE_RESPONSE.fullmatch(entry)
            fields = match.groups() if match else None
            if fields is None and (match := _SIZE_RESPONSE_REVERSED.fullmatch(entry)):
                fields = tuple(reversed(match.groups()))
            if fields and int(fields[0].split()[-1]) == uid:
                sizes.append(int(fields[1].split()[-1]))
        if len(sizes) == 1:
            return sizes[0]
    raise InboxUnavailable("size_unconfirmed")


def _fetch_body(mailbox, uid: int) -> bytes:
    status, data = mailbox.uid("FETCH", str(uid), "(UID BODY.PEEK[])")
    if status == "OK":
        literals = [(index, item) for index, item in enumerate(data) if isinstance(item, tuple)]
        if len(literals) == 1:
            index, (metadata, raw) = literals[0]
            trailer = data[index + 1] if index + 1 < len(data) else None
            prefix_match = _BODY_LITERAL.fullmatch(metadata)
            suffix_match = _BODY_TRAILER.fullmatch(trailer) if isinstance(trailer, bytes) else None
            if prefix_match and suffix_match:
                expected_uid = str(uid).encode("ascii")
                positions = (prefix_match[1], suffix_match[1])
                if positions in {(expected_uid, None), (None, expected_uid)} and int(prefix_match[2]) == len(raw) <= MAX_MESSAGE_BYTES:
                    return raw
    raise InboxUnavailable("body_unconfirmed")


def read_inbox(config: InboundConfig, *, uidvalidity: int | None, last_uid: int, limit: int = 20) -> InboxBatch:
    """Read one ordered batch. The caller persists the checkpoint after durable handling."""
    if not 1 <= limit <= _MAX_DELIVERIES or not 0 <= last_uid <= _MAX_UID:
        raise ValueError("Invalid inbox checkpoint or batch limit")
    stage = "connect"
    try:
        context = ssl.create_default_context(cafile=config.ca_file)
        with _BoundedIMAP(config.host, config.port, ssl_context=context, timeout=_TIMEOUT_SECONDS) as mailbox:
            stage = "auth"
            status, _ = mailbox.login(_quoted(config.username), config.password)
            if status != "OK":
                raise InboxUnavailable("auth_unavailable")
            stage = "select"
            status, _ = mailbox.select(_quoted(config.folder), readonly=True)
            if status != "OK":
                raise InboxUnavailable("select_unavailable")
            current_validity = _metadata(mailbox, "UIDVALIDITY")
            last_available = _metadata(mailbox, "UIDNEXT") - 1
            if uidvalidity != current_validity:
                return InboxBatch(current_validity, initial_checkpoint=last_available)
            if last_uid == last_available:
                return InboxBatch(current_validity)
            if last_uid > last_available:
                raise InboxUnavailable("mailbox_checkpoint_unconfirmed")

            stage = "search"
            uids = _search(mailbox, last_uid + 1, last_available)
            stage = "fetch"
            deliveries = []
            remaining = _MAX_BATCH_BYTES
            for uid in uids[:limit]:
                size = _fetch_size(mailbox, uid)
                if size == 0:
                    deliveries.append(InboxDelivery(uid, rejected_reason="invalid_message"))
                    continue
                if size > MAX_MESSAGE_BYTES:
                    deliveries.append(InboxDelivery(uid, rejected_reason="message_too_large"))
                    continue
                # RFC822.SIZE is advisory. Reserve capacity for a full literal.
                if remaining < MAX_MESSAGE_BYTES:
                    break
                raw = _fetch_body(mailbox, uid)
                deliveries.append(InboxDelivery(uid, raw=raw))
                remaining -= len(raw)
            return InboxBatch(current_validity, deliveries=tuple(deliveries))
    except (OSError, imaplib.IMAP4.error, UnicodeError, ValueError):
        raise InboxUnavailable(f"{stage}_unavailable") from None
