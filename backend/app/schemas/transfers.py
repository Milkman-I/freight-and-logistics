from typing import Any

from pydantic import BaseModel, Field


class FxQuoteRequest(BaseModel):
    currency_in: str = Field(min_length=3, max_length=10)
    currency_out: str = Field(min_length=3, max_length=10)
    amount_in: str | None = None
    amount_out: str | None = None


class CreateRecipientRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    is_external: bool = True
    details: dict[str, Any]


class QuoteSideInput(BaseModel):
    rail: str = Field(min_length=1)
    currency: str = Field(min_length=3, max_length=10)
    amount: str | None = None
    channel_type: str | None = None


class TransferEstimateOrQuoteRequest(BaseModel):
    source: QuoteSideInput
    destination: QuoteSideInput


class CreateTransferRequest(BaseModel):
    quote_token: str = Field(min_length=10)
    recipient_id: str = Field(min_length=1)
    source_wallet_id: str | None = None
    memo: str | None = Field(default=None, max_length=140)
    purpose_code: str | None = None
    external_id: str = Field(min_length=1, max_length=120)


class SandboxRejectRequest(BaseModel):
    reject_type: str = Field(default="FINAL", pattern="^(FINAL|RETRY)$")


class SandboxPayinRequest(BaseModel):
    virtual_account_id: str | None = None
    currency: str = "EUR"
    rail: str = "sepa"
    amount: str = "100.00"
    reference: str | None = None
    sender: dict[str, Any] | None = None
    recipient: dict[str, Any] | None = None
    external_link: str | None = None
