from uuid import UUID

from app.config import Settings, get_settings
from app.core.enums import AccountType, KycStatus, UserStatus
from app.core.errors import InvalidInputError, NotFoundError
from app.db.auth_tokens import revoke_all_user_refresh_tokens
from app.db.models import Profile
from app.db.profiles import list_profiles, update_profile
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

    # --- Helpers ---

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
            effective_app_fee_bps=profile.app_fee_bps,
            created_at=profile.created_at,
            updated_at=profile.updated_at,
        )

    async def _update_user_profile(
        self,
        user_id: UUID,
        updates: dict[str, object],
    ) -> AdminUserUpdateResponse:
        updated = await update_profile(user_id, **updates)
        if updated is None:
            raise NotFoundError("user_not_found", f"User '{user_id}' does not exist.")
        return AdminUserUpdateResponse(user=self._format_user_fee_row(updated))

    # --- Public API ---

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
            ),
            users=[self._format_user_fee_row(row) for row in rows],
        )

    async def update_user_fees(
        self,
        user_id: UUID,
        payload: UpdateUserFeesRequest,
    ) -> AdminUserUpdateResponse:
        """Update per-user application fee override (pass null to reset to global default)."""
        if "app_fee_bps" not in payload.model_fields_set:
            raise InvalidInputError(
                "no_fee_fields_provided",
                "Provide 'app_fee_bps'.",
                status_code=400,
            )

        updates: dict[str, object] = {
            "app_fee_bps": (
                payload.app_fee_bps
                if payload.app_fee_bps is not None
                else self._settings.default_app_fee_bps
            )
        }
        return await self._update_user_profile(user_id, updates)

    async def update_user_status(
        self,
        user_id: UUID,
        payload: UpdateUserStatusRequest,
    ) -> AdminUserUpdateResponse:
        """Deactivate or reactivate a user account and revoke sessions on deactivation."""
        result = await self._update_user_profile(user_id, {"status": payload.status})
        if payload.status == UserStatus.DEACTIVATED:
            await revoke_all_user_refresh_tokens(user_id)
        return result


def get_admin_service() -> AdminService:
    """FastAPI dependency provider for AdminService."""
    return AdminService()
