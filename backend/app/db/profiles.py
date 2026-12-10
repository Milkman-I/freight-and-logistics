from typing import Any

from app.clients.supabase import get_supabase_client


async def get_profile(user_id: str, *, columns: str = "*") -> dict[str, Any] | None:
    """Fetch a profile row by user ID."""
    return await get_supabase_client().fetch_one("profiles", {"id": user_id}, columns=columns)


async def get_profile_by_due_account(due_account_id: str, *, columns: str = "id") -> dict[str, Any] | None:
    """Fetch a profile row by Due account ID."""
    return await get_supabase_client().fetch_one("profiles", {"due_account_id": due_account_id}, columns=columns)


async def list_profiles(*, columns: str = "*") -> list[dict[str, Any]]:
    """List all profiles ordered newest first."""
    return await get_supabase_client().fetch_many("profiles", {}, columns=columns, order_by="created_at", desc=True)


async def update_profile(user_id: str, values: dict[str, Any]) -> list[dict[str, Any]]:
    """Update columns on a user's profile row."""
    return await get_supabase_client().update("profiles", values, {"id": user_id})
