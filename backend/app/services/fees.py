from decimal import Decimal
from typing import Any
from uuid import UUID

from app.config import Settings
from app.db.profiles import get_profile
from app.utils.money import format_decimal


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
