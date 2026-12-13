from typing import Any

from app.config import Settings, get_settings
from app.core.errors import DueAPIError
from app.db.profiles import get_profile, list_profiles, update_profile
from app.schemas.admin import UpdateUserFeesRequest, UpdateUserStatusRequest

_PROFILE_COLUMNS = (
    "id,email,full_name,account_type,country,due_account_id,"
    "kyc_status,status,app_fee_bps,app_fee_amount,created_at,updated_at"
)


def _format_user_fee_row(row: dict[str, Any], settings: Settings) -> dict[str, Any]:
    bps_raw = row.get("app_fee_bps")
    amt_raw = row.get("app_fee_amount")
    effective_bps = int(bps_raw) if bps_raw is not None else settings.default_app_fee_bps
    effective_amt = float(amt_raw) if amt_raw is not None else settings.default_app_fee_amount
    return {
        "id": row.get("id"),
        "email": row.get("email", ""),
        "full_name": row.get("full_name", ""),
        "account_type": row.get("account_type"),
        "country": row.get("country"),
        "due_account_id": row.get("due_account_id"),
        "kyc_status": row.get("kyc_status"),
        "status": row.get("status"),
        "app_fee_bps": effective_bps,
        "app_fee_amount": effective_amt,
        "effective_app_fee_bps": effective_bps,
        "effective_app_fee_amount": effective_amt,
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }


async def list_users_with_fees(
    *, search: str | None = None, settings: Settings | None = None
) -> dict[str, Any]:
    """List all users from profiles along with their current and effective application fees."""
    settings = settings or get_settings()
    rows = await list_profiles(columns=_PROFILE_COLUMNS)
    q = (search or "").strip().lower()
    if q:
        rows = [
            r
            for r in rows
            if q in str(r.get("email") or "").lower()
            or q in str(r.get("full_name") or "").lower()
            or q in str(r.get("due_account_id") or "").lower()
            or q in str(r.get("id") or "").lower()
        ]
    return {
        "defaults": {
            "app_fee_bps": settings.default_app_fee_bps,
            "app_fee_amount": settings.default_app_fee_amount,
        },
        "users": [_format_user_fee_row(r, settings) for r in rows],
    }


async def update_user_fees(
    user_id: str, payload: UpdateUserFeesRequest, *, settings: Settings | None = None
) -> dict[str, Any]:
    """Update per-user application fee overrides (pass null to reset to global default)."""
    settings = settings or get_settings()
    existing = await get_profile(user_id, columns=_PROFILE_COLUMNS)
    if not existing:
        raise DueAPIError(404, "user_not_found", f"User '{user_id}' does not exist.")

    updates: dict[str, Any] = {}
    if "app_fee_bps" in payload.model_fields_set:
        updates["app_fee_bps"] = (
            payload.app_fee_bps if payload.app_fee_bps is not None else settings.default_app_fee_bps
        )
    if "app_fee_amount" in payload.model_fields_set:
        updates["app_fee_amount"] = (
            payload.app_fee_amount
            if payload.app_fee_amount is not None
            else settings.default_app_fee_amount
        )

    if not updates:
        raise DueAPIError(
            400,
            "no_fee_fields_provided",
            "Provide at least one of 'app_fee_bps' or 'app_fee_amount'.",
        )

    updated = await update_profile(user_id, updates)
    row = updated[0] if updated else {**existing, **updates}
    return {"user": _format_user_fee_row(row, settings)}


async def update_user_status(
    user_id: str, payload: UpdateUserStatusRequest, *, settings: Settings | None = None
) -> dict[str, Any]:
    """Block or reactivate a user account by updating profiles.status."""
    settings = settings or get_settings()
    existing = await get_profile(user_id, columns=_PROFILE_COLUMNS)
    if not existing:
        raise DueAPIError(404, "user_not_found", f"User '{user_id}' does not exist.")

    updated = await update_profile(user_id, {"status": payload.status})
    row = updated[0] if updated else {**existing, "status": payload.status}
    return {"user": _format_user_fee_row(row, settings)}
