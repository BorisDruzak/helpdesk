"""Configure the inbound mail poller on an approved Helpdesk systemd host."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
import errno
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import tempfile


@dataclass(frozen=True)
class Profile:
    host: str
    config_dir: Path
    service: str
    systemd_dir: Path = Path("/etc/systemd/system")

    @property
    def environment(self) -> Path:
        return self.config_dir / "mail-intake.env"

    @property
    def dropin(self) -> Path:
        return self.systemd_dir / f"{self.service}.d" / "90-mail-intake.conf"


PROFILES = {
    "staging": Profile("test-helpdesk", Path("/etc/helpdesk-staging"), "helpdesk-staging.service"),
    "production": Profile("endpointplatform", Path("/etc/helpdesk"), "helpdesk-server.service"),
}
_HEADER = b"# Managed by configure_helpdesk_mail_intake.py\n"
_ENABLE = "KOORDINATA_MAIL_INBOUND_ENABLED"
_ADDRESS = "KOORDINATA_MAIL_INBOUND_ADDRESS"
_HOST = "KOORDINATA_MAIL_IMAP_HOST"
_PORT = "KOORDINATA_MAIL_IMAP_PORT"
_FOLDER = "KOORDINATA_MAIL_IMAP_FOLDER"
_AUTHSERV = "KOORDINATA_MAIL_INBOUND_TRUSTED_AUTHSERV_ID"
_REUSE = "KOORDINATA_MAIL_IMAP_REUSE_SMTP_CREDENTIALS"
_INBOUND_KEYS = {_ENABLE, _ADDRESS, _HOST, _PORT, _FOLDER, _AUTHSERV, _REUSE}
# Keep the address and authserv-id rules aligned with the mail service. This
# script also runs with the host's Python, outside the application virtualenv.
_MAILBOX = re.compile(
    r"[A-Za-z0-9!#$%&'*+/=?^_\x60{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_\x60{|}~-]+)*"
    r"@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+"
    r"[A-Za-z](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
)
_HOST_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_IMAP_HOST = re.compile(rf"{_HOST_LABEL}(?:\.{_HOST_LABEL})*\.?")
_AUTH_SERVICE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,253}")
_ENV_ASSIGNMENT = re.compile(rb'([A-Z_]+)="(?:[^\x00-\x1f\x7f-\xff"\\$\x60]|\\["\\$\x60])*"')


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--environment", choices=PROFILES, required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--enable", action="store_true", help="Enable the inbound poller")
    action.add_argument("--disable", action="store_true", help="Disable the poller and retain mailbox settings")
    parser.add_argument("--address", help="Full inbound mailbox address")
    parser.add_argument("--imap-host", help="IMAP TLS DNS name")
    parser.add_argument("--imap-port", type=int, help="IMAP TLS port (default: 993)")
    parser.add_argument("--folder", help="IMAP folder (default: INBOX)")
    parser.add_argument("--trusted-authserv-id", help="Verified Authentication-Results service identifier")
    parser.add_argument("--reuse-smtp-credentials", action="store_true", help="Allow reuse for the same mailbox")
    parser.add_argument("--restart", action="store_true", help="Apply immediately by restarting the Helpdesk service")
    args = parser.parse_args(argv)
    if args.disable:
        mailbox_options = (args.address, args.imap_host, args.imap_port, args.folder, args.trusted_authserv_id)
        if any(value is not None for value in mailbox_options) or args.reuse_smtp_credentials:
            parser.error("Mailbox settings require --enable")
        return args
    if args.address is None or args.imap_host is None:
        parser.error("--enable requires --address and --imap-host")
    if len(args.address) > 254 or not _MAILBOX.fullmatch(args.address) or len(args.address.split("@")[0]) > 64:
        parser.error("Invalid --address mailbox")
    if len(args.imap_host.rstrip(".")) > 253 or not _IMAP_HOST.fullmatch(args.imap_host):
        parser.error("Invalid --imap-host DNS name")
    args.imap_port = 993 if args.imap_port is None else args.imap_port
    if not 1 <= args.imap_port <= 65535:
        parser.error("Invalid --imap-port")
    args.folder = "INBOX" if args.folder is None else args.folder
    if not args.folder.strip() or not all(32 <= ord(char) <= 126 for char in args.folder):
        parser.error("Invalid --folder")
    if args.trusted_authserv_id is not None and not _AUTH_SERVICE_ID.fullmatch(args.trusted_authserv_id):
        parser.error("Invalid --trusted-authserv-id")
    return args


def _assignment(key: str, value: str) -> bytes:
    # systemd's EnvironmentFile double quotes preserve these four escaped characters.
    quoted = re.sub(r'["\\$\x60]', lambda match: "\\" + match[0], value)
    return f'{key}="{quoted}"\n'.encode("ascii")


def _environment_content(args: argparse.Namespace, before: bytes | None) -> bytes:
    if args.disable:
        disabled = _assignment(_ENABLE, "0")
        if before is None:
            return _HEADER + disabled
        return before.replace(_assignment(_ENABLE, "1"), disabled, 1)
    settings = {
        _ENABLE: "1",
        _ADDRESS: args.address.lower(),
        _HOST: args.imap_host.lower(),
        _PORT: str(args.imap_port),
        _FOLDER: args.folder.strip(),
        _AUTHSERV: args.trusted_authserv_id or "",
        _REUSE: "1" if args.reuse_smtp_credentials else "0",
    }
    return _HEADER + b"".join(_assignment(key, value) for key, value in settings.items())


def _require_directory(path: Path) -> None:
    metadata = path.lstat()
    if not stat.S_ISDIR(metadata.st_mode) or path.resolve(strict=True) != path:
        raise ValueError(f"Expected a physical directory at {path}")
    if os.name == "posix" and (metadata.st_uid != os.geteuid() or metadata.st_mode & 0o022):
        raise ValueError(f"Expected a protected directory at {path}")


def _read_managed(path: Path, mode: int) -> bytes | None:
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
        raise ValueError(f"Expected a regular managed file at {path}")
    if os.name == "posix" and (metadata.st_uid != os.geteuid() or stat.S_IMODE(metadata.st_mode) != mode):
        raise ValueError(f"Expected a protected managed file at {path}")
    return path.read_bytes()


def _validate_managed_environment(content: bytes) -> None:
    lines = content.splitlines(keepends=True)
    if not lines or lines[0] != _HEADER or len(lines) > len(_INBOUND_KEYS) + 1:
        raise ValueError("Unmanaged mail intake environment file")
    keys = set()
    for line in lines[1:]:
        match = _ENV_ASSIGNMENT.fullmatch(line[:-1]) if line.endswith(b"\n") else None
        if not match:
            raise ValueError("Unmanaged mail intake environment file")
        key = match[1].decode("ascii")
        if key not in _INBOUND_KEYS or key in keys:
            raise ValueError("Unmanaged mail intake environment file")
        keys.add(key)
    if not any(_assignment(_ENABLE, value) in lines for value in ("0", "1")):
        raise ValueError("Unmanaged mail intake environment file")


def _write_atomic(path: Path, content: bytes, mode: int) -> None:
    descriptor, temporary_name = tempfile.mkstemp(prefix=".mail-intake-", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            os.chmod(temporary, mode)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _systemctl(*args: str) -> str:
    try:
        completed = subprocess.run(
            ["/usr/bin/systemctl", "--no-ask-password", "--no-pager", *args],
            check=True,
            text=True,
            capture_output=True,
        )
    except subprocess.CalledProcessError:
        raise OSError(f"systemctl {args[0]} failed") from None
    return completed.stdout


def _service_state(profile: Profile) -> str:
    output = _systemctl("show", "--property=Id,LoadState,ActiveState", profile.service)
    properties = dict(line.split("=", 1) for line in output.splitlines() if "=" in line)
    if properties.get("Id") != profile.service or properties.get("LoadState") != "loaded":
        raise ValueError(f"Helpdesk service {profile.service} is not loaded")
    return properties.get("ActiveState", "")


def _restart(profile: Profile) -> None:
    _systemctl("restart", profile.service)
    _systemctl("is-active", "--quiet", profile.service)


def _rollback(
    profile: Profile,
    applied: list[tuple[Path, bytes | None, int]],
    created_directory: bool,
    restart_attempted: bool,
    old_state: str,
) -> None:
    failed = False
    for path, before, mode in reversed(applied):
        try:
            if before is None:
                path.unlink(missing_ok=True)
            else:
                _write_atomic(path, before, mode)
        except OSError:
            failed = True
    if created_directory:
        try:
            profile.dropin.parent.rmdir()
        except OSError as error:
            if error.errno != errno.ENOTEMPTY:
                failed = True
    if failed:
        raise OSError("Could not restore managed files")
    if applied:
        _systemctl("daemon-reload")
    if restart_attempted:
        if old_state == "active":
            _restart(profile)
        else:
            _systemctl("stop", profile.service)


def configure(args: argparse.Namespace) -> bool:
    profile = PROFILES[args.environment]
    old_state = _service_state(profile)
    if args.restart and old_state not in {"active", "inactive", "failed"}:
        raise ValueError("Wait for the Helpdesk service state to settle before restarting")
    _require_directory(profile.config_dir)
    _require_directory(profile.systemd_dir)
    try:
        _require_directory(profile.dropin.parent)
        missing_directory = False
    except FileNotFoundError:
        missing_directory = True
    environment = _read_managed(profile.environment, 0o600)
    if environment is not None:
        _validate_managed_environment(environment)
    dropin = _read_managed(profile.dropin, 0o644)
    desired_dropin = _HEADER + f"[Service]\nEnvironmentFile={profile.environment.as_posix()}\n".encode("ascii")
    if dropin is not None and dropin != desired_dropin:
        raise ValueError("Unmanaged mail intake systemd drop-in")
    updates = (
        (profile.environment, environment, _environment_content(args, environment), 0o600),
        (profile.dropin, dropin, desired_dropin, 0o644),
    )
    applied = []
    created_directory = False
    restart_attempted = False
    step = "Writing mail intake configuration"
    try:
        if missing_directory:
            profile.dropin.parent.mkdir(mode=0o755)
            created_directory = True
        for path, before, after, mode in updates:
            if before != after:
                _write_atomic(path, after, mode)
                applied.append((path, before, mode))
        if applied:
            step = "Reloading systemd"
            _systemctl("daemon-reload")
        if args.restart:
            step = "Restarting Helpdesk"
            restart_attempted = True
            _restart(profile)
    except (OSError, KeyboardInterrupt):
        try:
            _rollback(profile, applied, created_directory, restart_attempted, old_state)
        except (OSError, KeyboardInterrupt):
            raise ValueError(f"{step} failed and rollback could not be verified") from None
        raise ValueError(f"{step} failed; previous configuration restored") from None
    return bool(applied)


@contextmanager
def _deployment_lock(profile: Profile):
    import fcntl

    path = Path("/run/lock") / f"{profile.service}.deploy.lock"
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        metadata = os.fstat(descriptor)
        if (not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1
                or metadata.st_uid != 0 or metadata.st_mode & 0o022):
            raise ValueError("Unsafe deployment lock")
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    profile = PROFILES[args.environment]
    if os.name != "posix" or os.geteuid() != 0 or socket.gethostname().split(".")[0] != profile.host:
        raise SystemExit(f"Run as root on the approved {args.environment} Helpdesk host")
    try:
        with _deployment_lock(profile):
            changed = configure(args)
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from None
    status = "updated" if changed else "unchanged"
    activation = "Helpdesk restarted" if args.restart else "Configuration takes effect at the next Helpdesk restart"
    print(f"{profile.service} inbound mail configuration {status}. {activation}.")


if __name__ == "__main__":
    main()
