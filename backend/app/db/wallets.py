from typing import Any

from app.clients.supabase import get_supabase_client
from app.core.errors import DueAPIError


async def list_user_wallets(user_id: str, *, columns: str = "*") -> list[dict[str, Any]]:
    """List all wallets owned by a user ordered by creation time."""
    return await get_supabase_client().fetch_many(
        "wallets", {"user_id": user_id}, columns=columns, order_by="created_at"
    )


async def get_user_wallet(user_id: str, wallet_id: str) -> dict[str, Any] | None:
    """Fetch a single wallet owned by a user."""
    return await get_supabase_client().fetch_one("wallets", {"id": wallet_id, "user_id": user_id})


async def get_user_vault_wallet(user_id: str) -> dict[str, Any] | None:
    """Fetch the user's Due MPC Vault wallet if provisioned."""
    return await get_supabase_client().fetch_one(
        "wallets", {"user_id": user_id, "kind": "due_vault"}
    )


async def get_user_wallet_by_address(user_id: str, address: str) -> dict[str, Any] | None:
    """Fetch a user's wallet by normalized address."""
    return await get_supabase_client().fetch_one(
        "wallets", {"user_id": user_id, "address": address}
    )


async def get_user_wallet_by_due_id(
    user_id: str, due_wallet_id: str, *, columns: str = "id"
) -> dict[str, Any] | None:
    """Fetch a user's wallet by its Due wallet ID."""
    return await get_supabase_client().fetch_one(
        "wallets", {"user_id": user_id, "due_wallet_id": due_wallet_id}, columns=columns
    )


async def get_wallet_kind(wallet_id: str) -> str | None:
    """Return the wallet kind ('due_vault' or 'external') for a wallet ID."""
    row = await get_supabase_client().fetch_one("wallets", {"id": wallet_id}, columns="kind")
    return str(row["kind"]) if row and row.get("kind") else None


async def save_wallet(row: dict[str, Any]) -> dict[str, Any]:
    """Upsert a wallet record on due_wallet_id."""
    return await get_supabase_client().upsert_one("wallets", row, on_conflict="due_wallet_id")


async def clear_primary_wallets(user_id: str) -> None:
    """Clear is_primary on all wallets owned by a user."""
    await get_supabase_client().update("wallets", {"is_primary": False}, {"user_id": user_id})


async def set_wallet_primary(
    user_id: str, wallet_id: str, *, is_primary: bool = True
) -> list[dict[str, Any]]:
    """Set is_primary on a specific user wallet."""
    return await get_supabase_client().update(
        "wallets", {"is_primary": is_primary}, {"id": wallet_id, "user_id": user_id}
    )


async def promote_wallet_primary(user_id: str, wallet_id: str) -> dict[str, Any]:
    """Promote an existing wallet to primary for the user."""
    existing = await get_user_wallet(user_id, wallet_id)
    if not existing:
        raise DueAPIError(404, "wallet_not_found", "Wallet not found.")
    await clear_primary_wallets(user_id)
    updated = await set_wallet_primary(user_id, wallet_id, is_primary=True)
    if not updated:
        raise DueAPIError(404, "wallet_not_found", "Wallet not found.")
    return updated[0]
