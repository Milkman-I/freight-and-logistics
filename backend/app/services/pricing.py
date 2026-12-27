from decimal import Decimal
from typing import Any

from app.clients.due import DueClient, require_field
from app.config import Settings
from app.schemas.transfers import QuoteSideInput, TransferQuoteRequest
from app.services.fees import apply_application_fees
from app.utils.money import format_decimal, parse_amount, parse_decimal


def _build_quote_side(side: QuoteSideInput) -> dict[str, Any]:
    """Build a Due quote/estimate source or destination leg payload."""
    data: dict[str, Any] = {
        "rail": side.rail,
        "currency": side.currency.upper(),
    }
    if side.amount is not None and parse_decimal(side.amount, allow_zero=True) > 0:
        data["amount"] = side.amount
    if side.channel_type:
        data["channelType"] = side.channel_type
    return data


def build_quote_body(
    payload: TransferQuoteRequest,
    settings: Settings,
    *,
    fee_bps: int | None = None,
    fee_amount: Decimal | None = None,
) -> dict[str, Any]:
    """Build a Due transfer estimate/quote request body with application fees."""
    src = _build_quote_side(payload.source)
    dst = _build_quote_side(payload.destination)
    apply_application_fees(src, settings, fee_bps=fee_bps, fee_amount=fee_amount)
    return {"source": src, "destination": dst}


async def compute_usd_amount(
    amount: int | float | str | Decimal, currency: str, due: DueClient
) -> Decimal:
    """Convert an amount in any supported currency to a USD Decimal."""
    parsed = parse_amount(amount)
    if parsed == 0:
        return Decimal(0)
    cur = currency.upper()
    if cur in {"USD", "USDC", "USDT"}:
        return parsed
    fx = await due.fx_post(
        "/quote",
        json_body={
            "currencyIn": cur,
            "currencyOut": "USD",
            "amountIn": format_decimal(parsed),
        },
    )
    amount_out = require_field(fx, "amountOut", context="fx quote")
    return parse_amount(amount_out)
