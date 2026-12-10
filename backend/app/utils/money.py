from decimal import Decimal, InvalidOperation
from typing import Any

from app.core.errors import DueAPIError


def _to_finite_decimal(raw: str | float | Decimal) -> Decimal:
    try:
        val = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Amount must be a valid decimal number.") from exc
    if not val.is_finite():
        raise ValueError("Amount must be a finite number.")
    return val


def parse_decimal(raw: str, *, allow_zero: bool) -> Decimal:
    """Validate and parse a decimal string for Pydantic request models."""
    val = _to_finite_decimal(raw)
    if allow_zero:
        if val < 0:
            raise ValueError("Amount cannot be negative.")
    elif val <= 0:
        raise ValueError("Amount must be greater than zero.")
    return val


def parse_amount(amount: str | float | Decimal | None) -> Decimal:
    """Parse a numeric amount into a non-negative finite Decimal (0 if None or <= 0)."""
    if amount is None:
        return Decimal(0)
    try:
        dec = _to_finite_decimal(amount)
    except ValueError as exc:
        raise DueAPIError(400, "invalid_amount", f"Invalid amount '{amount}'.") from exc
    return Decimal(0) if dec <= 0 else dec


def format_decimal(value: Decimal) -> str:
    """Format a Decimal as a plain fixed-point string without scientific notation."""
    if value == 0:
        return "0"
    normalized = value.normalize()
    text = format(normalized, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def get_transfer_fee(src: dict[str, Any], dst: dict[str, Any], field: str) -> str:
    """Return a fee ('fee' or 'applicationFee') from source or destination as a decimal string."""
    src_amt = parse_amount(src.get(field))
    if src_amt > 0:
        return format_decimal(src_amt)
    return format_decimal(parse_amount(dst.get(field)))
