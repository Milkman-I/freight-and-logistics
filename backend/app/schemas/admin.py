from typing import Literal

from pydantic import BaseModel, Field


class UpdateUserFeesRequest(BaseModel):
    """Admin payload to set or clear per-user application fee overrides."""

    app_fee_bps: int | None = Field(default=None, ge=-1000, le=10000)
    app_fee_amount: float | None = None


class UpdateUserStatusRequest(BaseModel):
    """Admin payload to block or reactivate a user account."""

    status: Literal["active", "blocked"]
