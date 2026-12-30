import hmac
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.clients.due import DueClient, get_due_client
from app.config import get_settings
from app.core.enums import KycStatus, TosStatus, UserStatus
from app.core.errors import (
    AuthenticationError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ServiceUnavailableError,
)
from app.core.security import decode_access_token
from app.db.models import Profile
from app.db.profiles import get_profile, update_profile, update_profile_if_newer
from app.schemas.auth import CurrentUser
from app.utils.datetime import parse_iso_datetime

_bearer = HTTPBearer(auto_error=False)

# --- Due Account Mapping ---


DUE_KYC_STATUS_MAP: dict[str, KycStatus] = {
    "pending": KycStatus.NOT_STARTED,
    "manual_review": KycStatus.UNDER_REVIEW,
    "resubmission_required": KycStatus.INCOMPLETE,
    "passed": KycStatus.APPROVED,
    "failed": KycStatus.REJECTED,
}


def map_due_kyc_status(raw_status: str | None) -> KycStatus:
    """Normalize Due's kyc.status into profiles.kyc_status."""
    if not raw_status:
        return KycStatus.NOT_STARTED
    return DUE_KYC_STATUS_MAP.get(raw_status, KycStatus.UNDER_REVIEW)


def extract_account_updates(account: dict[str, Any]) -> dict[str, Any]:
    """Extract profile column updates from a Due account payload."""
    kyc_obj = account.get("kyc") or {}
    tos_obj = account.get("tos") or {}
    updates: dict[str, Any] = {}
    if kyc_obj.get("status"):
        updates["kyc_status"] = map_due_kyc_status(kyc_obj.get("status"))
    if tos_obj.get("status") in (TosStatus.PENDING, TosStatus.ACCEPTED):
        updates["tos_status"] = tos_obj["status"]
    if tos_obj.get("token"):
        updates["tos_token"] = tos_obj["token"]
    if tos_obj.get("link"):
        updates["tos_link"] = tos_obj["link"]
    accepted_at = parse_iso_datetime(tos_obj.get("acceptedAt"))
    if accepted_at is not None:
        updates["tos_accepted_at"] = accepted_at
    if account.get("status") == UserStatus.DEACTIVATED:
        updates["status"] = UserStatus.DEACTIVATED
    elif account.get("status") in (UserStatus.ACTIVE, "onboarding"):
        updates["status"] = UserStatus.ACTIVE
    return updates


# --- Auth Guards ---


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> CurrentUser:
    """Validate the Bearer JWT locally and return the authenticated CurrentUser."""
    if credentials is None or not credentials.credentials:
        raise AuthenticationError(
            "missing_bearer_token",
            "Authorization bearer token required.",
        )
    return decode_access_token(credentials.credentials, get_settings())


async def get_user_profile(user_id: UUID) -> Profile:
    """Fetch the user's Profile row and enforce active account status."""
    profile = await get_profile(user_id)
    if profile is None:
        raise NotFoundError(
            "profile_not_found",
            "User profile does not exist.",
        )
    if profile.status != UserStatus.ACTIVE:
        raise PermissionDeniedError(
            "account_blocked",
            "Your account has been suspended. Please contact support.",
        )
    return profile


async def require_active_user(
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> CurrentUser:
    """Ensure the authenticated JWT maps to an active (non-deactivated) profile."""
    await get_user_profile(user.id)
    return user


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
    except (AuthenticationError, PermissionDeniedError, NotFoundError):
        return None


async def require_due_account(user: CurrentUser) -> tuple[Profile, str]:
    """Ensure the user has an initialized Due account ID and return (profile, due_account_id)."""
    profile = await get_user_profile(user.id)
    if not profile.due_account_id:
        raise ConflictError(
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
    """Fetch latest account state from Due, persist newer updates, and enforce active status."""
    fetch_started_at = datetime.now(UTC)
    account = await (due or get_due_client()).accounts.get(due_account_id)
    updates = extract_account_updates(account)

    if updates:
        kyc_updates = {k: v for k, v in updates.items() if k == "kyc_status"}
        tos_updates = {
            k: v
            for k, v in updates.items()
            if k in {"tos_status", "tos_token", "tos_link", "tos_accepted_at"}
        }
        other_updates = {
            k: v for k, v in updates.items() if k not in kyc_updates and k not in tos_updates
        }
        profile: Profile | None = None
        if kyc_updates:
            profile = await update_profile_if_newer(
                user_id,
                event_field="last_kyc_event_at",
                event_at=fetch_started_at,
                **kyc_updates,
            )
        if tos_updates:
            profile = await update_profile_if_newer(
                user_id,
                event_field="last_tos_event_at",
                event_at=fetch_started_at,
                **tos_updates,
            )
        if other_updates:
            profile = await update_profile(user_id, **other_updates)
        if profile is None:
            raise NotFoundError(
                "profile_not_found",
                "User profile does not exist.",
            )
    else:
        profile = await get_user_profile(user_id)

    if profile.status != UserStatus.ACTIVE:
        raise PermissionDeniedError(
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
    if profile.kyc_status != KycStatus.APPROVED or profile.tos_status != TosStatus.ACCEPTED:
        profile = await sync_profile_from_due(user.id, due_account_id, due=due)

    if profile.status != UserStatus.ACTIVE:
        raise PermissionDeniedError(
            "account_blocked",
            "Your account has been suspended. Please contact support.",
        )
    if profile.kyc_status != KycStatus.APPROVED:
        raise PermissionDeniedError(
            "kyc_not_approved",
            "Identity verification is not approved yet.",
        )
    if profile.tos_status != TosStatus.ACCEPTED:
        raise PermissionDeniedError(
            "tos_not_accepted",
            "Terms of Service must be accepted first.",
        )
    return profile, due_account_id


async def require_admin(x_admin_key: Annotated[str, Header(alias="X-Admin-Key")] = "") -> str:
    """Authorize admin callers strictly via the X-Admin-Key header."""
    settings = get_settings()
    if not settings.admin_api_key.strip():
        raise ServiceUnavailableError(
            "admin_not_configured",
            "ADMIN_API_KEY is not configured on this server.",
        )
    if not x_admin_key or not hmac.compare_digest(
        x_admin_key.strip(), settings.admin_api_key.strip()
    ):
        raise PermissionDeniedError(
            "admin_required",
            "Valid X-Admin-Key header is required.",
        )
    return "admin:api_key"
