from decimal import Decimal
from typing import Any

from app.clients.due import DueClient, require_field
from app.config import Settings
from app.schemas.transfers import QuoteSideInput, TransferQuoteRequest
from app.utils.money import STABLECOIN_CURRENCIES, parse_amount


def build_quote_side(side: QuoteSideInput) -> dict[str, Any]:
    """Build a Due quote/estimate source or destination leg payload."""
    data: dict[str, Any] = {
        "rail": side.rail,
        "currency": side.currency.upper(),
    }
    if side.amount is not None:
        data["amount"] = side.amount
    if side.channel_type:
        data["channelType"] = side.channel_type
    return data


def build_quote_body(payload: TransferQuoteRequest, settings: Settings, *, fee_bps: int | None = None, fee_amount: float | None = None) -> dict[str, Any]:
    """Build a Due transfer estimate/quote request body with application fees."""
    src = build_quote_side(payload.source)
    dst = build_quote_side(payload.destination)

    eff_bps = settings.default_app_fee_bps if fee_bps is None else fee_bps
    eff_amt = settings.default_app_fee_amount if fee_amount is None else fee_amount

    # Inject configurable platform fees on the destination leg when receiving exact or payout
    if eff_bps != 0 or eff_amt != 0:
        dst_amt = Decimal(payload.destination.amount or "0")
        target = dst if dst_amt > 0 or src["currency"] in STABLECOIN_CURRENCIES else src
        if eff_bps != 0:
            target["applicationFeeBps"] = eff_bps
        if eff_amt != 0:
            target["applicationFeeAmount"] = str(eff_amt)

    return {"source": src, "destination": dst}


async def compute_usd_amount(amount: str | float | Decimal, currency: str, due: DueClient) -> Decimal:
    """Convert an amount in any supported currency to a USD Decimal."""
    cur = currency.upper()
    if cur in {"USD", "USDC", "USDT"}:
        return parse_amount(amount)
    fx = await due.fx_post(
        "/quote",
        json_body={"currencyIn": cur, "currencyOut": "USD", "amountIn": str(amount)},
    )
    amount_out = require_field(fx, "amountOut", context="fx quote")
    return parse_amount(amount_out)
