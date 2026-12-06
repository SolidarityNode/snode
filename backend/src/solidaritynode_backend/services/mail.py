"""Sign-in emails (ADR 0023): the texts, and sending them through SMTP.

One email holds both a sign-in **link** and a 6-digit **code**; a welcome email is the same with
a greeting for a new user. Texts exist in English and Greek (terms from docs/i18n/glossary.md).
Development and the test stacks send to the local catcher Mailpit; the test suite replaces the
mailer with an :class:`Outbox`.
"""

from __future__ import annotations

import logging
import smtplib
import ssl
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import formataddr, parseaddr
from typing import Annotated, Literal, Protocol

from fastapi import Depends

from solidaritynode_backend.config import Settings, get_settings

__all__ = [
    "Mail",
    "Mailer",
    "Outbox",
    "SmtpMailer",
    "get_mailer",
    "sign_in_mail",
]

_log = logging.getLogger(__name__)

Lang = Literal["en", "el"]


@dataclass(frozen=True, slots=True)
class Mail:
    """One plain-text email."""

    to: str
    subject: str
    body: str


class Mailer(Protocol):
    """Send an email (the caller does not wait for delivery)."""

    def send(self, mail: Mail) -> None:
        """Send ``mail``; failures are logged, never raised to the user."""
        ...


class SmtpMailer:
    """Send through the SMTP server of the settings."""

    def __init__(self, settings: Settings) -> None:
        """Use the SMTP settings (host, port, security, user, password, sender)."""
        self._settings = settings

    def send(self, mail: Mail) -> None:
        """Send ``mail``; log (without the body, which holds a sign-in code) on failure."""
        s = self._settings
        message = EmailMessage()
        name, address = parseaddr(s.mail_from)
        message["From"] = formataddr((name, address)) if address else s.mail_from
        message["To"] = mail.to
        message["Subject"] = mail.subject
        message.set_content(mail.body)
        try:
            if s.smtp_security == "tls":
                client: smtplib.SMTP = smtplib.SMTP_SSL(
                    s.smtp_host, s.smtp_port, timeout=20, context=ssl.create_default_context()
                )
            else:
                client = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20)
            with client:
                if s.smtp_security == "starttls":
                    client.starttls(context=ssl.create_default_context())
                if s.smtp_user:
                    client.login(s.smtp_user, s.smtp_password.get_secret_value())
                client.send_message(message)
        except (OSError, smtplib.SMTPException) as exc:
            # Never log the address or the body: the body holds a sign-in code.
            _log.error(
                "sign-in email not sent: %s (%s); check the SMTP settings, or give the user a "
                "link with `make login-link`",
                type(exc).__name__,
                exc,
            )


@dataclass
class Outbox:
    """Keep emails in memory instead of sending them (tests)."""

    sent: list[Mail] = field(default_factory=list)

    def send(self, mail: Mail) -> None:
        """Keep ``mail``."""
        self.sent.append(mail)

    def last_to(self, address: str) -> Mail:
        """Return the latest email to ``address``."""
        for mail in reversed(self.sent):
            if mail.to == address:
                return mail
        raise LookupError(f"no email to {address}")


def get_mailer(settings: Annotated[Settings, Depends(get_settings)]) -> Mailer:
    """FastAPI dependency: the mailer of the settings."""
    return SmtpMailer(settings)


_TEXTS: dict[Lang, dict[str, str]] = {
    "en": {
        "subject": "Sign in to SN Kintsugi",
        "subject_welcome": "Welcome to SN Kintsugi",
        "greeting": "Hello {name},",
        "welcome": "An administrator has added you to SN Kintsugi ({url}). "
        "There is no password: you sign in with a link or a code sent to this address.",
        "link": "To sign in, open this link and press Sign in:",
        "code": "Or type this code on the sign-in page:",
        "expiry": "The link and the code work once and expire in {minutes} minutes. If you "
        "ask again, only the newest email works.",
        "ignore": "If you did not ask to sign in, ignore this email; nobody can sign in "
        "without it.",
    },
    "el": {
        "subject": "Σύνδεση στο SN Kintsugi",
        "subject_welcome": "Καλώς ήρθατε στο SN Kintsugi",
        "greeting": "Γεια σας {name},",
        "welcome": "Ένας διαχειριστής σάς πρόσθεσε στο SN Kintsugi ({url}). "
        "Δεν υπάρχει κωδικός πρόσβασης: συνδέεστε με σύνδεσμο ή κωδικό που στέλνεται σε "
        "αυτό το e-mail.",
        "link": "Για να συνδεθείτε, ανοίξτε αυτόν τον σύνδεσμο και πατήστε «Σύνδεση»:",
        "code": "Ή πληκτρολογήστε αυτόν τον κωδικό στη σελίδα σύνδεσης:",
        "expiry": "Ο σύνδεσμος και ο κωδικός ισχύουν μία φορά και λήγουν σε {minutes} λεπτά. "
        "Αν ζητήσετε ξανά, ισχύει μόνο το νεότερο e-mail.",
        "ignore": "Αν δεν ζητήσατε σύνδεση, αγνοήστε αυτό το e-mail· κανείς δεν μπορεί να "
        "συνδεθεί χωρίς αυτό.",
    },
}


def sign_in_mail(
    *,
    to: str,
    name: str,
    link: str,
    code: str,
    minutes: int,
    language: str | None,
    welcome: bool,
    public_url: str,
) -> Mail:
    """Return the sign-in (or welcome) email with ``link`` and ``code`` (ADR 0023).

    Args:
        to: Recipient address.
        name: The user's name, used in the greeting.
        link: The sign-in link (opens a page with a Sign in button).
        code: The 6-digit code.
        minutes: Validity of the link and the code.
        language: ``en`` or ``el``; anything else gives English.
        welcome: A welcome email for a new user.
        public_url: Address of the web interface, named in the welcome text.
    """
    texts = _TEXTS["el" if language == "el" else "en"]
    parts = [texts["greeting"].format(name=name), ""]
    if welcome:
        parts += [texts["welcome"].format(url=public_url), ""]
    parts += [
        texts["link"],
        link,
        "",
        texts["code"],
        f"    {code}",
        "",
        texts["expiry"].format(minutes=minutes),
        "",
        texts["ignore"],
    ]
    subject = texts["subject_welcome" if welcome else "subject"]
    return Mail(to=to, subject=subject, body="\n".join(parts) + "\n")
