import imaplib
import ssl

import pytest


pytestmark = pytest.mark.no_db


class Mailbox:
    def __init__(self, *, uidvalidity=b"9", uidnext=b"24", search=b"", sizes=None, bodies=None, body_responses=None):
        self.commands = []
        self.responses = {"UIDVALIDITY": [uidvalidity], "UIDNEXT": [uidnext]}
        self.search = search
        self.sizes = sizes or {}
        self.bodies = bodies or {}
        self.body_responses = body_responses or {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, username, password):
        return "OK", [b"authenticated"]

    def select(self, folder, readonly=False):
        self.commands.append(("EXAMINE" if readonly else "SELECT", folder))
        return "OK", [b"12"]

    def response(self, name):
        return name, self.responses.pop(name, [None])

    def uid(self, command, *args):
        self.commands.append((command, *args))
        if command == "SEARCH":
            return "OK", [self.search]
        uid, query = args
        uid = int(uid)
        if query == "(UID RFC822.SIZE)":
            return "OK", [f"2 (UID {uid} RFC822.SIZE {self.sizes[uid]})".encode()]
        if uid in self.body_responses:
            return "OK", self.body_responses[uid]
        if uid not in self.bodies:
            return "OK", [None]
        literal = self.bodies[uid]
        return "OK", [(f"2 (BODY[] {{{len(literal)}}}".encode(), literal), f" UID {uid})".encode()]


def _read(monkeypatch, mailbox, *, uidvalidity, last_uid=0, limit=20):
    from mail_service import inbound_transport as inbound

    def connect(host, port, *, ssl_context, timeout):
        assert (host, port) == ("imap.example.test", 993)
        assert ssl_context.verify_mode == ssl.CERT_REQUIRED
        assert ssl_context.check_hostname
        assert timeout > 0
        return mailbox

    monkeypatch.setattr(inbound, "_BoundedIMAP", connect)
    config = inbound.InboundConfig(
        host="imap.example.test", port=993, address="helpdesk@example.test",
        username="fixture-user", password="fixture-password",
    )
    return inbound.read_inbox(config, uidvalidity=uidvalidity, last_uid=last_uid, limit=limit)


def test_config_is_disabled_by_default(monkeypatch):
    from mail_service.inbound_transport import load_inbound_config

    monkeypatch.delenv("KOORDINATA_MAIL_INBOUND_ENABLED", raising=False)
    assert load_inbound_config() is None


def test_config_reads_inbound_credential_files_and_does_not_show_them(monkeypatch, tmp_path):
    from mail_service.inbound_transport import load_inbound_config

    monkeypatch.setenv("KOORDINATA_MAIL_INBOUND_ENABLED", "1")
    monkeypatch.setenv("KOORDINATA_MAIL_IMAP_HOST", "imap.example.test")
    monkeypatch.setenv("KOORDINATA_MAIL_INBOUND_ADDRESS", "Helpdesk@EXAMPLE.TEST")
    monkeypatch.setenv("KOORDINATA_MAIL_INBOUND_TRUSTED_AUTHSERV_ID", "mta.example.test")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))
    (tmp_path / "koordinata-imap-user").write_text("mock-user\n", encoding="utf-8")
    (tmp_path / "koordinata-imap-password").write_text("mock-password\n", encoding="utf-8")

    config = load_inbound_config()
    assert (config.address, config.port, config.folder) == ("helpdesk@example.test", 993, "INBOX")
    assert config.trusted_authserv_id == "mta.example.test"
    assert (config.username, config.password) == ("mock-user", "mock-password")
    assert "mock-" not in repr(config)


@pytest.fixture
def same_mailbox_smtp_credentials(monkeypatch, tmp_path):
    monkeypatch.setenv("KOORDINATA_MAIL_INBOUND_ENABLED", "1")
    monkeypatch.setenv("KOORDINATA_MAIL_IMAP_HOST", "imap.example.test")
    monkeypatch.setenv("KOORDINATA_MAIL_INBOUND_ADDRESS", "helpdesk@example.test")
    monkeypatch.setenv("KOORDINATA_MAIL_FROM", "Helpdesk@EXAMPLE.TEST")
    monkeypatch.setenv("KOORDINATA_MAIL_IMAP_REUSE_SMTP_CREDENTIALS", "1")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))
    monkeypatch.delenv("KOORDINATA_MAIL_IMAP_USER", raising=False)
    monkeypatch.delenv("KOORDINATA_MAIL_IMAP_PASSWORD", raising=False)
    (tmp_path / "koordinata-smtp-user").write_text("Helpdesk@EXAMPLE.TEST\n", encoding="utf-8")
    (tmp_path / "koordinata-smtp-password").write_text("fixture-passphrase\n", encoding="utf-8")
    return tmp_path


def test_configuration_can_explicitly_reuse_same_mailbox_smtp_credentials(same_mailbox_smtp_credentials):
    from mail_service.inbound_transport import load_inbound_config

    config = load_inbound_config()
    assert (config.username, config.password) == ("Helpdesk@EXAMPLE.TEST", "fixture-passphrase")
    assert "fixture-passphrase" not in repr(config)


@pytest.mark.parametrize("mismatch", ["sender", "username"])
def test_configuration_refuses_smtp_credentials_for_another_mailbox(
    monkeypatch, same_mailbox_smtp_credentials, mismatch,
):
    from mail_service.inbound_transport import load_inbound_config

    if mismatch == "sender":
        monkeypatch.setenv("KOORDINATA_MAIL_FROM", "other@example.test")
    else:
        (same_mailbox_smtp_credentials / "koordinata-smtp-user").write_text("other@example.test", encoding="utf-8")
    with pytest.raises(ValueError, match="^Invalid Koordinata inbound mail configuration$"):
        load_inbound_config()


def test_configuration_requires_explicit_smtp_reuse_opt_in(monkeypatch, same_mailbox_smtp_credentials):
    from mail_service.inbound_transport import load_inbound_config

    monkeypatch.delenv("KOORDINATA_MAIL_IMAP_REUSE_SMTP_CREDENTIALS")
    with pytest.raises(ValueError, match="^Invalid Koordinata inbound mail configuration$"):
        load_inbound_config()


def test_configuration_prefers_complete_dedicated_imap_credentials(monkeypatch, same_mailbox_smtp_credentials):
    from mail_service.inbound_transport import load_inbound_config

    monkeypatch.setenv("KOORDINATA_MAIL_IMAP_USER", "dedicated-user")
    monkeypatch.setenv("KOORDINATA_MAIL_IMAP_PASSWORD", "dedicated-passphrase")
    config = load_inbound_config()
    assert (config.username, config.password) == ("dedicated-user", "dedicated-passphrase")


@pytest.mark.parametrize("setting", ["KOORDINATA_MAIL_IMAP_USER", "KOORDINATA_MAIL_IMAP_PASSWORD"])
def test_configuration_refuses_partial_dedicated_imap_credentials(monkeypatch, same_mailbox_smtp_credentials, setting):
    from mail_service.inbound_transport import load_inbound_config

    monkeypatch.setenv(setting, "dedicated-fixture-value")
    with pytest.raises(ValueError, match="^Invalid Koordinata inbound mail configuration$"):
        load_inbound_config()


@pytest.mark.parametrize("stored_validity", [None, 8])
def test_new_or_recreated_inbox_starts_at_uidnext_minus_one(monkeypatch, stored_validity):
    mailbox = Mailbox()
    batch = _read(monkeypatch, mailbox, uidvalidity=stored_validity)
    assert (batch.uidvalidity, batch.initial_checkpoint, batch.deliveries) == (9, 23, ())
    assert mailbox.commands == [("EXAMINE", '"INBOX"')]


def test_exhausted_uid_range_never_searches_from_a_future_uid(monkeypatch):
    mailbox = Mailbox()
    batch = _read(monkeypatch, mailbox, uidvalidity=9, last_uid=23)
    assert batch.initial_checkpoint is None
    assert batch.deliveries == ()
    assert mailbox.commands == [("EXAMINE", '"INBOX"')]


def test_poll_fetches_in_uid_order_with_read_only_full_body_fetch(monkeypatch):
    mailbox = Mailbox(search=b"23 17 21 24", sizes={21: 3, 23: 3}, bodies={21: b"one", 23: b"two"})
    batch = _read(monkeypatch, mailbox, uidvalidity=9, last_uid=17, limit=1)
    assert [(item.uid, item.raw, item.rejected_reason) for item in batch.deliveries] == [(21, b"one", None)]
    assert mailbox.commands == [
        ("EXAMINE", '"INBOX"'), ("SEARCH", None, "UID", "18:23"),
        ("FETCH", "21", "(UID RFC822.SIZE)"), ("FETCH", "21", "(UID BODY.PEEK[])"),
    ]


def test_poll_accepts_the_provider_literal_when_rfc822_size_differs(monkeypatch):
    class ProviderMailbox(Mailbox):
        def uid(self, command, *args):
            if command == "FETCH" and args == ("52", "(UID RFC822.SIZE)"):
                self.commands.append((command, *args))
                return "OK", [b"1 (UID 52 RFC822.SIZE 4341)"]
            if command == "FETCH" and args[0] == "52" and args[1].startswith("(UID BODY.PEEK[]"):
                self.commands.append((command, *args))
                field = b"BODY[]" if args[1] == "(UID BODY.PEEK[])" else b"BODY[]<0>"
                return "OK", [(b"1 (UID 52 " + field + b" {4199}", b"x" * 4199), b")"]
            return super().uid(command, *args)

    mailbox = ProviderMailbox(uidnext=b"53", search=b"52")
    batch = _read(monkeypatch, mailbox, uidvalidity=9, last_uid=51)
    assert [(item.uid, item.raw, item.rejected_reason) for item in batch.deliveries] == [(52, b"x" * 4199, None)]
    assert mailbox.commands[-1] == ("FETCH", "52", "(UID BODY.PEEK[])")


def test_poll_reserves_capacity_for_a_full_download(monkeypatch):
    from mail_service import inbound_transport as inbound

    monkeypatch.setattr(inbound, "MAX_MESSAGE_BYTES", 8)
    monkeypatch.setattr(inbound, "_MAX_BATCH_BYTES", 12)
    mailbox = Mailbox(search=b"20 21", sizes={20: 3, 21: 2}, bodies={20: b"123456", 21: b"1234567"})
    batch = _read(monkeypatch, mailbox, uidvalidity=9, last_uid=19)
    assert [(item.uid, item.raw) for item in batch.deliveries] == [(20, b"123456")]
    assert ("FETCH", "21", "(UID BODY.PEEK[])") not in mailbox.commands


def test_transport_rejects_oversized_literal_before_reading_it(monkeypatch):
    from mail_service import inbound_transport as inbound

    monkeypatch.setattr(inbound, "MAX_MESSAGE_BYTES", 8)
    mailbox = object.__new__(inbound._BoundedIMAP)
    monkeypatch.setattr(imaplib.IMAP4_SSL, "read", lambda *_: pytest.fail("oversized literal was read"))
    with pytest.raises(inbound.InboxUnavailable, match="^literal_limit$"):
        mailbox.read(9)


def test_poll_does_not_fetch_oversized_body(monkeypatch):
    mailbox = Mailbox(search=b"20", sizes={20: 100_000_000})
    batch = _read(monkeypatch, mailbox, uidvalidity=9, last_uid=19)
    assert [(item.uid, item.raw, item.rejected_reason) for item in batch.deliveries] == [
        (20, None, "message_too_large"),
    ]
    assert mailbox.commands[-1] == ("FETCH", "20", "(UID RFC822.SIZE)")


@pytest.mark.parametrize("metadata", [
    b"2 (UID 20 BODY[] {4}",
    b"2 (BODY[] {3}",
    b"2 (UID 22 BODY[] {3}",
    b"2 (UID 20 BODY[]<0> {3}",
])
def test_poll_never_continues_after_an_unconfirmed_fetch(monkeypatch, metadata):
    from mail_service.inbound_transport import InboxUnavailable

    mailbox = Mailbox(
        search=b"20 21", sizes={20: 3, 21: 3}, bodies={21: b"two"}, body_responses={20: [(metadata, b"one"), b")"]},
    )
    with pytest.raises(InboxUnavailable, match="body_unconfirmed"):
        _read(monkeypatch, mailbox, uidvalidity=9, last_uid=19)
    assert ("FETCH", "21", "(UID RFC822.SIZE)") not in mailbox.commands


def test_mailbox_error_hides_server_response(monkeypatch):
    from mail_service.inbound_transport import InboxUnavailable

    class UnavailableMailbox(Mailbox):
        def login(self, username, password):
            raise imaplib.IMAP4.error("private server response")

    with pytest.raises(InboxUnavailable, match="^auth_unavailable$") as failure:
        _read(monkeypatch, UnavailableMailbox(), uidvalidity=9)
    assert failure.value.__suppress_context__


def _parse(*headers, body=b"A report.\r\n", trust=None):
    from mail_service.inbound_transport import parse_inbound

    return parse_inbound(b"\r\n".join(headers) + b"\r\n\r\n" + body, trusted_authserv_id=trust)


def test_parse_preserves_reply_identifiers_and_prefers_decoded_plain_text():
    message = _parse(
        b'From: "User" <User@EXAMPLE.TEST>', b"Subject: =?utf-8?B?0KLQtdGB0YI=?=",
        b"Message-ID: <Case.Sensitive@EXAMPLE.TEST>", b"References: <Origin@EXAMPLE.TEST>",
        b"In-Reply-To: <Direct@EXAMPLE.TEST>", b"MIME-Version: 1.0",
        b'Content-Type: multipart/alternative; boundary="alt"',
        body=(b"--alt\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Transfer-Encoding: base64\r\n\r\n"
              b"DQoNCkFjdHVhbCB0ZXh0DQo=\r\n--alt\r\nContent-Type: text/html\r\n\r\n<p>Alternate</p>\r\n--alt--\r\n"),
    )
    assert (message.sender, message.subject, message.body) == ("user@example.test", "Тест", "Actual text")
    assert message.message_id == "<Case.Sensitive@EXAMPLE.TEST>"
    assert message.references == ("<Origin@EXAMPLE.TEST>", "<Direct@EXAMPLE.TEST>")
    assert message.authentication == "unverified"


def test_parse_html_as_text_and_extract_images_and_path_free_attachment_names():
    message = _parse(
        b"From: user@example.test", b"MIME-Version: 1.0", b'Content-Type: multipart/mixed; boundary="mix"',
        body=(b"--mix\r\nContent-Type: text/html\r\n\r\n<p>Hello &amp; welcome</p>"
              b"<script>window.secret = 'text'</script><img src=https://example.test/>\r\n"
              b"--mix\r\nContent-Type: image/png\r\nContent-ID: <inline>\r\n"
              b"Content-Transfer-Encoding: base64\r\n\r\naW1hZ2U=\r\n"
              b"--mix\r\nContent-Type: application/pdf\r\nContent-Disposition: attachment; "
              b"filename*=utf-8''..%2F..%5Creport.pdf\r\n"
              b"Content-Transfer-Encoding: base64\r\n\r\ncmVwb3J0\r\n--mix--\r\n"),
    )
    assert message.body == "Hello & welcome"
    assert [(a.filename, a.content_type, a.content) for a in message.attachments] == [
        ("attachment-1.png", "image/png", b"image"), ("report.pdf", "application/pdf", b"report"),
    ]


@pytest.mark.parametrize(("header", "reason"), [
    (b"Auto-Submitted: auto-replied", "automatic_message"),
    (b"Return-Path: <>", "automatic_message"),
    (b"Precedence: bulk", "bulk_message"),
    (b"List-Id: List <list.example.test>", "bulk_message"),
    (b"Content-Type: multipart/report; report-type=delivery-status", "automatic_message"),
    (b"From: second@example.test", "invalid_sender"),
])
def test_rejects_non_request_mail_and_duplicate_sender(header, reason):
    from mail_service.inbound_transport import InboundRejected

    with pytest.raises(InboundRejected, match=f"^{reason}$"):
        _parse(b"From: user@example.test", header)


@pytest.mark.parametrize(("auth_headers", "trusted", "expected"), [
    ([b"mta.example.test; dmarc=pass header.from=example.test"], None, "unverified"),
    ([b"other.example.test; dmarc=pass header.from=example.test"], "mta.example.test", "unverified"),
    ([b"mta.example.test; dmarc=pass header.from=other.example.test"], "mta.example.test", "unverified"),
    ([b"mta.example.test; dmarc=pass (p=reject) header.from=EXAMPLE.TEST"], "mta.example.test", "trusted"),
    ([b"mta.example.test; dmarc=fail header.from=example.test"], "mta.example.test", "failed"),
    ([b"mta.example.test; dmarc=pass header.from=example.test",
      b"mta.example.test; dmarc=fail header.from=example.test"], "mta.example.test", "unverified"),
    ([b'mta.example.test; dkim=pass reason="x; dmarc=pass header.from=example.test; x"'],
     "mta.example.test", "unverified"),
    ([b"mta.example.test; dmarc=pass header.from=example.test header.from=other.example.test"],
     "mta.example.test", "unverified"),
])
def test_authentication_requires_one_unambiguous_gateway_dmarc_assertion(auth_headers, trusted, expected):
    headers = [b"Authentication-Results: " + value for value in auth_headers]
    message = _parse(b"From: user@example.test", *headers, trust=trusted)
    assert message.authentication == expected


def test_parser_rejects_excessive_mime_parts():
    from mail_service.inbound_transport import InboundRejected

    parts = b"--mix\r\nContent-Type: text/plain\r\n\r\nText\r\n" * 100 + b"--mix--\r\n"
    with pytest.raises(InboundRejected, match="^mime_too_complex$"):
        _parse(b"From: user@example.test", b'Content-Type: multipart/mixed; boundary="mix"', body=parts)


def test_direct_reply_identifier_keeps_priority_when_already_in_references():
    message = _parse(
        b"From: user@example.test", b"References: <Direct@example.test> <Other@example.test>",
        b"In-Reply-To: <Direct@example.test>",
    )
    assert message.references == ("<Other@example.test>", "<Direct@example.test>")


def test_plain_alternative_does_not_render_overlong_html_first():
    message = _parse(
        b"From: user@example.test", b'Content-Type: multipart/alternative; boundary="alt"',
        body=(b"--alt\r\nContent-Type: text/html\r\n\r\n<p>" + b"H" * 50_001 + b"</p>\r\n"
              b"--alt\r\nContent-Type: text/plain\r\n\r\nPlain text\r\n--alt--\r\n"),
    )
    assert message.body == "Plain text"


def test_empty_message_is_rejected_without_blocking_next_uid(monkeypatch):
    mailbox = Mailbox(search=b"20 21", sizes={20: 0, 21: 3}, bodies={21: b"one"})
    batch = _read(monkeypatch, mailbox, uidvalidity=9, last_uid=19)
    assert [(item.uid, item.raw, item.rejected_reason) for item in batch.deliveries] == [
        (20, None, "invalid_message"), (21, b"one", None),
    ]
    assert ("FETCH", "20", "(UID BODY.PEEK[])") not in mailbox.commands
