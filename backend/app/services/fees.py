from app.config import Settings
from app.db.profiles import get_profile


async def get_user_fee(user_id: str, settings: Settings) -> tuple[int, float]:
    """Return effective (app_fee_bps, app_fee_amount) for a user, falling back to defaults."""
    row = await get_profile(user_id, columns="app_fee_bps,app_fee_amount") or {}
    bps = row.get("app_fee_bps")
    amt = row.get("app_fee_amount")
    return (
        int(bps) if bps is not None else settings.default_app_fee_bps,
        float(amt) if amt is not None else settings.default_app_fee_amount,
    )
