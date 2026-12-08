
from dataclasses import dataclass, field
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

from cryptography.fernet import Fernet


_ADDRESS = re.compile(
    r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*"
    r"@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+"
    r"[A-Za-z](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
)


def normalize_address(value: object) -> str | None:
    address = str(value or "").strip().lower()
    if len(address) > 254 or not _ADDRESS.fullmatch(address) or len(address.split("@")[0]) > 64:
        return None
    return address


@dataclass(frozen=True)
class MailConfig:
    host: str
    port: int
    tls: str
    sender: str
    origin: str
    cipher: Fernet = field(repr=False)
    username: str = field(default="", repr=False)
    password: str = field(default="", repr=False)
    ca_file: str | None = None
    ticket_mail: bool = False
    recipient_allowlist: frozenset[str] | None = None

    def allows_recipient(self, email: str) -> bool:
        return self.recipient_allowlist is None or email in self.recipient_allowlist


def enabled() -> bool:
    return os.getenv("KOORDINATA_MAIL_ENABLED") == "1"


def inbound_enabled() -> bool:
    return os.getenv("KOORDINATA_MAIL_INBOUND_ENABLED") == "1"


def ticket_mail_enabled() -> bool:
    return enabled() and os.getenv("KOORDINATA_MAIL_TICKETS") == "1"


def ticket_email_login_consent_required(config: MailConfig | None) -> bool:
    return os.getenv("KOORDINATA_MAIL_REQUIRE_LOGIN_CONSENT") == "1" and config is not None and config.ticket_mail


def _credential(name: str, environment: str) -> str:
    if directory := os.getenv("CREDENTIALS_DIRECTORY"):
        try:
            return (Path(directory) / name).read_text(encoding="utf-8").rstrip("\r\n")
        except FileNotFoundError:
            pass
    return os.getenv(environment, "")


def load_config() -> MailConfig | None:
    if not enabled():
        return None
    try:
        host = os.environ["KOORDINATA_MAIL_SMTP_HOST"].strip()
        sender = normalize_address(os.environ["KOORDINATA_MAIL_FROM"])
        origin = os.environ["KOORDINATA_MAIL_ORIGIN"].strip()
        parsed = urlsplit(origin)
        tls = os.getenv("KOORDINATA_MAIL_TLS", "starttls")
        port = int(os.getenv("KOORDINATA_MAIL_SMTP_PORT", "465" if tls == "implicit" else "587"))
        user = _credential("koordinata-smtp-user", "KOORDINATA_MAIL_SMTP_USER")
        password = _credential("koordinata-smtp-password", "KOORDINATA_MAIL_SMTP_PASSWORD")
        cipher = Fernet(_credential("koordinata-mail-key", "KOORDINATA_MAIL_KEY"))
        allowlist = os.getenv("KOORDINATA_MAIL_RECIPIENT_ALLOWLIST")
        recipients = None if allowlist is None else frozenset(normalize_address(item) for item in allowlist.split(","))
        if (
            not host or sender is None or parsed.scheme != "https" or not parsed.hostname
            or parsed.username is not None or parsed.password is not None
            or parsed.path not in ("", "/") or parsed.query or parsed.fragment
            or origin not in (f"https://{parsed.netloc}", f"https://{parsed.netloc}/")
            or any(character.isspace() or character == "\\" for character in origin)
            or not 1 <= port <= 65535 or tls not in {"implicit", "starttls"}
            or bool(user) != bool(password)
            or (recipients is not None and None in recipients)
        ):
            raise ValueError
        _ = parsed.port
    except (KeyError, OSError, ValueError, UnicodeError):
        raise ValueError("Invalid Koordinata mail configuration") from None
    return MailConfig(
        host, port, tls, sender, origin.rstrip("/"), cipher, user, password,
        os.getenv("KOORDINATA_MAIL_CA_FILE") or None, ticket_mail_enabled(), recipients,
    )
