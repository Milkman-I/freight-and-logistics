from pydantic import BaseModel, Field


class CreateVirtualAccountRequest(BaseModel):
    """Payload to provision a static fiat virtual account linked to a wallet."""

    wallet_id: str = Field(min_length=1)
    schema_in: str = Field(min_length=1, examples=["bank_us", "bank_sepa"])
    currency_in: str = Field(min_length=3, max_length=10, examples=["USD", "EUR"])
    rail_out: str | None = Field(default=None, examples=["base", "base-sepolia"])
    currency_out: str | None = Field(
        default=None, min_length=3, max_length=10, examples=["USDC", "USDT"]
    )
    reference: str | None = Field(default=None, max_length=120)
    destination_purpose_code: str | None = None
    destination_memo: str | None = None
