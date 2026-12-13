from typing import Any

from app.clients.supabase import get_supabase_client


async def list_active_recipients(user_id: str) -> list[dict[str, Any]]:
    """List active recipients for a user ordered newest first."""
    return await get_supabase_client().fetch_many(
        "recipients", {"user_id": user_id, "is_active": True}, order_by="created_at", desc=True
    )


async def get_user_recipient(
    user_id: str, recipient_id: str, *, active_only: bool = False
) -> dict[str, Any] | None:
    """Fetch a recipient owned by a user."""
    filters: dict[str, Any] = {"id": recipient_id, "user_id": user_id}
    if active_only:
        filters["is_active"] = True
    return await get_supabase_client().fetch_one("recipients", filters)


async def save_recipient(row: dict[str, Any]) -> dict[str, Any]:
    """Upsert a recipient on due_recipient_id."""
    return await get_supabase_client().upsert_one("recipients", row, on_conflict="due_recipient_id")


async def deactivate_recipient(user_id: str, recipient_id: str) -> list[dict[str, Any]]:
    """Soft-deactivate a recipient owned by a user."""
    return await get_supabase_client().update(
        "recipients", {"is_active": False}, {"id": recipient_id, "user_id": user_id}
    )
