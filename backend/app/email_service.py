from email.message import EmailMessage
import smtplib
import ssl

from app.config import settings


class EmailDeliveryError(Exception):
    """Sanitized SMTP failure with a conservative delivery-certainty signal."""

    def __init__(self, message: str, *, outcome: str = "not_sent") -> None:
        super().__init__(message)
        if outcome not in {"not_sent", "unknown"}:
            raise ValueError("Unsupported email delivery outcome")
        self.outcome = outcome


def send_email(recipient: str, subject: str, body: str) -> None:
    if not settings.smtp_host or not settings.smtp_from_email:
        raise EmailDeliveryError("SMTP delivery is not configured", outcome="not_sent")

    message = EmailMessage()
    message["From"] = settings.smtp_from_email
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)

    submission_started = False
    try:
        # Connection, TLS and authentication failures happen before the message
        # is submitted and are safe for the campaign worker's bounded retry.
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as client:
            client.ehlo()
            if settings.smtp_starttls:
                client.starttls(context=ssl.create_default_context())
                client.ehlo()
            if settings.smtp_username:
                client.login(settings.smtp_username, settings.smtp_password or "")

            # From this point a disconnect/timeout may happen after the remote
            # server accepted DATA but before the client received its response.
            submission_started = True
            try:
                refused = client.send_message(message)
            except smtplib.SMTPRecipientsRefused as exc:
                # The single configured recipient was rejected at RCPT TO;
                # no DATA payload was accepted by the server.
                raise EmailDeliveryError(
                    "SMTP recipient was explicitly refused",
                    outcome="not_sent",
                ) from exc
            if refused:
                raise EmailDeliveryError(
                    "SMTP recipient was explicitly refused",
                    outcome="not_sent",
                )
    except EmailDeliveryError:
        raise
    except (OSError, smtplib.SMTPException) as exc:
        raise EmailDeliveryError(
            "SMTP delivery outcome is uncertain" if submission_started else "SMTP delivery failed before submission",
            outcome="unknown" if submission_started else "not_sent",
        ) from exc
