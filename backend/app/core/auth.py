import hmac
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.clients.due import DueClient, get_due_client
from app.config import get_settings
from app.core.errors import DueAPIError
from app.core.security import decode_access_token
from app.db.models import Profile
from app.db.profiles import get_profile, update_profile
from app.schemas.auth import CurrentUser
from app.utils.due_mappers import extract_account_updates

_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> CurrentUser:
    """Validate the Bearer JWT locally and return the authenticated CurrentUser."""
    if credentials is None or not credentials.credentials:
        raise DueAPIError(
            status.HTTP_401_UNAUTHORIZED,
            "missing_bearer_token",
            "Authorization bearer token required.",
        )
    return decode_access_token(credentials.credentials, get_settings())


async def get_user_profile(user_id: UUID) -> Profile:
    """Fetch the user's Profile row and enforce active account status."""
    profile = await get_profile(user_id)
    if profile is None:
        raise DueAPIError(
            status.HTTP_404_NOT_FOUND,
            "profile_not_found",
            "User profile does not exist.",
        )
    if profile.status != "active":
        raise DueAPIError(
            status.HTTP_403_FORBIDDEN,
            "account_blocked",
            "Your account has been suspended. Please contact support.",
        )
    return profile


async def get_optional_due_account_id(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> str | None:
    """Best-effort lookup of the authenticated user's Due account ID, or None."""
    if credentials is None or not credentials.credentials:
        return None
    try:
        user = await get_current_user(credentials)
        profile = await get_user_profile(user.id)
        return profile.due_account_id
    except DueAPIError as exc:
        if exc.status_code in (
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
        ):
            return None
        raise


async def require_due_account(user: CurrentUser) -> tuple[Profile, str]:
    """Ensure the user has an initialized Due account ID and return (profile, due_account_id)."""
    profile = await get_user_profile(user.id)
    if not profile.due_account_id:
        raise DueAPIError(
            status.HTTP_409_CONFLICT,
            "onboarding_not_started",
            "Complete onboarding account setup before calling this endpoint.",
        )
    return profile, profile.due_account_id


async def sync_profile_from_due(
    user_id: UUID,
    due_account_id: str,
    *,
    due: DueClient | None = None,
) -> Profile:
    """Fetch latest account state from Due, persist profile updates, and enforce active status."""
    account = await (due or get_due_client()).get(f"/v1/accounts/{due_account_id}")
    updates = extract_account_updates(account)
    raw_accepted_at = updates.get("tos_accepted_at")
    if isinstance(raw_accepted_at, str):
        updates["tos_accepted_at"] = datetime.fromisoformat(raw_accepted_at.replace("Z", "+00:00"))

    if updates:
        updated = await update_profile(user_id, **updates)
        if updated is None:
            raise DueAPIError(
                status.HTTP_404_NOT_FOUND,
                "profile_not_found",
                "User profile does not exist.",
            )
        profile = updated
    else:
        profile = await get_user_profile(user_id)

    if profile.status != "active":
        raise DueAPIError(
            status.HTTP_403_FORBIDDEN,
            "account_blocked",
            "Your account has been suspended. Please contact support.",
        )
    return profile


async def require_verified_user(
    user: CurrentUser,
    *,
    due: DueClient | None = None,
) -> tuple[Profile, str]:
    """Ensure the user is active with approved KYC/KYB and accepted ToS, syncing Due if needed."""
    profile, due_account_id = await require_due_account(user)
    if profile.kyc_status != "approved" or profile.tos_status != "accepted":
        profile = await sync_profile_from_due(user.id, due_account_id, due=due)

    if profile.status != "active":
        raise DueAPIError(
            status.HTTP_403_FORBIDDEN,
            "account_blocked",
            "Your account has been suspended. Please contact support.",
        )
    if profile.kyc_status != "approved":
        raise DueAPIError(
            status.HTTP_403_FORBIDDEN,
            "kyc_not_approved",
            "Identity verification is not approved yet.",
        )
    if profile.tos_status != "accepted":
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
