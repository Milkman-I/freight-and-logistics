import asyncio
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import uuid4

from fastapi import Depends

from app.clients.email import EmailClient, get_email_client
from app.config import Settings, get_settings
from app.core.auth import get_user_profile
from app.core.enums import UserStatus
from app.core.errors import (
    AuthenticationError,
    ConflictError,
    InvalidInputError,
    NotFoundError,
    PermissionDeniedError,
)
from app.core.rate_limit import enforce_email_rate_limit
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    get_dummy_password_hash,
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
    invalidate_user_password_reset_tokens,
    revoke_all_user_refresh_tokens,
    revoke_refresh_family,
    revoke_refresh_token_by_hash,
    rotate_refresh_token,
    update_password_and_revoke_sessions,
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
    ChangePasswordRequest,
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
from app.utils.datetime import ensure_utc
from app.utils.validation import canonicalize_email, validate_country_code

_LOCKED_POST_ONBOARDING_FIELDS = ("account_type", "country", "category")


class AuthService:
    """User registration, login, session rotation, password reset, and profile updates."""

    def __init__(
        self,
        settings: Settings | None = None,
        email_client: EmailClient | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._email = email_client or get_email_client()

    # --- Helpers ---

    @staticmethod
    def _require_active_unlocked_profile(profile: Profile) -> str:
        """Enforce active account status and completed password reset, returning password_hash."""
        if profile.status != UserStatus.ACTIVE:
            raise PermissionDeniedError(
                "account_blocked",
                "Your account has been suspended. Please contact support.",
            )
        if profile.password_hash is None or profile.must_reset_password:
            raise PermissionDeniedError(
                "password_reset_required",
                "Please reset your password to activate your account.",
            )
        return profile.password_hash

    async def _issue_new_session(self, profile: Profile) -> AuthTokenResponse:
        """Mint a new access JWT + fresh refresh token family for the given active profile."""
        access_token, expires_in = create_access_token(profile.id, profile.email, self._settings)
        raw_refresh, refresh_hash = generate_opaque_token()
        expires_at = datetime.now(UTC) + timedelta(days=self._settings.jwt_refresh_token_ttl_days)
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

    # --- Authentication & Sessions ---

    async def signup_user(self, payload: SignupRequest) -> AuthTokenResponse:
        """Register a new active user with Argon2id password hash and issue session tokens."""
        raw_email = payload.email.strip()
        canonical = canonicalize_email(raw_email)

        existing = await get_profile_by_canonical_email(canonical)
        if existing is not None:
            raise ConflictError(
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
                app_fee_bps=self._settings.default_app_fee_bps,
            )
        except ConflictError as exc:
            raise ConflictError(
                "email_already_registered",
                "An account with this email already exists.",
            ) from exc

        return await self._issue_new_session(profile)

    async def login_user(self, payload: LoginRequest) -> AuthTokenResponse:
        """Authenticate an existing user by email and Argon2id password without enumeration."""
        canonical = canonicalize_email(payload.email)
        enforce_email_rate_limit("login", canonical, self._settings)

        profile = await get_profile_by_canonical_email(canonical)
        if profile is None:
            dummy_hash = await asyncio.to_thread(get_dummy_password_hash)
            await asyncio.to_thread(verify_password, payload.password, dummy_hash)
            raise AuthenticationError(
                "invalid_credentials",
                "Invalid email or password.",
            )

        # Migrated accounts without a password hash yet: keep constant-time check before 403/401.
        if profile.password_hash is None:
            dummy_hash = await asyncio.to_thread(get_dummy_password_hash)
            await asyncio.to_thread(verify_password, payload.password, dummy_hash)
            if profile.status != UserStatus.ACTIVE:
                raise AuthenticationError(
                    "invalid_credentials",
                    "Invalid email or password.",
                )
            raise PermissionDeniedError(
                "password_reset_required",
                "Please reset your password to activate your account.",
            )

        # Always verify password BEFORE revealing account status (blocked / reset required).
        if not await asyncio.to_thread(verify_password, payload.password, profile.password_hash):
            raise AuthenticationError(
                "invalid_credentials",
                "Invalid email or password.",
            )

        self._require_active_unlocked_profile(profile)
        return await self._issue_new_session(profile)

    async def refresh_session(self, payload: RefreshTokenRequest) -> AuthTokenResponse:
        """Rotate a valid refresh token, revoking its entire family on reuse detection."""
        token_hash = hash_opaque_token(payload.refresh_token)
        token = await get_refresh_token_by_hash(token_hash)

        if token is None:
            raise AuthenticationError(
                "invalid_refresh_token",
                "Invalid or expired refresh token.",
            )

        if token.revoked_at is not None:
            await revoke_refresh_family(token.family_id)
            raise AuthenticationError(
                "invalid_refresh_token",
                "Invalid or expired refresh token.",
            )

        if ensure_utc(token.expires_at) <= datetime.now(UTC):
            raise AuthenticationError(
                "invalid_refresh_token",
                "Invalid or expired refresh token.",
            )

        profile = await get_profile(token.user_id)
        if profile is None:
            raise AuthenticationError(
                "invalid_refresh_token",
                "Invalid or expired refresh token.",
            )

        self._require_active_unlocked_profile(profile)

        access_token, expires_in = create_access_token(profile.id, profile.email, self._settings)
        new_raw_refresh, new_refresh_hash = generate_opaque_token()
        new_expires_at = datetime.now(UTC) + timedelta(
            days=self._settings.jwt_refresh_token_ttl_days
        )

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
            raise AuthenticationError(
                "invalid_refresh_token",
                "Invalid or expired refresh token.",
            ) from exc

        return AuthTokenResponse(
            access_token=access_token,
            refresh_token=new_raw_refresh,
            expires_in=expires_in,
            user=UserProfileResponse.model_validate(profile),
        )

    @staticmethod
    async def logout_user(payload: LogoutRequest) -> MessageResponse:
        """Revoke the supplied refresh token idempotently."""
        await revoke_refresh_token_by_hash(hash_opaque_token(payload.refresh_token))
        return MessageResponse(message="Signed out.")

    @staticmethod
    async def logout_all_sessions(user: CurrentUser) -> MessageResponse:
        """Revoke every active refresh token owned by the authenticated user."""
        await get_user_profile(user.id)
        await revoke_all_user_refresh_tokens(user.id)
        return MessageResponse(message="Signed out from all sessions.")

    async def change_password(
        self,
        user: CurrentUser,
        payload: ChangePasswordRequest,
    ) -> AuthTokenResponse:
        """Verify current password, update Argon2id hash, revoke old sessions, and issue new one."""
        profile = await get_user_profile(user.id)
        password_hash = self._require_active_unlocked_profile(profile)
        if not await asyncio.to_thread(verify_password, payload.current_password, password_hash):
            raise AuthenticationError(
                "invalid_credentials",
                "Current password is incorrect.",
            )
        new_hash = await asyncio.to_thread(hash_password, payload.new_password)
        updated = await update_password_and_revoke_sessions(
            profile.id,
            new_password_hash=new_hash,
        )
        if updated is None:
            raise NotFoundError("profile_not_found", "User profile does not exist.")
        return await self._issue_new_session(updated)

    async def forgot_password(self, payload: ForgotPasswordRequest) -> MessageResponse:
        """Create and deliver a password reset link without enumerating users."""
        canonical = canonicalize_email(payload.email)
        enforce_email_rate_limit("forgot_password", canonical, self._settings)

        profile = await get_profile_by_canonical_email(canonical)
        if profile is not None and profile.status == UserStatus.ACTIVE:
            await invalidate_user_password_reset_tokens(profile.id)
            raw_token, token_hash = generate_opaque_token()
            expires_at = datetime.now(UTC) + timedelta(
                minutes=self._settings.password_reset_token_ttl_minutes
            )
            await create_password_reset_token(
                user_id=profile.id,
                token_hash=token_hash,
                expires_at=expires_at,
            )
            base_url = self._settings.frontend_base_url.rstrip("/")
            reset_url = f"{base_url}/reset-password?token={raw_token}"
            await self._email.send_password_reset(profile.email, reset_url)

        return MessageResponse(
            message="If an account matches that email, a password reset link has been sent."
        )

    @staticmethod
    async def reset_password(payload: ResetPasswordRequest) -> MessageResponse:
        """Consume a valid single-use reset token, set Argon2id password, and revoke sessions."""
        token_hash = hash_opaque_token(payload.token)
        existing = await get_valid_password_reset_token_by_hash(token_hash)
        if existing is None:
            raise InvalidInputError(
                "invalid_or_expired_reset_token",
                "Password reset link is invalid or has expired.",
                status_code=400,
            )
        new_hash = await asyncio.to_thread(hash_password, payload.new_password)
        profile = await consume_password_reset_and_set_password(
            token_hash,
            new_password_hash=new_hash,
        )
        if profile is None:
            raise InvalidInputError(
                "invalid_or_expired_reset_token",
                "Password reset link is invalid or has expired.",
                status_code=400,
            )
        return MessageResponse(message="Password updated successfully.")

    # --- Profile ---

    @staticmethod
    async def get_current_user_profile(user: CurrentUser) -> UserProfileResponse:
        """Return the authenticated active user's public profile."""
        profile = await get_user_profile(user.id)
        return UserProfileResponse.model_validate(profile)

    @staticmethod
    async def update_current_user_profile(
        user: CurrentUser,
        payload: UpdateProfileRequest,
    ) -> UserProfileResponse:
        """Update profile fields for the authenticated user, enforcing post-onboarding locks."""
        profile = await get_user_profile(user.id)

        if profile.due_account_id is not None and any(
            getattr(payload, field) is not None for field in _LOCKED_POST_ONBOARDING_FIELDS
        ):
            raise PermissionDeniedError(
                "onboarding_profile_locked",
                "Account type, country, and category cannot be changed "
                "after onboarding has started.",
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
                raise NotFoundError(
                    "profile_not_found",
                    "User profile does not exist.",
                )
            profile = updated

        return UserProfileResponse.model_validate(profile)


def get_auth_service(
    email_client: Annotated[EmailClient, Depends(get_email_client)],
) -> AuthService:
    """FastAPI dependency provider for AuthService."""
    return AuthService(email_client=email_client)
