from decimal import Decimal
from typing import Any, Literal, Self

from pydantic import BaseModel, Field, model_validator

from app.utils.money import parse_decimal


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


class CreateRecipientRequest(BaseModel):
    """Payload to register a payout recipient on Due."""

    name: str = Field(min_length=1, max_length=200)
    is_external: bool = True
    details: dict[str, Any]


class QuoteSideInput(BaseModel):
    """Source or destination leg for a transfer estimate or quote."""

    rail: str = Field(min_length=1)
    currency: str = Field(min_length=3, max_length=10)
    amount: str | None = None
    channel_type: Literal["deposit", "static_deposit", "withdrawal"] | None = None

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
    recipient_id: str = Field(min_length=1)
    source_wallet_id: str | None = None
    memo: str | None = Field(default=None, max_length=140)
    purpose_code: str | None = None
    external_id: str = Field(min_length=1, max_length=120)
