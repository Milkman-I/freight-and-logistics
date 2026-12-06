from typing import Annotated, Any

import httpx
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from supabase_auth.errors import AuthError

from app.clients.supabase import get_supabase_client

_bearer = HTTPBearer(auto_error=False)


class CurrentUser(BaseModel):
    """Authenticated Supabase user extracted from a verified Bearer JWT."""

    id: str
    email: str = ""


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> CurrentUser:
    """Validate the Bearer JWT against Supabase Auth and return the current user."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "missing_bearer_token",
                "message": "Authorization bearer token required.",
            },
        )

    try:
        response = await get_supabase_client().get_user_from_token(credentials.credentials)
    except (AuthError, httpx.HTTPError, RuntimeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "invalid_token", "message": "Invalid or expired session token."},
        ) from exc

    user = getattr(response, "user", None)
    if user is None or not getattr(user, "id", None):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "invalid_token", "message": "Invalid or expired session token."},
        )

    return CurrentUser(id=str(user.id), email=getattr(user, "email", None) or "")


async def get_optional_due_account_id(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> str | None:
    """Best-effort lookup of the authenticated user's Due account ID, or None."""
    if credentials is None or not credentials.credentials:
        return None
    try:
        user = await get_current_user(credentials)
        profile = await get_user_profile(user.id)
        return profile.get("due_account_id")
    except HTTPException:
        return None


async def get_user_profile(user_id: str) -> dict[str, Any]:
    """Fetch the user's row from public.profiles."""
    profile = await get_supabase_client().fetch_one("profiles", {"id": user_id})
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "profile_not_found", "message": "User profile does not exist."},
        )
    return profile


async def require_due_account(user: CurrentUser) -> tuple[dict[str, Any], str]:
    """Ensure the user has an initialized Due account ID and return (profile, due_account_id)."""
    profile = await get_user_profile(user.id)
    due_account_id = profile.get("due_account_id")
    if not due_account_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "onboarding_not_started",
                "message": "Complete onboarding account setup before calling this endpoint.",
            },
        )
    return profile, str(due_account_id)


async def require_verified_user(user: CurrentUser) -> tuple[dict[str, Any], str]:
    """Ensure the user has both approved KYC/KYB and accepted Terms of Service."""
    profile, due_account_id = await require_due_account(user)
    if profile.get("kyc_status") != "approved":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "kyc_not_approved",
                "message": "Identity verification is not approved yet.",
            },
        )
    if profile.get("tos_status") != "accepted":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "tos_not_accepted",
                "message": "Terms of Service must be accepted first.",
            },
        )
    return profile, due_account_id
