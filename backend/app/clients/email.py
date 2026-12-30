import logging
import ssl
from email.message import EmailMessage

import aiosmtplib

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


class EmailClient:
    """Async SMTP email client for transactional account emails."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    @staticmethod
    def _build_password_reset_message(
        to_email: str,
        reset_url: str,
        settings: Settings,
    ) -> EmailMessage:
        """Build the plaintext password reset email message."""
        msg = EmailMessage()
        msg["Subject"] = "Reset your Freight & Logistics password"
        msg["From"] = settings.smtp_from_email
        msg["To"] = to_email
        msg.set_content(
            "You requested a password reset for your Freight & Logistics account.\n\n"
            f"Open the following link to set a new password:\n{reset_url}\n\n"
            f"This link expires in {settings.password_reset_token_ttl_minutes} minutes.\n"
            "If you did not request this, you can safely ignore this email.\n"
        )
        return msg

    async def send_password_reset(self, to_email: str, reset_url: str) -> None:
        """Deliver password reset URL via async SMTP when configured, else log in non-live mode."""
        settings = self._settings
        if settings.smtp_host.strip():
            msg = self._build_password_reset_message(to_email, reset_url, settings)
            username = settings.smtp_username.strip() or None
            password = settings.smtp_password if username else None
            use_implicit_tls = settings.smtp_use_tls and settings.smtp_port == 465
            try:
                await aiosmtplib.send(
                    msg,
                    hostname=settings.smtp_host.strip(),
                    port=settings.smtp_port,
                    username=username,
                    password=password,
                    use_tls=use_implicit_tls,
                    start_tls=settings.smtp_use_tls and not use_implicit_tls,
                    tls_context=ssl.create_default_context(),
                    timeout=settings.smtp_timeout_seconds,
                )
            except (aiosmtplib.SMTPException, OSError) as exc:
                logger.error(
                    "Failed to deliver password reset email via SMTP (%s).",
                    type(exc).__name__,
                )
            return
        if not settings.is_live:
            logger.info("Password reset link for %s: %s", to_email, reset_url)
        else:
            logger.warning(
                "SMTP_HOST is not configured in live mode; password reset email was not sent."
            )


def get_email_client() -> EmailClient:
    """FastAPI dependency provider for EmailClient."""
    return EmailClient()
