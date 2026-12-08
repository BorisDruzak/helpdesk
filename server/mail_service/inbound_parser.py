"""Bounded conversion of untrusted RFC mail to ticket text and attachments."""

from dataclasses import dataclass, field
from email import policy
from email.errors import MessageError
from email.message import EmailMessage
from email.parser import BytesParser
from html.parser import HTMLParser
import re
import unicodedata

from .config import normalize_address


MAX_MESSAGE_BYTES = 16 * 1024 * 1024
_MAX_HEADER_BYTES = 64 * 1024
_MAX_PARTS = 64
_MAX_DEPTH = 12
_MAX_ATTACHMENTS = 20
_MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
_MAX_ATTACHMENTS_BYTES = 12 * 1024 * 1024
_MAX_BODY_CHARS = 50_000
_MAX_HTML_CHARS = 2 * 1024 * 1024
_MAX_SUBJECT_CHARS = 250
_MAX_REFERENCES = 20
_MAX_ID_CHARS = 512

_HEADER_SPLIT = re.compile(rb"\r\n\r\n|\n\n|\r\r")
_ATOM = r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+"
_DOT_ATOM = rf"{_ATOM}(?:\.{_ATOM})*"
_MESSAGE_ID = re.compile(rf"<{_DOT_ATOM}@(?:{_DOT_ATOM}|\[[\x21-\x5a\x5e-\x7e]*\])>")
_ID_LIST = re.compile(rf"(?:\s*{_MESSAGE_ID.pattern})+\s*")
AUTH_SERVICE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,253}")
_AUTH_HEADER_START = re.compile(rf'({AUTH_SERVICE_ID.pattern}|"{AUTH_SERVICE_ID.pattern}")(?:[ \t]+1)?')
_DMARC = re.compile(r"dmarc(?:/[0-9]+)?\s*=\s*([a-z]+)(?:\s+|$)", re.IGNORECASE)
_DMARC_PROPERTY = re.compile(r'([a-z]+(?:[.-][a-z]+)*)\s*=\s*("(?:[^"\\]|\\.)*"|[a-z0-9._@+/~-]+)(?:\s+|$)', re.IGNORECASE)
_BULK_HEADERS = ("List-Id", "List-Unsubscribe", "List-Post", "List-Help", "List-Archive", "Mailing-List")
_REPORT_TYPES = {"multipart/report", "message/delivery-status", "message/disposition-notification", "message/feedback-report"}
_TRANSFER_ENCODINGS = {"7bit", "8bit", "binary", "quoted-printable", "base64"}
_IMAGE_EXTENSIONS = {"image/gif": ".gif", "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


@dataclass(frozen=True)
class InboundAttachment:
    filename: str
    content_type: str
    content: bytes = field(repr=False)


@dataclass(frozen=True)
class InboundMessage:
    sender: str = field(repr=False)
    subject: str = field(repr=False)
    body: str = field(repr=False)
    message_id: str | None = field(repr=False)
    references: tuple[str, ...] = field(repr=False)
    attachments: tuple[InboundAttachment, ...]
    authentication: str


class InboundRejected(ValueError):
    """Permanent rejection. The reason is safe to persist and log."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class _HTMLTextParser(HTMLParser):
    _HIDDEN = {"head", "script", "style", "template", "noscript"}
    _BREAKS = {"address", "article", "blockquote", "br", "div", "footer", "h1", "h2", "h3", "h4", "h5", "h6",
               "header", "hr", "li", "main", "ol", "p", "pre", "section", "table", "tr", "ul"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text = []
        self.hidden = []

    def handle_starttag(self, tag, attrs):
        if tag in self._HIDDEN:
            self.hidden.append(tag)
        elif tag in self._BREAKS and not self.hidden:
            self.text.append("\n")

    def handle_endtag(self, tag):
        if self.hidden:
            if self.hidden[-1] == tag:
                self.hidden.pop()
        elif tag in self._BREAKS:
            self.text.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)


def _clean_text(value: str) -> str:
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    return "".join(char for char in value if char in "\n\t" or unicodedata.category(char) not in {"Cc", "Cs"})


def _parse_mime(raw: bytes) -> EmailMessage:
    if not raw or len(raw) > MAX_MESSAGE_BYTES:
        raise InboundRejected("message_too_large" if raw else "invalid_message")
    if not _HEADER_SPLIT.search(raw, 0, _MAX_HEADER_BYTES + 4):
        raise InboundRejected("invalid_headers")
    part_count = 0

    def create_part(*, policy):
        nonlocal part_count
        part_count += 1
        if part_count > _MAX_PARTS:
            raise InboundRejected("mime_too_complex")
        return EmailMessage(policy=policy)

    return BytesParser(_class=create_part, policy=policy.default).parsebytes(raw)


def _checked_parts(message: EmailMessage, depth: int = 0):
    if depth > _MAX_DEPTH:
        raise InboundRejected("mime_too_complex")
    if message.defects or sum(len(key) + len(value) for key, value in message.raw_items()) > _MAX_HEADER_BYTES:
        raise InboundRejected("invalid_mime")
    for key in ("Content-Type", "Content-Transfer-Encoding", "Content-Disposition", "Content-ID"):
        headers = message.get_all(key, ())
        if len(headers) > 1 or any(getattr(header, "defects", ()) for header in headers):
            raise InboundRejected("invalid_mime")
    yield message
    if message.is_multipart():
        for part in message.iter_parts():
            yield from _checked_parts(part, depth + 1)


def _sender(message: EmailMessage) -> str:
    from_headers = message.get_all("From", ())
    if len(from_headers) != 1 or from_headers[0].defects:
        raise InboundRejected("invalid_sender")
    header = from_headers[0]
    if len(header.addresses) != 1 or any(group.display_name is not None for group in header.groups):
        raise InboundRejected("invalid_sender")
    sender = normalize_address(header.addresses[0].addr_spec)
    if sender is None:
        raise InboundRejected("invalid_sender")
    return sender


def _reject_non_requests(message: EmailMessage) -> None:
    if (
        any(str(value).partition(";")[0].strip().lower() != "no" for value in message.get_all("Auto-Submitted", ()))
        or any(str(value).strip() == "<>" for value in message.get_all("Return-Path", ()))
        or any(name in message for name in ("X-Autoreply", "X-Autorespond", "X-Failed-Recipients"))
        or message.get_content_type() in _REPORT_TYPES
    ):
        raise InboundRejected("automatic_message")
    if any(name in message for name in _BULK_HEADERS) or any(
        str(value).strip().lower() in {"bulk", "junk", "list"} for value in message.get_all("Precedence", ())
    ):
        raise InboundRejected("bulk_message")


def _identifier_list(message: EmailMessage, header: str) -> tuple[str, ...]:
    values = [value for name, value in message.raw_items() if name.lower() == header]
    # Ignore malformed/ambiguous identifiers and preserve exact case when valid.
    if len(values) != 1 or not _ID_LIST.fullmatch(values[0]):
        return ()
    return tuple(value for value in _MESSAGE_ID.findall(values[0]) if len(value) <= _MAX_ID_CHARS)


def _auth_sections(value: str) -> list[str] | None:
    # Split results outside quoted strings and RFC comments. A property value
    # such as reason="text; dmarc=pass..." cannot start a method result.
    sections, fragment = [], []
    comment_depth = 0
    quoted = escaped = False
    for char in value:
        if escaped:
            if quoted:
                fragment.append(char)
            escaped = False
        elif char == "\\" and (quoted or comment_depth):
            if quoted:
                fragment.append(char)
            escaped = True
        elif char == '"' and not comment_depth:
            quoted = not quoted
            fragment.append(char)
        elif char == "(" and not quoted:
            if not comment_depth:
                fragment.append(" ")
            comment_depth += 1
        elif char == ")" and not quoted:
            if not comment_depth:
                return None
            comment_depth -= 1
        elif not comment_depth:
            if char == ";" and not quoted:
                sections.append(" ".join("".join(fragment).split()))
                fragment.clear()
            else:
                fragment.append(char)
    if escaped or quoted or comment_depth:
        return None
    sections.append(" ".join("".join(fragment).split()))
    return sections


def _authentication(message: EmailMessage, sender: str, trusted_authserv_id: str | None) -> str:
    if trusted_authserv_id is None:
        return "unverified"
    # Enable this only when the inbound gateway strips externally supplied
    # results for its identifier and inserts its own result on every route.
    trusted_results = []
    for name, value in message.raw_items():
        if name.lower() != "authentication-results":
            continue
        sections = _auth_sections(value)
        service = _AUTH_HEADER_START.fullmatch(sections[0]) if sections else None
        if not service or len(sections) < 2:
            return "unverified"
        if service[1].strip('"').lower() == trusted_authserv_id.lower():
            trusted_results.append(sections[1:])
    if len(trusted_results) != 1:
        return "unverified"

    # Count malformed DMARC declarations as possible duplicates, too.
    declarations = [item for item in trusted_results[0] if re.match(r"dmarc\b", item, re.IGNORECASE)]
    if len(declarations) != 1:
        return "unverified"
    declaration = declarations[0]
    method = _DMARC.match(declaration)
    if not method:
        return "unverified"
    position = method.end()
    domains = []
    while position < len(declaration):
        property_match = _DMARC_PROPERTY.match(declaration, position)
        if not property_match:
            return "unverified"
        if property_match[1].lower() == "header.from":
            domains.append(property_match[2].strip('"').lower())
        position = property_match.end()
    if domains != [sender.rsplit("@", 1)[1]]:
        return "unverified"
    return {"pass": "trusted", "fail": "failed"}.get(method[1].lower(), "unverified")


def _decode_payload(part: EmailMessage) -> bytes:
    if str(part.get("Content-Transfer-Encoding", "7bit")).strip().lower() not in _TRANSFER_ENCODINGS:
        raise InboundRejected("invalid_mime")
    content = part.get_payload(decode=True)
    if part.defects or content is None:
        raise InboundRejected("invalid_mime")
    return content


def _body_text(content: bytes, part: EmailMessage) -> str:
    try:
        text = content.decode(part.get_content_charset() or "utf-8", errors="replace")
    except (LookupError, UnicodeError):
        text = content.decode("utf-8", errors="replace")
    if part.get_content_type() == "text/html":
        if len(text) > _MAX_HTML_CHARS:
            raise InboundRejected("body_too_large")
        parser = _HTMLTextParser()
        parser.feed(text)
        parser.close()
        text = "".join(parser.text)
        text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if len(text) > _MAX_BODY_CHARS:
        raise InboundRejected("body_too_large")
    return _clean_text(text).strip()


def _attachment_filename(part: EmailMessage, number: int) -> str:
    filename = re.split(r"[/\\]", part.get_filename("") or "")[-1]
    filename = "".join(char for char in filename if unicodedata.category(char) not in {"Cc", "Cf", "Cs"})
    filename = filename[:180].strip(" .")
    return filename or f"attachment-{number}{_IMAGE_EXTENSIONS.get(part.get_content_type(), '')}"


def _extract_content(message: EmailMessage) -> tuple[str, tuple[InboundAttachment, ...]]:
    bodies: dict[str, list[EmailMessage]] = {"text/plain": [], "text/html": []}
    attachments = []
    attachment_bytes = 0
    for part in _checked_parts(message):
        content_type = part.get_content_type()
        if content_type in _REPORT_TYPES:
            raise InboundRejected("automatic_message")
        if part.get_content_maintype() == "message":
            raise InboundRejected("unsupported_message_part")
        if part.is_multipart():
            if part.get_content_disposition() == "attachment" or part.get_filename() is not None:
                raise InboundRejected("unsupported_message_part")
            continue
        if content_type in bodies and part.get_content_disposition() != "attachment" and part.get_filename() is None:
            bodies[content_type].append(part)
            continue

        if len(attachments) >= _MAX_ATTACHMENTS:
            raise InboundRejected("too_many_attachments")
        content = _decode_payload(part)
        attachment_bytes += len(content)
        if len(content) > _MAX_ATTACHMENT_BYTES or attachment_bytes > _MAX_ATTACHMENTS_BYTES:
            raise InboundRejected("attachments_too_large")
        attachments.append(InboundAttachment(_attachment_filename(part, len(attachments) + 1), content_type, content))
    for candidates in bodies.values():
        for part in candidates:
            if text := _body_text(_decode_payload(part), part):
                return text, tuple(attachments)
    return "", tuple(attachments)


def parse_inbound(raw: bytes, *, trusted_authserv_id: str | None) -> InboundMessage:
    """Parse one delivery for intake without exposing message content in errors."""
    try:
        message = _parse_mime(raw)
        sender = _sender(message)
        _reject_non_requests(message)
        identifiers = _identifier_list(message, "message-id")
        reference_ids = _identifier_list(message, "references") + _identifier_list(message, "in-reply-to")
        references = tuple(reversed(dict.fromkeys(reversed(reference_ids))))
        subject = " ".join(_clean_text(str(message.get("Subject", ""))).split())[:_MAX_SUBJECT_CHARS]
        body, attachments = _extract_content(message)
        return InboundMessage(
            sender, subject, body, identifiers[0] if len(identifiers) == 1 else None,
            references[-_MAX_REFERENCES:], attachments, _authentication(message, sender, trusted_authserv_id),
        )
    except InboundRejected:
        raise
    except (LookupError, MessageError, RecursionError, ValueError):
        raise InboundRejected("invalid_message") from None
