from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.auth import get_current_user
from app.core.rate_limit import rate_limit_auth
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
from app.services.auth import AuthService, get_auth_service

router = APIRouter(prefix="/api/auth", tags=["auth"])


# --- Session & Registration ---


@router.post(
    "/signup",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_auth("signup"))],
)
async def signup(
    payload: SignupRequest,
    svc: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthTokenResponse:
    """Create a new user account and return access and refresh tokens."""
    return await svc.signup_user(payload)


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    dependencies=[Depends(rate_limit_auth("login"))],
)
async def login(
    payload: LoginRequest,
    svc: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthTokenResponse:
    """Sign in with email and password and return access and refresh tokens."""
    return await svc.login_user(payload)


@router.post(
    "/refresh",
    response_model=AuthTokenResponse,
    dependencies=[Depends(rate_limit_auth("refresh"))],
)
async def refresh(
    payload: RefreshTokenRequest,
    svc: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthTokenResponse:
    """Exchange a valid refresh token for a rotated access/refresh token pair."""
    return await svc.refresh_session(payload)


@router.post(
    "/logout",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_auth("logout"))],
)
async def logout(
    payload: LogoutRequest,
    svc: Annotated[AuthService, Depends(get_auth_service)],
) -> MessageResponse:
    """Revoke the provided refresh token."""
    return await svc.logout_user(payload)


@router.post("/logout-all", response_model=MessageResponse)
async def logout_all(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[AuthService, Depends(get_auth_service)],
) -> MessageResponse:
    """Revoke every active refresh token owned by the authenticated user."""
    return await svc.logout_all_sessions(user)


@router.post(
    "/change-password",
    response_model=AuthTokenResponse,
    dependencies=[Depends(rate_limit_auth("change_password"))],
)
async def change_password(
    payload: ChangePasswordRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthTokenResponse:
    """Change the authenticated user's password and rotate all active sessions."""
    return await svc.change_password(user, payload)


# --- Password Recovery ---


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_auth("forgot_password"))],
)
async def forgot_password(
    payload: ForgotPasswordRequest,
    svc: Annotated[AuthService, Depends(get_auth_service)],
) -> MessageResponse:
    """Initiate a password reset email flow for an active account."""
    return await svc.forgot_password(payload)


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit_auth("reset_password"))],
)
async def reset_password(
    payload: ResetPasswordRequest,
    svc: Annotated[AuthService, Depends(get_auth_service)],
) -> MessageResponse:
    """Set a new password using a single-use password reset token."""
    return await svc.reset_password(payload)


# --- Profile ---


@router.get("/me", response_model=UserProfileResponse)
async def get_me(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[AuthService, Depends(get_auth_service)],
) -> UserProfileResponse:
    """Return the authenticated user's profile."""
    return await svc.get_current_user_profile(user)


@router.patch("/me", response_model=UserProfileResponse)
async def update_me(
    payload: UpdateProfileRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[AuthService, Depends(get_auth_service)],
) -> UserProfileResponse:
    """Update editable fields on the authenticated user's profile."""
    return await svc.update_current_user_profile(user, payload)
