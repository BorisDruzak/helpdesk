
from dataclasses import dataclass, field
import os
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


def enabled() -> bool:
    return os.getenv("KOORDINATA_MAIL_ENABLED") == "1"


def ticket_mail_enabled() -> bool:
    return enabled() and os.getenv("KOORDINATA_MAIL_TICKETS") == "1"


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
        user = os.getenv("KOORDINATA_MAIL_SMTP_USER", "")
        password = os.getenv("KOORDINATA_MAIL_SMTP_PASSWORD", "")
        cipher = Fernet(os.environ["KOORDINATA_MAIL_KEY"])
        if (
            not host or sender is None or parsed.scheme != "https" or not parsed.hostname
            or parsed.username is not None or parsed.password is not None
            or parsed.path not in ("", "/") or parsed.query or parsed.fragment
            or origin not in (f"https://{parsed.netloc}", f"https://{parsed.netloc}/")
            or any(character.isspace() or character == "\\" for character in origin)
            or not 1 <= port <= 65535 or tls not in {"implicit", "starttls"}
            or bool(user) != bool(password)
        ):
            raise ValueError
        _ = parsed.port
    except (KeyError, ValueError, UnicodeError):
        raise ValueError("Invalid Koordinata mail configuration") from None
    return MailConfig(
        host, port, tls, sender, origin.rstrip("/"), cipher, user, password,
        os.getenv("KOORDINATA_MAIL_CA_FILE") or None, ticket_mail_enabled(),
    )
