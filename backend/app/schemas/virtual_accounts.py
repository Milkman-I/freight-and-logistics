from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.enums import VirtualAccountStatus

# --- Request Schemas ---


class CreateVirtualAccountRequest(BaseModel):
    """Payload to provision a static fiat virtual account linked to a wallet."""

    wallet_id: UUID
    schema_in: str = Field(min_length=1, examples=["bank_us", "bank_sepa"])
    currency_in: str = Field(min_length=3, max_length=10, examples=["USD", "EUR"])
    rail_out: str | None = Field(default=None, examples=["base", "base-sepolia"])
    currency_out: str | None = Field(
        default=None, min_length=3, max_length=10, examples=["USDC", "USDT"]
    )
    reference: str | None = Field(default=None, max_length=120)
    destination_purpose_code: str | None = None
    destination_memo: str | None = None

    @field_validator("schema_in", mode="before")
    @classmethod
    def _normalize_schema_in(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("currency_in", "currency_out", mode="before")
    @classmethod
    def _normalize_currency(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("rail_out", mode="before")
    @classmethod
    def _normalize_rail_out(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip() or None
        return value


# --- Response Schemas ---


class VirtualAccountResponse(BaseModel):
    """Serialized static virtual account record."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    wallet_id: UUID | None
    due_va_id: str | None
    due_va_key: str
    schema_in: str
    currency_in: str
    rail_out: str
    currency_out: str
    reference: str | None
    routing_number: str | None
    account_number: str | None
    iban: str | None
    bank_name: str | None
    beneficiary_name: str | None
    details: dict[str, Any] | None
    is_named: bool
    status: VirtualAccountStatus
    created_at: datetime
    updated_at: datetime


class VirtualAccountListResponse(BaseModel):
    """Collection envelope for user virtual accounts."""

    accounts: list[VirtualAccountResponse]
