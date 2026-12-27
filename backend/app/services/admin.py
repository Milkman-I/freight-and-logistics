from uuid import UUID

from app.config import Settings, get_settings
from app.core.enums import AccountType, KycStatus, UserStatus
from app.core.errors import InvalidInputError, NotFoundError
from app.db.models import Profile
from app.db.profiles import get_profile, list_profiles, update_profile
from app.schemas.admin import (
    AdminFeeDefaults,
    AdminUserResponse,
    AdminUsersListResponse,
    AdminUserUpdateResponse,
    UpdateUserFeesRequest,
    UpdateUserStatusRequest,
)


def _format_user_fee_row(profile: Profile, settings: Settings) -> AdminUserResponse:
    effective_bps = (
        profile.app_fee_bps if profile.app_fee_bps is not None else settings.default_app_fee_bps
    )
    effective_amt = (
        profile.app_fee_amount
        if profile.app_fee_amount is not None
        else settings.default_app_fee_amount
    )
    return AdminUserResponse(
        id=profile.id,
        email=profile.email,
        full_name=profile.full_name,
        account_type=AccountType(profile.account_type)
        if profile.account_type is not None
        else None,
        country=profile.country,
        due_account_id=profile.due_account_id,
        kyc_status=KycStatus(profile.kyc_status),
        status=UserStatus(profile.status),
        app_fee_bps=effective_bps,
        app_fee_amount=effective_amt,
        effective_app_fee_bps=effective_bps,
        effective_app_fee_amount=effective_amt,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


async def _update_user_profile(
    user_id: UUID,
    updates: dict[str, object],
    settings: Settings,
) -> AdminUserUpdateResponse:
    existing = await get_profile(user_id)
    if existing is None:
        raise NotFoundError("user_not_found", f"User '{user_id}' does not exist.")
    updated = await update_profile(user_id, **updates)
    if updated is None:
        raise NotFoundError("user_not_found", f"User '{user_id}' does not exist.")
    return AdminUserUpdateResponse(user=_format_user_fee_row(updated, settings))


async def list_users(
    *,
    search: str | None = None,
    limit: int | None = None,
    offset: int = 0,
    settings: Settings | None = None,
) -> AdminUsersListResponse:
    """List users from profiles along with their current and effective application fees."""
    resolved_settings = settings or get_settings()
    rows = await list_profiles(search=search, limit=limit, offset=offset)
    return AdminUsersListResponse(
        defaults=AdminFeeDefaults(
            app_fee_bps=resolved_settings.default_app_fee_bps,
            app_fee_amount=resolved_settings.default_app_fee_amount,
        ),
        users=[_format_user_fee_row(row, resolved_settings) for row in rows],
    )


async def update_user_fees(
    user_id: UUID,
    payload: UpdateUserFeesRequest,
    *,
    settings: Settings | None = None,
) -> AdminUserUpdateResponse:
    """Update per-user application fee overrides (pass null to reset to global default)."""
    resolved_settings = settings or get_settings()
    updates: dict[str, object] = {}
    if "app_fee_bps" in payload.model_fields_set:
        updates["app_fee_bps"] = (
            payload.app_fee_bps
            if payload.app_fee_bps is not None
            else resolved_settings.default_app_fee_bps
        )
    if "app_fee_amount" in payload.model_fields_set:
        updates["app_fee_amount"] = (
            payload.app_fee_amount
            if payload.app_fee_amount is not None
            else resolved_settings.default_app_fee_amount
        )

    if not updates:
        raise InvalidInputError(
            "no_fee_fields_provided",
            "Provide at least one of 'app_fee_bps' or 'app_fee_amount'.",
            status_code=400,
        )

    return await _update_user_profile(user_id, updates, resolved_settings)


async def update_user_status(
    user_id: UUID,
    payload: UpdateUserStatusRequest,
    *,
    settings: Settings | None = None,
) -> AdminUserUpdateResponse:
    """Deactivate or reactivate a user account by updating profiles.status."""
    resolved_settings = settings or get_settings()
    return await _update_user_profile(user_id, {"status": payload.status}, resolved_settings)
