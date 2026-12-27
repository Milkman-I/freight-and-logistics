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


class AdminService:
    """Admin operations for inspecting users and managing fees and account status."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    @staticmethod
    def _format_user_fee_row(profile: Profile) -> AdminUserResponse:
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
            app_fee_bps=profile.app_fee_bps,
            app_fee_amount=profile.app_fee_amount,
            effective_app_fee_bps=profile.app_fee_bps,
            effective_app_fee_amount=profile.app_fee_amount,
            created_at=profile.created_at,
            updated_at=profile.updated_at,
        )

    async def _update_user_profile(
        self,
        user_id: UUID,
        updates: dict[str, object],
    ) -> AdminUserUpdateResponse:
        existing = await get_profile(user_id)
        if existing is None:
            raise NotFoundError("user_not_found", f"User '{user_id}' does not exist.")
        updated = await update_profile(user_id, **updates)
        if updated is None:
            raise NotFoundError("user_not_found", f"User '{user_id}' does not exist.")
        return AdminUserUpdateResponse(user=self._format_user_fee_row(updated))

    async def list_users(
        self,
        *,
        search: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> AdminUsersListResponse:
        """List users from profiles along with their current and effective application fees."""
        rows = await list_profiles(search=search, limit=limit, offset=offset)
        return AdminUsersListResponse(
            defaults=AdminFeeDefaults(
                app_fee_bps=self._settings.default_app_fee_bps,
                app_fee_amount=self._settings.default_app_fee_amount,
            ),
            users=[self._format_user_fee_row(row) for row in rows],
        )

    async def update_user_fees(
        self,
        user_id: UUID,
        payload: UpdateUserFeesRequest,
    ) -> AdminUserUpdateResponse:
        """Update per-user application fee overrides (pass null to reset to global default)."""
        updates: dict[str, object] = {}
        if "app_fee_bps" in payload.model_fields_set:
            updates["app_fee_bps"] = (
                payload.app_fee_bps
                if payload.app_fee_bps is not None
                else self._settings.default_app_fee_bps
            )
        if "app_fee_amount" in payload.model_fields_set:
            updates["app_fee_amount"] = (
                payload.app_fee_amount
                if payload.app_fee_amount is not None
                else self._settings.default_app_fee_amount
            )

        if not updates:
            raise InvalidInputError(
                "no_fee_fields_provided",
                "Provide at least one of 'app_fee_bps' or 'app_fee_amount'.",
                status_code=400,
            )

        return await self._update_user_profile(user_id, updates)

    async def update_user_status(
        self,
        user_id: UUID,
        payload: UpdateUserStatusRequest,
    ) -> AdminUserUpdateResponse:
        """Deactivate or reactivate a user account by updating profiles.status."""
        return await self._update_user_profile(user_id, {"status": payload.status})


def get_admin_service() -> AdminService:
    """FastAPI dependency provider for AdminService."""
    return AdminService()
