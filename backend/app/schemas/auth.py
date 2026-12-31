import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.enums import AccountType, KycStatus, TosStatus, UserStatus
from app.utils.validation import canonicalize_email

# --- Validation ---

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_email(value: str) -> str:
    cleaned = value.strip()
    if not cleaned or len(cleaned) > 320 or not _EMAIL_RE.match(cleaned):
        raise ValueError("Invalid email address.")
    if not canonicalize_email(cleaned).split("@", 1)[0]:
        raise ValueError("Invalid email address.")
    return cleaned


# --- Identity ---


class CurrentUser(BaseModel):
    """Authenticated user extracted from a verified local Bearer JWT."""

    id: UUID
    email: str = ""


# --- Request Schemas ---


class SignupRequest(BaseModel):
    """Payload for POST /api/auth/signup."""

    email: str
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=200)

    @field_validator("email")
    @classmethod
    def _validate_email_field(cls, value: str) -> str:
        return _validate_email(value)


class LoginRequest(BaseModel):
    """Payload for POST /api/auth/login."""

    email: str
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _validate_email_field(cls, value: str) -> str:
        return _validate_email(value)


class RefreshTokenRequest(BaseModel):
    """Payload for POST /api/auth/refresh."""

    refresh_token: str = Field(min_length=10)


class LogoutRequest(BaseModel):
    """Payload for POST /api/auth/logout."""

    refresh_token: str = Field(min_length=10)


class ForgotPasswordRequest(BaseModel):
    """Payload for POST /api/auth/forgot-password."""

    email: str

    @field_validator("email")
    @classmethod
    def _validate_email_field(cls, value: str) -> str:
        return _validate_email(value)


class ResetPasswordRequest(BaseModel):
    """Payload for POST /api/auth/reset-password."""

    token: str = Field(min_length=10)
    new_password: str = Field(min_length=8, max_length=128)


class ChangePasswordRequest(BaseModel):
    """Payload for POST /api/auth/change-password."""

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class UpdateProfileRequest(BaseModel):
    """Payload for PATCH /api/auth/me."""

    full_name: str | None = Field(default=None, max_length=200)
    account_type: AccountType | None = None
    country: str | None = Field(default=None, min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$")
    category: str | None = Field(default=None, min_length=1, max_length=100)

    @field_validator("category")
    @classmethod
    def _validate_category(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Category must not be blank.")
        return cleaned


# --- Response Schemas ---


class UserProfileResponse(BaseModel):
    """Public profile representation returned by auth endpoints (never exposes password_hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    full_name: str
    account_type: AccountType | None
    country: str | None
    category: str | None
    due_account_id: str | None
    kyc_status: KycStatus
    tos_status: TosStatus
    status: UserStatus
    must_reset_password: bool
    app_fee_bps: int
    created_at: datetime
    updated_at: datetime


class AuthTokenResponse(BaseModel):
    """Token bundle and user profile returned by signup, login, and refresh."""

    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105
    expires_in: int
    user: UserProfileResponse


class MessageResponse(BaseModel):
    """Simple status message response."""

    message: str
