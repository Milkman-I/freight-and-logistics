import json
from datetime import datetime
from decimal import Decimal
from typing import Any, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
    model_validator,
)

from app.core.enums import ChannelType, ExecutionMode, TransferDirection
from app.schemas.meta import JsonValue
from app.utils.money import format_decimal, parse_decimal

_MAX_DETAILS_JSON_BYTES = 16_384

# --- FX Quotes ---


class FxQuoteRequest(BaseModel):
    """Request for an indicative or executable FX quote."""

    currency_in: str = Field(min_length=3, max_length=10)
    currency_out: str = Field(min_length=3, max_length=10)
    amount_in: str | None = None
    amount_out: str | None = None

    @model_validator(mode="after")
    def validate_amounts(self) -> Self:
        """Require exactly one of amount_in or amount_out as a finite positive decimal."""
        has_in = self.amount_in is not None
        has_out = self.amount_out is not None
        if has_in == has_out:
            raise ValueError("Provide exactly one of 'amount_in' or 'amount_out'.")
        if self.amount_in is not None:
            parse_decimal(self.amount_in, allow_zero=False)
        if self.amount_out is not None:
            parse_decimal(self.amount_out, allow_zero=False)
        return self


# --- Recipients ---


class CreateRecipientRequest(BaseModel):
    """Payload to register a payout recipient on Due."""

    name: str = Field(min_length=1, max_length=200)
    is_external: bool = True
    details: dict[str, Any]

    @field_validator("name", mode="before")
    @classmethod
    def _strip_name(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("details")
    @classmethod
    def _validate_details_size(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(json.dumps(value, default=str).encode("utf-8")) > _MAX_DETAILS_JSON_BYTES:
            raise ValueError("Recipient details payload is too large.")
        return value


class RecipientResponse(BaseModel):
    """Serialized payout recipient record."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    user_id: UUID
    due_recipient_id: str
    label: str
    schema_name: str = Field(alias="schema")
    is_external: bool
    is_active: bool
    details: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class RecipientListResponse(BaseModel):
    """Collection envelope for user payout recipients."""

    recipients: list[RecipientResponse]


# --- Transfer Requests ---


class QuoteSideInput(BaseModel):
    """Source or destination leg for a transfer estimate or quote."""

    rail: str = Field(min_length=1)
    currency: str = Field(min_length=3, max_length=10)
    amount: str | None = None
    channel_type: ChannelType | None = None

    @model_validator(mode="after")
    def validate_amount(self) -> Self:
        """Ensure leg amount (when provided) is a finite non-negative decimal."""
        if self.amount is not None:
            parse_decimal(self.amount, allow_zero=True)
        return self


class TransferQuoteRequest(BaseModel):
    """Request payload for transfer estimates and executable quotes."""

    source: QuoteSideInput
    destination: QuoteSideInput

    @model_validator(mode="after")
    def validate_exactly_one_positive_leg(self) -> Self:
        """Require exactly one leg to specify a positive amount."""
        src_val = (
            parse_decimal(self.source.amount, allow_zero=True)
            if self.source.amount is not None
            else Decimal(0)
        )
        dst_val = (
            parse_decimal(self.destination.amount, allow_zero=True)
            if self.destination.amount is not None
            else Decimal(0)
        )
        if (src_val > 0) == (dst_val > 0):
            raise ValueError("Specify a positive amount on either source or destination, not both.")
        return self


class CreateTransferRequest(BaseModel):
    """Payload to execute a quoted transfer."""

    quote_token: str = Field(min_length=10)
    recipient_id: UUID
    source_wallet_id: UUID | None = None
    memo: str | None = Field(default=None, max_length=140)
    purpose_code: str | None = None
    external_id: str = Field(min_length=1, max_length=120)

    @field_validator("quote_token", "external_id", mode="before")
    @classmethod
    def _strip_required_strings(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value


# --- Transfer Responses ---


class TransferResponse(BaseModel):
    """Serialized transfer record with fixed-point JSON decimal formatting."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    wallet_id: UUID | None
    recipient_id: UUID | None
    due_transfer_id: str
    external_id: str | None
    direction: TransferDirection
    amount: Decimal
    currency: str
    source_currency: str | None
    destination_currency: str | None
    rail: str | None
    status: str
    fx_rate: Decimal | None
    fee: Decimal
    app_fee: Decimal
    usd_equivalent: Decimal | None
    description: str
    counterparty: str
    category: str
    expires_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @field_serializer("amount", "fee", "app_fee", "usd_equivalent", "fx_rate", when_used="json")
    def _serialize_decimal(self, value: Decimal | None) -> str | None:
        return format_decimal(value) if value is not None else None


class TransferExecutionResponse(BaseModel):
    """Execution envelope returned after creating or replaying an outbound transfer."""

    transfer: TransferResponse
    execution_mode: ExecutionMode
    funding_address: dict[str, Any] | None = None
    transfer_instructions: JsonValue = None


class TransferListResponse(BaseModel):
    """Collection envelope for user transfers."""

    transfers: list[TransferResponse]


# --- Transfer Compliance ---


class TransferInformationRequestItem(BaseModel):
    """Summary of a compliance information request attached to a transfer."""

    id: str | None = None
    kind: str
    status: str
    reason: str | None = None
    preset_code: str | None = None
    submission_id: str | None = None
    submission_status: str | None = None
    created_at: str | None = None


class TransferInformationRequestsResponse(BaseModel):
    """Collection envelope for transfer-level compliance RFIs."""

    information_requests: list[TransferInformationRequestItem]
