from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.auth import get_current_user
from app.core.rate_limit import rate_limit_auth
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
from app.services import auth as auth_service
from app.services.auth import PasswordResetEmailSender, get_password_reset_email_sender

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post(
    "/signup",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_auth("signup"))],
)
async def signup(payload: SignupRequest) -> AuthTokenResponse:
    """Create a new user account and return access and refresh tokens."""
    return await auth_service.signup_user(payload)


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    dependencies=[Depends(rate_limit_auth("login"))],
)
async def login(payload: LoginRequest) -> AuthTokenResponse:
    """Sign in with email and password and return access and refresh tokens."""
    return await auth_service.login_user(payload)


@router.post(
    "/refresh",
    response_model=AuthTokenResponse,
    dependencies=[Depends(rate_limit_auth("refresh"))],
)
async def refresh(payload: RefreshTokenRequest) -> AuthTokenResponse:
    """Exchange a valid refresh token for a rotated access/refresh token pair."""
    return await auth_service.refresh_session(payload)


@router.post("/logout", response_model=MessageResponse)
async def logout(payload: LogoutRequest) -> MessageResponse:
    """Revoke the provided refresh token."""
    return await auth_service.logout_user(payload)


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_auth("forgot_password"))],
)
async def forgot_password(
    payload: ForgotPasswordRequest,
    email_sender: Annotated[PasswordResetEmailSender, Depends(get_password_reset_email_sender)],
) -> MessageResponse:
    """Initiate a password reset email flow for an active account."""
    return await auth_service.forgot_password(payload, email_sender=email_sender)


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_auth("reset_password"))],
)
async def reset_password(payload: ResetPasswordRequest) -> MessageResponse:
    """Set a new password using a single-use password reset token."""
    return await auth_service.reset_password(payload)


@router.get("/me", response_model=UserProfileResponse)
async def get_me(
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> UserProfileResponse:
    """Return the authenticated user's profile."""
    return await auth_service.get_current_user_profile(user)


@router.patch("/me", response_model=UserProfileResponse)
async def patch_me(
    payload: UpdateProfileRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> UserProfileResponse:
    """Update editable fields on the authenticated user's profile."""
    return await auth_service.update_current_user_profile(user, payload)
