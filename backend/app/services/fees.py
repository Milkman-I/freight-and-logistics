from app.clients.supabase import get_supabase_client
from app.config import Settings


async def resolve_user_app_fee(user_id: str, settings: Settings) -> tuple[int, float]:
    """Return effective (app_fee_bps, app_fee_amount) for a user, falling back to defaults."""
    row = await get_supabase_client().fetch_one(
        "profiles",
        {"id": user_id},
        columns="app_fee_bps,app_fee_amount",
    )
    if not row:
        return settings.default_app_fee_bps, settings.default_app_fee_amount

    bps_raw = row.get("app_fee_bps")
    amt_raw = row.get("app_fee_amount")
    bps = int(bps_raw) if bps_raw is not None else settings.default_app_fee_bps
    amt = float(amt_raw) if amt_raw is not None else settings.default_app_fee_amount
    return bps, amt
