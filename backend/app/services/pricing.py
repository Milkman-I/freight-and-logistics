import base64
import binascii
import json
from decimal import Decimal
from typing import Any
from uuid import UUID

from app.clients.due import DueClient, require_field
from app.config import Settings
from app.db.profiles import get_profile
from app.schemas.transfers import QuoteSideInput, TransferQuoteRequest
from app.utils.money import format_decimal, parse_amount, parse_decimal


def _build_quote_side(side: QuoteSideInput) -> dict[str, Any]:
    """Build a Due quote/estimate source or destination leg payload."""
    data: dict[str, Any] = {
        "rail": side.rail,
        "currency": side.currency.upper(),
    }
    if side.amount is not None:
        parsed = parse_decimal(side.amount, allow_zero=True)
        if parsed > 0:
            data["amount"] = format_decimal(parsed)
    if side.channel_type:
        data["channelType"] = side.channel_type
    return data


async def get_user_fee(user_id: UUID, settings: Settings) -> tuple[int, Decimal]:
    """Return effective (app_fee_bps, app_fee_amount) for a user, falling back to defaults."""
    profile = await get_profile(user_id)
    if profile is None:
        return settings.default_app_fee_bps, settings.default_app_fee_amount
    return profile.app_fee_bps, profile.app_fee_amount


def apply_application_fees(
    target: dict[str, Any],
    settings: Settings,
    *,
    fee_bps: int | None = None,
    fee_amount: Decimal | None = None,
) -> None:
    """Inject non-zero platform application fees onto a Due request leg or payload."""
    eff_bps = settings.default_app_fee_bps if fee_bps is None else fee_bps
    eff_amt = settings.default_app_fee_amount if fee_amount is None else fee_amount
    if eff_bps != 0:
        target["applicationFeeBps"] = eff_bps
    if eff_amt != 0:
        target["applicationFeeAmount"] = format_decimal(eff_amt)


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


def decode_quote_claims(token: str) -> dict[str, Any]:
    """Decode a Due quote JWT payload (unverified locally; Due validates signature)."""
    parts = token.split(".")
    if len(parts) != 3:
        return {}
    try:
        padded = parts[1] + "=" * (-len(parts[1]) % 4)
        decoded = json.loads(base64.urlsafe_b64decode(padded))
        return decoded if isinstance(decoded, dict) else {}
    except (ValueError, TypeError, binascii.Error):
        return {}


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
