import os
from pathlib import Path
import stat
import subprocess
import sys

import pytest

from scripts import configure_helpdesk_mail_intake as provision


SCRIPT = Path(__file__).with_name("configure_helpdesk_mail_intake.py")
ENABLE = ("--enable", "--address", "Desk@Example.test", "--imap-host", "imap.example.test")


@pytest.fixture
def profile(tmp_path, monkeypatch):
    config = tmp_path / "etc" / "helpdesk-staging"
    config.mkdir(parents=True)
    units = tmp_path / "etc" / "systemd" / "system"
    units.mkdir(parents=True)
    profile = provision.Profile("test-helpdesk", config, "helpdesk-staging.service", units)
    monkeypatch.setitem(provision.PROFILES, "staging", profile)
    return profile


@pytest.fixture
def systemctl(monkeypatch, profile):
    calls = []

    def invoke(*args):
        calls.append(args)
        if args[0] == "show":
            return f"Id={profile.service}\nLoadState=loaded\nActiveState=active\n"
        return ""

    monkeypatch.setattr(provision, "_systemctl", invoke)
    return calls


def configure(*args):
    options = provision.parse_args(["--environment", "staging", *args])
    return provision.configure(options)


def test_enable_writes_only_inbound_settings(profile, systemctl):
    smtp = profile.config_dir / "helpdesk.env"
    smtp.write_bytes(b"KOORDINATA_MAIL_ENABLED=1\n")
    profile.dropin.parent.mkdir()
    existing_override = profile.dropin.parent / "40-smtp.conf"
    existing_override.write_bytes(b"[Service]\nLoadCredential=koordinata-smtp-user:/protected/user\n")

    assert configure(*ENABLE, "--reuse-smtp-credentials", "--trusted-authserv-id", "mx.example.test")

    assert profile.environment.read_text().splitlines()[1:] == [
        'KOORDINATA_MAIL_INBOUND_ENABLED="1"',
        'KOORDINATA_MAIL_INBOUND_ADDRESS="desk@example.test"',
        'KOORDINATA_MAIL_IMAP_HOST="imap.example.test"',
        'KOORDINATA_MAIL_IMAP_PORT="993"',
        'KOORDINATA_MAIL_IMAP_FOLDER="INBOX"',
        'KOORDINATA_MAIL_INBOUND_TRUSTED_AUTHSERV_ID="mx.example.test"',
        'KOORDINATA_MAIL_IMAP_REUSE_SMTP_CREDENTIALS="1"',
    ]
    assert profile.dropin.read_text().splitlines()[1:] == [
        "[Service]",
        f"EnvironmentFile={profile.environment.as_posix()}",
    ]
    assert smtp.read_bytes() == b"KOORDINATA_MAIL_ENABLED=1\n"
    assert existing_override.read_bytes() == b"[Service]\nLoadCredential=koordinata-smtp-user:/protected/user\n"
    if os.name == "posix":
        assert stat.S_IMODE(profile.environment.stat().st_mode) == 0o600
        assert profile.environment.stat().st_uid == os.geteuid()
        assert stat.S_IMODE(profile.dropin.stat().st_mode) == 0o644
    assert [call[0] for call in systemctl] == ["show", "daemon-reload"]


def test_disable_keeps_mailbox_settings_and_restarts_selected_unit(profile, systemctl):
    configure(*ENABLE, "--folder", "Inbox/Saved Items")
    enabled = profile.environment.read_bytes()
    dropin = profile.dropin.read_bytes()
    systemctl.clear()

    assert configure("--disable", "--restart")

    assert profile.environment.read_bytes() == enabled.replace(
        b'KOORDINATA_MAIL_INBOUND_ENABLED="1"', b'KOORDINATA_MAIL_INBOUND_ENABLED="0"'
    )
    assert profile.dropin.read_bytes() == dropin
    assert [call[0] for call in systemctl] == ["show", "daemon-reload", "restart", "is-active"]
    assert systemctl[-2] == ("restart", "helpdesk-staging.service")


def test_unchanged_files_can_be_activated_later(profile, systemctl):
    assert configure(*ENABLE)
    systemctl.clear()
    assert not configure(*ENABLE, "--restart")
    assert [call[0] for call in systemctl] == ["show", "restart", "is-active"]


@pytest.mark.parametrize(
    "arguments",
    [
        ("--enable", "--address", "Desk <desk@example.test>", "--imap-host", "imap.example.test"),
        ("--enable", "--address", "desk@example.test\nPATH=/evil", "--imap-host", "imap.example.test"),
        ("--enable", "--address", "desk@example.test", "--imap-host", "https://imap.example.test"),
        (*ENABLE, "--imap-port", "65536"),
        (*ENABLE, "--folder", "INBOX\nINJECTED=yes"),
        (*ENABLE, "--folder", ""),
        (*ENABLE, "--trusted-authserv-id", "bad; dmarc=pass"),
        ("--disable", "--reuse-smtp-credentials"),
    ],
)
def test_invalid_arguments_fail_before_host_operations(arguments, profile):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--environment", "staging", *arguments],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert "error:" in result.stderr
    assert "root on" not in result.stderr
    assert not profile.environment.exists()


def test_refuses_missing_systemd_service(profile, monkeypatch):
    monkeypatch.setattr(
        provision, "_systemctl", lambda *args: f"Id={profile.service}\nLoadState=not-found\nActiveState=inactive\n"
    )

    with pytest.raises(ValueError, match="not loaded"):
        configure(*ENABLE)

    assert not profile.environment.exists()
    assert not profile.dropin.parent.exists()


def test_refuses_existing_unmanaged_dropin(profile, systemctl):
    profile.dropin.parent.mkdir()
    profile.dropin.write_bytes(b"[Service]\nProtectHome=false\n")

    with pytest.raises(ValueError, match="Unmanaged"):
        configure(*ENABLE)

    assert not profile.environment.exists()
    assert profile.dropin.read_bytes() == b"[Service]\nProtectHome=false\n"
    assert [call[0] for call in systemctl] == ["show"]


def test_failed_initial_reload_removes_own_files(profile, monkeypatch, systemctl):
    invoke = provision._systemctl

    def fail_reload(*args):
        output = invoke(*args)
        if args[0] == "daemon-reload" and systemctl.count(args) == 1:
            raise OSError("reload failed")
        return output

    monkeypatch.setattr(provision, "_systemctl", fail_reload)

    with pytest.raises(ValueError, match="restored"):
        configure(*ENABLE)

    assert not profile.environment.exists()
    assert not profile.dropin.parent.exists()
    assert [call[0] for call in systemctl] == ["show", "daemon-reload", "daemon-reload"]


def test_failed_restart_restores_last_config_and_active_service(profile, monkeypatch, systemctl):
    configure(*ENABLE)
    enabled = profile.environment.read_bytes()
    dropin = profile.dropin.read_bytes()
    systemctl.clear()
    invoke = provision._systemctl

    def fail_restart(*args):
        output = invoke(*args)
        if args[0] == "restart" and systemctl.count(args) == 1:
            assert b'KOORDINATA_MAIL_INBOUND_ENABLED="0"' in profile.environment.read_bytes()
            raise OSError("restart failed")
        if args[0] == "restart":
            assert profile.environment.read_bytes() == enabled
        return output

    monkeypatch.setattr(provision, "_systemctl", fail_restart)

    with pytest.raises(ValueError, match="restored"):
        configure("--disable", "--restart")

    assert profile.environment.read_bytes() == enabled
    assert profile.dropin.read_bytes() == dropin
    assert [call[0] for call in systemctl] == [
        "show", "daemon-reload", "restart", "daemon-reload", "restart", "is-active"
    ]

def test_escaped_mailbox_and_folder_remain_valid_for_later_disable(profile, systemctl):
    configure(
        "--enable", "--address", "Desk$'`@Example.test", "--imap-host", "imap.example.test",
        "--folder", 'Inbox/Report "A" \\ $ `',
    )

    enabled = profile.environment.read_text()
    assert r'''KOORDINATA_MAIL_INBOUND_ADDRESS="desk\$'\`@example.test"''' in enabled
    assert 'KOORDINATA_MAIL_IMAP_FOLDER="Inbox/Report \\"A\\" \\\\ \\$ \\`"' in enabled

    assert configure("--disable")
    assert profile.environment.read_text() == enabled.replace('ENABLED="1"', 'ENABLED="0"')


def test_failed_second_write_preserves_other_dropins(profile, monkeypatch, systemctl):
    profile.dropin.parent.mkdir()
    existing_override = profile.dropin.parent / "40-smtp.conf"
    existing_override.write_bytes(b"[Service]\nLoadCredential=koordinata-smtp-user:/protected/user\n")
    atomic_write = provision._write_atomic

    def fail_dropin(path, content, mode):
        if path == profile.dropin:
            raise OSError("write failed")
        atomic_write(path, content, mode)

    monkeypatch.setattr(provision, "_write_atomic", fail_dropin)

    with pytest.raises(ValueError, match="restored"):
        configure(*ENABLE)

    assert not profile.environment.exists()
    assert not profile.dropin.exists()
    assert existing_override.read_bytes() == b"[Service]\nLoadCredential=koordinata-smtp-user:/protected/user\n"


def test_rejects_symlink_before_reading_other_files(profile, systemctl):
    smtp = profile.config_dir / "helpdesk.env"
    smtp.write_bytes(b"KOORDINATA_MAIL_ENABLED=1\n")
    try:
        profile.environment.symlink_to(smtp)
    except OSError:
        pytest.skip("This Windows account cannot create symlinks")

    with pytest.raises(ValueError, match="regular managed file"):
        configure(*ENABLE)

    assert profile.environment.is_symlink()
    assert smtp.read_bytes() == b"KOORDINATA_MAIL_ENABLED=1\n"
    assert not profile.dropin.exists()


def test_refuses_unmanaged_environment_with_unrelated_assignments(profile, systemctl):
    content = b'# Managed by configure_helpdesk_mail_intake.py\nKOORDINATA_MAIL_SMTP_USER="existing"\n'
    profile.environment.write_bytes(content)
    profile.environment.chmod(0o600)

    with pytest.raises(ValueError, match="Unmanaged"):
        configure(*ENABLE)

    assert profile.environment.read_bytes() == content
    assert not profile.dropin.exists()
