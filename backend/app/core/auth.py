import hmac
from typing import Annotated, Any

import httpx
from fastapi import Depends, Header, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase_auth.errors import AuthError

from app.clients.due import DueClient, get_due_client
from app.clients.supabase import get_supabase_client
from app.config import get_settings
from app.core.errors import DueAPIError
from app.db.profiles import get_profile, update_profile
from app.schemas.auth import CurrentUser
from app.utils.due_mappers import extract_account_updates

_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> CurrentUser:
    """Validate the Bearer JWT against Supabase Auth and return the current user."""
    if credentials is None or not credentials.credentials:
        raise DueAPIError(
            status.HTTP_401_UNAUTHORIZED,
            "missing_bearer_token",
            "Authorization bearer token required.",
        )

    try:
        response = await get_supabase_client().get_user_from_token(credentials.credentials)
    except (AuthError, ValueError) as exc:
        raise DueAPIError(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_token",
            "Invalid or expired session token.",
        ) from exc
    except (httpx.HTTPError, RuntimeError) as exc:
        raise DueAPIError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "auth_service_unavailable",
            "Authentication service is temporarily unavailable.",
        ) from exc

    user = getattr(response, "user", None)
    if user is None or not getattr(user, "id", None):
        raise DueAPIError(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_token",
            "Invalid or expired session token.",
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
    except DueAPIError as exc:
        if exc.status_code in (
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
        ):
            return None
        raise


async def get_user_profile(user_id: str) -> dict[str, Any]:
    """Fetch the user's row from public.profiles and enforce active account status."""
    profile = await get_profile(user_id)
    if not profile:
        raise DueAPIError(
            status.HTTP_404_NOT_FOUND,
            "profile_not_found",
            "User profile does not exist.",
        )
    if profile.get("status") in {"blocked", "deactivated"}:
        raise DueAPIError(
            status.HTTP_403_FORBIDDEN,
            "account_blocked",
            "Your account has been suspended. Please contact support.",
        )
    return profile


async def require_due_account(user: CurrentUser) -> tuple[dict[str, Any], str]:
    """Ensure the user has an initialized Due account ID and return (profile, due_account_id)."""
    profile = await get_user_profile(user.id)
    due_account_id = profile.get("due_account_id")
    if not due_account_id:
        raise DueAPIError(
            status.HTTP_409_CONFLICT,
            "onboarding_not_started",
            "Complete onboarding account setup before calling this endpoint.",
        )
    return profile, str(due_account_id)


async def sync_profile_from_due(
    user_id: str, due_account_id: str, *, due: DueClient | None = None
) -> dict[str, Any]:
    """Fetch latest account state from Due and persist KYC/ToS/status updates into profiles."""
    account = await (due or get_due_client()).get(f"/v1/accounts/{due_account_id}")
    updates = extract_account_updates(account)
    if updates:
        updated = await update_profile(user_id, updates)
        if updated:
            return updated[0]
    return await get_user_profile(user_id)


async def require_verified_user(user: CurrentUser) -> tuple[dict[str, Any], str]:
    """Ensure the user has approved KYC/KYB and accepted ToS, syncing from Due if blocked."""
    profile, due_account_id = await require_due_account(user)
    if profile.get("kyc_status") != "approved" or profile.get("tos_status") != "accepted":
        profile = await sync_profile_from_due(user.id, due_account_id)

    if profile.get("kyc_status") != "approved":
        raise DueAPIError(
            status.HTTP_403_FORBIDDEN,
            "kyc_not_approved",
            "Identity verification is not approved yet.",
        )
    if profile.get("tos_status") != "accepted":
        raise DueAPIError(
            status.HTTP_403_FORBIDDEN,
            "tos_not_accepted",
            "Terms of Service must be accepted first.",
        )
    return profile, due_account_id


async def require_admin(x_admin_key: Annotated[str, Header(alias="X-Admin-Key")] = "") -> str:
    """Authorize admin callers strictly via the X-Admin-Key header."""
    settings = get_settings()
    if not settings.admin_api_key.strip():
        raise DueAPIError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "admin_not_configured",
            "ADMIN_API_KEY is not configured on this server.",
        )
    if not x_admin_key or not hmac.compare_digest(
        x_admin_key.strip(), settings.admin_api_key.strip()
    ):
        raise DueAPIError(
            status.HTTP_403_FORBIDDEN,
            "admin_required",
            "Valid X-Admin-Key header is required.",
        )
    return "admin:api_key"
