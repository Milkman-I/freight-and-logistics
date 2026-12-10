from typing import Any

from app.clients.supabase import get_supabase_client


async def list_user_transfers(user_id: str, *, limit: int = 200) -> list[dict[str, Any]]:
    """List transfers for a user ordered newest first."""
    return await get_supabase_client().fetch_many("transfers", {"user_id": user_id}, order_by="created_at", desc=True, limit=limit)


async def list_outbound_transfers_since(user_id: str, since_iso: str) -> list[dict[str, Any]]:
    """List outbound transfer USD equivalents and statuses since a timestamp."""
    return await get_supabase_client().fetch_many(
        "transfers",
        {"user_id": user_id, "direction": "out"},
        columns="usd_equivalent,status",
        gte_filters={"created_at": since_iso},
    )


async def get_user_transfer(user_id: str, transfer_id: str) -> dict[str, Any] | None:
    """Fetch a transfer owned by a user."""
    return await get_supabase_client().fetch_one("transfers", {"id": transfer_id, "user_id": user_id})


async def get_transfer_by_external_id(user_id: str, external_id: str) -> dict[str, Any] | None:
    """Fetch a user's transfer by idempotent external_id."""
    return await get_supabase_client().fetch_one("transfers", {"user_id": user_id, "external_id": external_id})


async def get_transfer_by_due_id(due_transfer_id: str, *, columns: str = "*") -> dict[str, Any] | None:
    """Fetch a transfer by Due transfer ID."""
    return await get_supabase_client().fetch_one("transfers", {"due_transfer_id": due_transfer_id}, columns=columns)


async def save_transfer(row: dict[str, Any]) -> dict[str, Any]:
    """Upsert a transfer on due_transfer_id."""
    return await get_supabase_client().upsert_one("transfers", row, on_conflict="due_transfer_id")


async def update_transfer_event_time(row_id: str, occurred_at: str) -> None:
    """Update last_event_at on a transfer row."""
    await get_supabase_client().update("transfers", {"last_event_at": occurred_at}, {"id": row_id})
