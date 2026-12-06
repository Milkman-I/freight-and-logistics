from decimal import Decimal, InvalidOperation
from typing import Any, Self

from pydantic import BaseModel, Field, model_validator


def _parse_decimal(raw: str, *, allow_zero: bool) -> Decimal:
    try:
        val = Decimal(raw.strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Amount must be a valid decimal number.") from exc
    if not val.is_finite():
        raise ValueError("Amount must be a finite number.")
    if allow_zero:
        if val < 0:
            raise ValueError("Amount cannot be negative.")
    elif val <= 0:
        raise ValueError("Amount must be greater than zero.")
    return val


class FxQuoteRequest(BaseModel):
    """Request for an indicative or executable FX quote."""

    currency_in: str = Field(min_length=3, max_length=10)
    currency_out: str = Field(min_length=3, max_length=10)
    amount_in: str | None = None
    amount_out: str | None = None

    @model_validator(mode="after")
    def validate_amounts(self) -> Self:
        """Ensure provided FX amounts are finite positive decimals."""
        if self.amount_in is not None:
            _parse_decimal(self.amount_in, allow_zero=False)
        if self.amount_out is not None:
            _parse_decimal(self.amount_out, allow_zero=False)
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
    channel_type: str | None = None

    @model_validator(mode="after")
    def validate_amount(self) -> Self:
        """Ensure leg amount (when provided) is a finite non-negative decimal."""
        if self.amount is not None:
            _parse_decimal(self.amount, allow_zero=True)
        return self


class TransferQuoteRequest(BaseModel):
    """Request payload for transfer estimates and executable quotes."""

    source: QuoteSideInput
    destination: QuoteSideInput

    @model_validator(mode="after")
    def validate_at_least_one_positive_amount(self) -> Self:
        """Require at least one leg to specify a positive amount."""
        src_val = (
            _parse_decimal(self.source.amount, allow_zero=True)
            if self.source.amount is not None
            else Decimal(0)
        )
        dst_val = (
            _parse_decimal(self.destination.amount, allow_zero=True)
            if self.destination.amount is not None
            else Decimal(0)
        )
        if src_val <= 0 and dst_val <= 0:
            raise ValueError("Either source.amount or destination.amount must be greater than 0.")
        return self


class CreateTransferRequest(BaseModel):
    """Payload to execute a quoted transfer."""

    quote_token: str = Field(min_length=10)
    recipient_id: str = Field(min_length=1)
    source_wallet_id: str | None = None
    memo: str | None = Field(default=None, max_length=140)
    purpose_code: str | None = None
    external_id: str = Field(min_length=1, max_length=120)


class SandboxRejectRequest(BaseModel):
    """Payload to simulate a Sumsub KYC rejection in sandbox."""

    reject_type: str = Field(default="FINAL", pattern="^(FINAL|RETRY)$")


class SandboxPayinRequest(BaseModel):
    """Payload to simulate an incoming fiat pay-in in sandbox."""

    virtual_account_id: str | None = None
    currency: str = "EUR"
    rail: str = "sepa"
    amount: str = "100.00"
    reference: str | None = None
    sender: dict[str, Any] | None = None
    recipient: dict[str, Any] | None = None
    external_link: str | None = None
