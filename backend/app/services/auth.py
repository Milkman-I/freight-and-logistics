import asyncio
import logging
import smtplib
import ssl
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from uuid import uuid4

from fastapi import status

from app.config import Settings, get_settings
from app.core.auth import get_user_profile
from app.core.errors import DueAPIError
from app.core.rate_limit import enforce_email_rate_limit
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    create_access_token,
    generate_opaque_token,
    hash_opaque_token,
    hash_password,
    verify_password,
)
from app.db.auth_tokens import (
    consume_password_reset_and_set_password,
    create_password_reset_token,
    create_refresh_token,
    get_refresh_token_by_hash,
    get_valid_password_reset_token_by_hash,
    revoke_refresh_family,
    revoke_refresh_token_by_hash,
    rotate_refresh_token,
)
from app.db.models import Profile
from app.db.profiles import (
    create_profile,
    get_profile,
    get_profile_by_canonical_email,
    update_profile,
)
from app.schemas.auth import (
    AuthTokenResponse,
    CurrentUser,
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    RefreshTokenRequest,
    ResetPasswordRequest,
    SignupRequest,
    UpdateProfileRequest,
    UserProfileResponse,
)
from app.utils.validation import canonicalize_email, validate_country_code

logger = logging.getLogger(__name__)

PasswordResetEmailSender = Callable[[str, str, Settings], Awaitable[None]]

_LOCKED_POST_ONBOARDING_FIELDS = ("account_type", "country", "category")


def _as_utc(value: datetime) -> datetime:
    """Normalize naive or aware timestamps to timezone-aware UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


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


async def default_send_password_reset_email(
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
    return default_send_password_reset_email


async def _issue_new_session(profile: Profile, settings: Settings) -> AuthTokenResponse:
    """Mint a new access JWT + fresh refresh token family for the given active profile."""
    access_token, expires_in = create_access_token(profile.id, profile.email, settings)
    raw_refresh, refresh_hash = generate_opaque_token()
    expires_at = datetime.now(UTC) + timedelta(days=settings.jwt_refresh_token_ttl_days)
    await create_refresh_token(
        user_id=profile.id,
        token_hash=refresh_hash,
        family_id=uuid4(),
        expires_at=expires_at,
    )
    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=expires_in,
        user=UserProfileResponse.model_validate(profile),
    )


async def signup_user(payload: SignupRequest) -> AuthTokenResponse:
    """Register a new active user with Argon2id password hash and issue session tokens."""
    settings = get_settings()
    raw_email = payload.email.strip()
    canonical = canonicalize_email(raw_email)

    existing = await get_profile_by_canonical_email(canonical)
    if existing is not None:
        raise DueAPIError(
            status.HTTP_409_CONFLICT,
            "email_already_registered",
            "An account with this email already exists.",
        )

    password_hash = await asyncio.to_thread(hash_password, payload.password)
    try:
        profile = await create_profile(
            email=raw_email,
            canonical_email=canonical,
            password_hash=password_hash,
            full_name=payload.full_name.strip(),
            must_reset_password=False,
            app_fee_bps=settings.default_app_fee_bps,
            app_fee_amount=settings.default_app_fee_amount,
        )
    except DueAPIError as exc:
        if exc.code == "db_conflict":
            raise DueAPIError(
                status.HTTP_409_CONFLICT,
                "email_already_registered",
                "An account with this email already exists.",
            ) from exc
        raise

    return await _issue_new_session(profile, settings)


async def login_user(payload: LoginRequest) -> AuthTokenResponse:
    """Authenticate an existing user by email and Argon2id password."""
    settings = get_settings()
    canonical = canonicalize_email(payload.email)
    enforce_email_rate_limit("login", canonical, settings)

    profile = await get_profile_by_canonical_email(canonical)
    if profile is None:
        await asyncio.to_thread(verify_password, payload.password, DUMMY_PASSWORD_HASH)
        raise DueAPIError(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_credentials",
            "Invalid email or password.",
        )

    if profile.status != "active":
        raise DueAPIError(
            status.HTTP_403_FORBIDDEN,
            "account_blocked",
            "Your account has been suspended. Please contact support.",
        )

    if profile.password_hash is None or profile.must_reset_password:
        raise DueAPIError(
            status.HTTP_403_FORBIDDEN,
            "password_reset_required",
            "Please reset your password to activate your account.",
        )

    if not await asyncio.to_thread(verify_password, payload.password, profile.password_hash):
        raise DueAPIError(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_credentials",
            "Invalid email or password.",
        )

    return await _issue_new_session(profile, settings)


async def refresh_session(payload: RefreshTokenRequest) -> AuthTokenResponse:
    """Rotate a valid refresh token, revoking its entire family on reuse detection."""
    settings = get_settings()
    token_hash = hash_opaque_token(payload.refresh_token)
    token = await get_refresh_token_by_hash(token_hash)

    if token is None:
        raise DueAPIError(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_refresh_token",
            "Invalid or expired refresh token.",
        )

    if token.revoked_at is not None:
        await revoke_refresh_family(token.family_id)
        raise DueAPIError(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_refresh_token",
            "Invalid or expired refresh token.",
        )

    if _as_utc(token.expires_at) <= datetime.now(UTC):
        raise DueAPIError(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_refresh_token",
            "Invalid or expired refresh token.",
        )

    profile = await get_profile(token.user_id)
    if profile is None:
        raise DueAPIError(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_refresh_token",
            "Invalid or expired refresh token.",
        )

    if profile.status != "active":
        raise DueAPIError(
            status.HTTP_403_FORBIDDEN,
            "account_blocked",
            "Your account has been suspended. Please contact support.",
        )

    if profile.password_hash is None or profile.must_reset_password:
        raise DueAPIError(
            status.HTTP_403_FORBIDDEN,
            "password_reset_required",
            "Please reset your password to activate your account.",
        )

    access_token, expires_in = create_access_token(profile.id, profile.email, settings)
    new_raw_refresh, new_refresh_hash = generate_opaque_token()
    new_expires_at = datetime.now(UTC) + timedelta(days=settings.jwt_refresh_token_ttl_days)

    try:
        await rotate_refresh_token(
            token.id,
            user_id=profile.id,
            family_id=token.family_id,
            new_token_hash=new_refresh_hash,
            expires_at=new_expires_at,
        )
    except ValueError as exc:
        await revoke_refresh_family(token.family_id)
        raise DueAPIError(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_refresh_token",
            "Invalid or expired refresh token.",
        ) from exc

    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=new_raw_refresh,
        expires_in=expires_in,
        user=UserProfileResponse.model_validate(profile),
    )


async def logout_user(payload: LogoutRequest) -> MessageResponse:
    """Revoke the supplied refresh token idempotently."""
    await revoke_refresh_token_by_hash(hash_opaque_token(payload.refresh_token))
    return MessageResponse(message="Signed out.")


async def forgot_password(
    payload: ForgotPasswordRequest,
    *,
    email_sender: PasswordResetEmailSender | None = None,
) -> MessageResponse:
    """Create and deliver a password reset link for an active account without enumerating users."""
    settings = get_settings()
    canonical = canonicalize_email(payload.email)
    enforce_email_rate_limit("forgot_password", canonical, settings)

    profile = await get_profile_by_canonical_email(canonical)
    if profile is not None and profile.status == "active":
        raw_token, token_hash = generate_opaque_token()
        expires_at = datetime.now(UTC) + timedelta(
            minutes=settings.password_reset_token_ttl_minutes
        )
        await create_password_reset_token(
            user_id=profile.id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        base_url = settings.frontend_base_url.rstrip("/")
        reset_url = f"{base_url}/reset-password?token={raw_token}"
        sender = email_sender or default_send_password_reset_email
        await sender(profile.email, reset_url, settings)

    return MessageResponse(
        message="If an account matches that email, a password reset link has been sent."
    )


async def reset_password(payload: ResetPasswordRequest) -> MessageResponse:
    """Consume a valid single-use reset token, set Argon2id password, and revoke sessions."""
    token_hash = hash_opaque_token(payload.token)
    existing = await get_valid_password_reset_token_by_hash(token_hash)
    if existing is None:
        raise DueAPIError(
            status.HTTP_400_BAD_REQUEST,
            "invalid_or_expired_reset_token",
            "Password reset link is invalid or has expired.",
        )
    new_hash = await asyncio.to_thread(hash_password, payload.new_password)
    profile = await consume_password_reset_and_set_password(
        token_hash,
        new_password_hash=new_hash,
    )
    if profile is None:
        raise DueAPIError(
            status.HTTP_400_BAD_REQUEST,
            "invalid_or_expired_reset_token",
            "Password reset link is invalid or has expired.",
        )
    return MessageResponse(message="Password updated successfully.")


async def get_current_user_profile(user: CurrentUser) -> UserProfileResponse:
    """Return the authenticated active user's public profile."""
    profile = await get_user_profile(user.id)
    return UserProfileResponse.model_validate(profile)


async def update_current_user_profile(
    user: CurrentUser,
    payload: UpdateProfileRequest,
) -> UserProfileResponse:
    """Update profile fields for the authenticated user, enforcing post-onboarding field locks."""
    profile = await get_user_profile(user.id)

    if profile.due_account_id is not None and any(
        getattr(payload, field) is not None for field in _LOCKED_POST_ONBOARDING_FIELDS
    ):
        raise DueAPIError(
            status.HTTP_403_FORBIDDEN,
            "onboarding_profile_locked",
            "Account type, country, and category cannot be changed after onboarding has started.",
        )

    updates: dict[str, object] = {}
    if payload.full_name is not None:
        updates["full_name"] = payload.full_name.strip()
    if payload.account_type is not None:
        updates["account_type"] = payload.account_type
    if payload.country is not None:
        updates["country"] = validate_country_code(payload.country)
    if payload.category is not None:
        updates["category"] = payload.category.strip()

    if updates:
        updated = await update_profile(profile.id, **updates)
        if updated is None:
            raise DueAPIError(
                status.HTTP_404_NOT_FOUND,
                "profile_not_found",
                "User profile does not exist.",
            )
        profile = updated

    return UserProfileResponse.model_validate(profile)
