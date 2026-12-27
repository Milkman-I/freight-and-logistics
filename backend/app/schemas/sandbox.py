from typing import Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, model_validator

from app.schemas.meta import JsonValue
from app.utils.money import parse_decimal


class SandboxRejectRequest(BaseModel):
    """Payload to simulate a Sumsub KYC rejection in sandbox."""

    reject_type: Literal["FINAL", "RETRY"] = "FINAL"


class SandboxPayinRequest(BaseModel):
    """Payload to simulate an incoming fiat pay-in in sandbox."""

    virtual_account_id: UUID | None = None
    currency: str = "EUR"
    rail: str = "sepa"
    amount: str = "100.00"
    reference: str | None = None
    sender: dict[str, Any] | None = None
    recipient: dict[str, Any] | None = None
    external_link: str | None = None

    @model_validator(mode="after")
    def validate_amount(self) -> Self:
        """Ensure sandbox pay-in amount is a finite positive decimal."""
        parse_decimal(self.amount, allow_zero=False)
        return self


class SandboxKycResponse(BaseModel):
    """Response from sandbox KYC approval or rejection simulation."""

    due_account_id: str
    result: JsonValue
