from decimal import Decimal, InvalidOperation
from typing import Any

from app.config import Settings
from app.core.errors import InvalidInputError


def _to_finite_decimal(raw: int | float | str | Decimal) -> Decimal:
    if isinstance(raw, bool):
        raise ValueError("Amount must be a valid decimal number.")
    try:
        val = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Amount must be a valid decimal number.") from exc
    if not val.is_finite():
        raise ValueError("Amount must be a finite number.")
    return val


def _parse_optional_fee(raw: int | float | str | Decimal | None) -> Decimal:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return Decimal(0)
    return parse_amount(raw)


def parse_decimal(raw: str, *, allow_zero: bool) -> Decimal:
    """Validate and parse a decimal string for Pydantic request models."""
    val = _to_finite_decimal(raw)
    if allow_zero:
        if val < 0:
            raise ValueError("Amount cannot be negative.")
    elif val <= 0:
        raise ValueError("Amount must be greater than zero.")
    return val


def parse_amount(amount: int | float | str | Decimal | None) -> Decimal:
    """Parse a numeric amount into a non-negative finite Decimal (0 only when None)."""
    if amount is None:
        return Decimal(0)
    try:
        dec = _to_finite_decimal(amount)
    except ValueError as exc:
        raise InvalidInputError(
            "invalid_amount", f"Invalid amount '{amount}'.", status_code=400
        ) from exc
    if dec < 0:
        raise InvalidInputError(
            "invalid_amount", f"Amount '{amount}' cannot be negative.", status_code=400
        )
    return Decimal(0) if dec == 0 else dec


def format_decimal(value: Decimal) -> str:
    """Format a finite Decimal as a plain fixed-point string without scientific notation."""
    if not value.is_finite():
        raise ValueError("Amount must be a finite decimal.")
    if value == 0:
        return "0"
    normalized = value.normalize()
    text = format(normalized, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def get_transfer_fee(src: dict[str, Any], dst: dict[str, Any], field: str) -> Decimal:
    """Return a fee ('fee' or 'applicationFee') from source or destination as a Decimal."""
    src_amt = _parse_optional_fee(src.get(field))
    if src_amt > 0:
        return src_amt
    return _parse_optional_fee(dst.get(field))


def apply_application_fees(
    target: dict[str, Any],
    settings: Settings,
    *,
    fee_bps: int | None = None,
) -> None:
    """Inject non-zero platform application fee bps onto a Due request leg or payload."""
    eff_bps = settings.default_app_fee_bps if fee_bps is None else fee_bps
    if eff_bps != 0:
        target["applicationFeeBps"] = eff_bps
