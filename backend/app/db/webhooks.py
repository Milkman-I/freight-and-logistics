from typing import Any

from app.clients.supabase import get_supabase_client


async def get_webhook_event(provider_event_id: str) -> dict[str, Any] | None:
    """Check whether a webhook event has already been processed."""
    return await get_supabase_client().fetch_one("webhook_events", {"provider_event_id": provider_event_id}, columns="processed")


async def save_webhook_event(event_row: dict[str, Any], *, provider_event_id: str | None = None) -> dict[str, Any]:
    """Persist a webhook event row (upsert when provider_event_id is present)."""
    supabase = get_supabase_client()
    if provider_event_id:
        return await supabase.upsert_one("webhook_events", event_row, on_conflict="provider_event_id")
    return await supabase.insert_one("webhook_events", event_row)
