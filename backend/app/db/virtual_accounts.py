from typing import Any

from app.clients.supabase import get_supabase_client


async def list_user_virtual_accounts(user_id: str) -> list[dict[str, Any]]:
    """List all virtual accounts for a user ordered by creation time."""
    return await get_supabase_client().fetch_many(
        "virtual_accounts", {"user_id": user_id}, order_by="created_at"
    )


async def get_user_virtual_account(user_id: str, va_id: str) -> dict[str, Any] | None:
    """Fetch a virtual account owned by a user."""
    return await get_supabase_client().fetch_one(
        "virtual_accounts", {"id": va_id, "user_id": user_id}
    )


async def get_virtual_account_by_due_id(
    due_va_id: str, *, columns: str = "wallet_id"
) -> dict[str, Any] | None:
    """Fetch a virtual account by its Due virtual account ID."""
    return await get_supabase_client().fetch_one(
        "virtual_accounts", {"due_va_id": due_va_id}, columns=columns
    )


async def find_active_virtual_account(filters: dict[str, Any]) -> dict[str, Any] | None:
    """Return an existing pending or active virtual account matching filters."""
    rows = await get_supabase_client().fetch_many(
        "virtual_accounts",
        filters,
        in_filters={"status": ["pending", "active"]},
        order_by="created_at",
        limit=1,
    )
    return rows[0] if rows else None


async def save_virtual_account(row: dict[str, Any]) -> dict[str, Any]:
    """Upsert a virtual account on due_va_key."""
    return await get_supabase_client().upsert_one("virtual_accounts", row, on_conflict="due_va_key")


async def deactivate_virtual_account(user_id: str, va_id: str) -> list[dict[str, Any]]:
    """Mark a user's virtual account as deactivated."""
    return await get_supabase_client().update(
        "virtual_accounts", {"status": "deactivated"}, {"id": va_id, "user_id": user_id}
    )
