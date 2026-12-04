from supabase import AsyncClient

from app.clients.supabase import (
    SupabaseClient,
    close_supabase_client,
    get_supabase_client,
)

__all__ = [
    "SupabaseClient",
    "close_supabase_admin",
    "close_supabase_client",
    "get_supabase_admin",
    "get_supabase_client",
]


async def get_supabase_admin() -> AsyncClient:
    """Return the cached async Supabase service-role client."""
    return await get_supabase_client().raw()


async def close_supabase_admin() -> None:
    """Close and clear the cached async Supabase service-role client."""
    await close_supabase_client()
