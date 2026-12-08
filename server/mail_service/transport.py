
from dataclasses import dataclass
from email import policy
from email.message import EmailMessage
import smtplib
import ssl


@dataclass(frozen=True)
class DeliveryResult:
    status: str
    code: str | None = None
    invalid_recipient: bool = False


def _reply(stage: str, code: int) -> DeliveryResult:
    if 400 <= code < 500:
        return DeliveryResult("retry", f"{stage}_{code}")
    return DeliveryResult("failed", f"{stage}_{code}", stage == "rcpt" and code in {550, 551, 553})


def send_message(
    config, recipient: str, delivery_id: str, subject: str, body: str, *,
    outbound_message_id: str | None = None, reply_to: str | None = None,
    thread_parent: str | None = None, automatic: bool = False,
    attachments: tuple[tuple[str, str, bytes], ...] = (),
) -> DeliveryResult:
    message = EmailMessage(policy=policy.SMTP)
    message["From"] = config.sender
    message["To"] = recipient
    message["Subject"] = subject
    message["Message-ID"] = outbound_message_id or f"<{delivery_id}@{config.sender.split('@')[1]}>"
    if reply_to:
        message["Reply-To"] = reply_to
    if thread_parent:
        message["In-Reply-To"] = thread_parent
        message["References"] = thread_parent
    if automatic:
        message["Auto-Submitted"] = "auto-replied"
    message.set_content(body, cte="quoted-printable")
    for filename, mime_type, content in attachments:
        media_type, subtype = mime_type.split("/", 1)
        message.add_attachment(content, maintype=media_type, subtype=subtype, filename=filename)
    message_bytes = message.as_bytes()
    smtp = None
    stage = "connect"
    try:
        context = ssl.create_default_context(cafile=config.ca_file)
        if config.tls == "implicit":
            smtp = smtplib.SMTP_SSL(config.host, config.port, timeout=8, context=context)
        else:
            smtp = smtplib.SMTP(config.host, config.port, timeout=8)
            stage = "tls"
            smtp.starttls(context=context)
        stage = "ehlo"
        code, _ = smtp.ehlo()
        if code != 250:
            return _reply(stage, code)
        if config.username:
            stage = "auth"
            smtp.login(config.username, config.password)
        stage = "mail"
        code, _ = smtp.mail(config.sender)
        if code != 250:
            return _reply(stage, code)
        stage = "rcpt"
        code, _ = smtp.rcpt(recipient)
        if code not in {250, 251}:
            return _reply(stage, code)
        stage = "data"
        code, _ = smtp.data(message_bytes)
        return DeliveryResult("accepted") if code == 250 else _reply(stage, code)
    except smtplib.SMTPResponseException as error:
        return _reply(stage, error.smtp_code)
    except (ssl.SSLError, smtplib.SMTPNotSupportedError):
        return DeliveryResult("uncertain", "data_unconfirmed") if stage == "data" else DeliveryResult("failed", "tls_or_auth")
    except (OSError, smtplib.SMTPException):
        if stage == "data":
            return DeliveryResult("uncertain", "data_unconfirmed")
        return DeliveryResult("retry", f"{stage}_unavailable")
    finally:
        if smtp is not None:
            try:
                smtp.close()
            except OSError:
                pass
