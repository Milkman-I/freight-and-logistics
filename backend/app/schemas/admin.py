from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.enums import AccountType, KycStatus, UserStatus

# --- Request Schemas ---


class UpdateUserFeesRequest(BaseModel):
    """Admin payload to set or clear per-user application fee overrides."""

    app_fee_bps: int | None = Field(default=None, ge=-1000, le=10000)


class UpdateUserStatusRequest(BaseModel):
    """Admin payload to deactivate or reactivate a user account."""

    status: UserStatus


# --- Response Schemas ---


class AdminFeeDefaults(BaseModel):
    """Global default application fee configuration."""

    app_fee_bps: int


class AdminUserResponse(BaseModel):
    """Admin view of a user profile and its effective application fee."""

    id: UUID
    email: str
    full_name: str
    account_type: AccountType | None
    country: str | None
    due_account_id: str | None
    kyc_status: KycStatus
    status: UserStatus
    app_fee_bps: int
    effective_app_fee_bps: int
    created_at: datetime
    updated_at: datetime


class AdminUsersListResponse(BaseModel):
    """Response for GET /api/admin/users."""

    defaults: AdminFeeDefaults
    users: list[AdminUserResponse]


class AdminUserUpdateResponse(BaseModel):
    """Response for PATCH /api/admin/users/{user_id}/fees and /status."""

    user: AdminUserResponse
