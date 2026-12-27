import asyncio
import logging
import smtplib
import ssl
from collections.abc import Awaitable, Callable
from email.message import EmailMessage

from app.config import Settings

logger = logging.getLogger(__name__)

PasswordResetEmailSender = Callable[[str, str, Settings], Awaitable[None]]


def _send_smtp_password_reset(to_email: str, reset_url: str, settings: Settings) -> None:
    """Send a password reset email synchronously via stdlib smtplib."""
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
    with smtplib.SMTP(settings.smtp_host.strip(), settings.smtp_port, timeout=15) as server:
        if settings.smtp_use_tls:
            server.starttls(context=ssl.create_default_context())
        if settings.smtp_username.strip():
            server.login(settings.smtp_username, settings.smtp_password)
        server.send_message(msg)


async def send_password_reset_email(
    to_email: str,
    reset_url: str,
    settings: Settings,
) -> None:
    """Deliver password reset URL via SMTP when configured, else log in non-live mode."""
    if settings.smtp_host.strip():
        try:
            await asyncio.to_thread(_send_smtp_password_reset, to_email, reset_url, settings)
        except (smtplib.SMTPException, OSError) as exc:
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


def get_password_reset_email_sender() -> PasswordResetEmailSender:
    """FastAPI dependency provider for the password reset email sender callable."""
    return send_password_reset_email
