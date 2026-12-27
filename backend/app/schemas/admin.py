from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_serializer


class UpdateUserFeesRequest(BaseModel):
    """Admin payload to set or clear per-user application fee overrides."""

    app_fee_bps: int | None = Field(default=None, ge=-1000, le=10000)
    app_fee_amount: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        allow_inf_nan=False,
    )


class UpdateUserStatusRequest(BaseModel):
    """Admin payload to deactivate or reactivate a user account."""

    status: Literal["active", "deactivated"]


class AdminFeeDefaults(BaseModel):
    """Global default application fee configuration."""

    app_fee_bps: int
    app_fee_amount: Decimal

    @field_serializer("app_fee_amount", when_used="json")
    def _serialize_amount(self, value: Decimal) -> float:
        return float(value)


class AdminUserResponse(BaseModel):
    """Admin view of a user profile and its effective application fees."""

    id: UUID
    email: str
    full_name: str
    account_type: str | None
    country: str | None
    due_account_id: str | None
    kyc_status: str
    status: str
    app_fee_bps: int
    app_fee_amount: Decimal
    effective_app_fee_bps: int
    effective_app_fee_amount: Decimal
    created_at: datetime
    updated_at: datetime

    @field_serializer("app_fee_amount", "effective_app_fee_amount", when_used="json")
    def _serialize_amount(self, value: Decimal) -> float:
        return float(value)


class AdminUsersListResponse(BaseModel):
    """Response for GET /api/admin/users."""

    defaults: AdminFeeDefaults
    users: list[AdminUserResponse]


class AdminUserUpdateResponse(BaseModel):
    """Response for PATCH /api/admin/users/{user_id}/fees and /status."""

    user: AdminUserResponse
