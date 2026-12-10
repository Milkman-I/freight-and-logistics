from decimal import Decimal, InvalidOperation
from typing import Any

from app.core.errors import DueAPIError

STABLECOIN_CURRENCIES = {"USDC", "EURC", "USDT", "BRLA"}


def parse_amount(amount: str | float | Decimal | None) -> Decimal:
    """Parse a numeric amount into a non-negative finite Decimal (0 if None or <= 0)."""
    if amount is None:
        return Decimal(0)
    try:
        dec = Decimal(str(amount))
    except (InvalidOperation, ValueError) as exc:
        raise DueAPIError(400, "invalid_amount", f"Invalid amount '{amount}'.") from exc
    if not dec.is_finite():
        raise DueAPIError(400, "invalid_amount", f"Invalid non-finite amount '{amount}'.")
    if dec <= 0:
        return Decimal(0)
    return dec


def format_decimal(value: Decimal) -> str:
    """Format a Decimal as a plain fixed-point string without scientific notation."""
    if value == 0:
        return "0"
    normalized = value.normalize()
    text = format(normalized, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def extract_leg_fee(src: dict[str, Any], dst: dict[str, Any], field: str) -> str:
    """Extract a fee field from source or destination transfer leg as a decimal string."""
    raw = src.get(field) or dst.get(field)
    return format_decimal(parse_amount(raw))
