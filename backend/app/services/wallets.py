from typing import Any

from app.clients.due import DueClient, get_due_client
from app.clients.supabase import get_supabase_client
from app.clients.vault import VaultClient
from app.core.auth import CurrentUser, require_due_account, require_verified_user
from app.core.errors import DueAPIError
from app.schemas.wallets import LinkExternalWalletRequest


async def list_wallets(user: CurrentUser) -> list[dict[str, Any]]:
    return await get_supabase_client().fetch_many(
        "wallets",
        {"user_id": user.id},
        order_by="created_at",
    )


async def get_owned_wallet(user_id: str, wallet_id: str) -> dict[str, Any]:
    row = await get_supabase_client().fetch_one(
        "wallets",
        {"id": wallet_id, "user_id": user_id},
    )
    if not row:
        raise DueAPIError(404, "wallet_not_found", "Wallet not found.")
    return row


async def provision_vault_wallet(
    user: CurrentUser,
    *,
    due: DueClient | None = None,
    vault_client: VaultClient | None = None,
) -> dict[str, Any]:
    """Idempotently create a Due MPC Vault and link it to the user's Due account."""
    due = due or get_due_client()
    vault_client = vault_client or VaultClient(due=due)
    sb = get_supabase_client()
    _, due_account_id = await require_verified_user(user)

    existing = await sb.fetch_one(
        "wallets",
        {"user_id": user.id, "kind": "due_vault"},
    )
    if existing:
        return existing

    vault = await vault_client.create_vault()
    key_id = str(vault["id"])
    address = str(vault["address"]).lower()

    linked = await due.post(
        "/v1/wallets",
        account_id=due_account_id,
        json_body={"address": f"evm:{address}"},
    )
    due_wallet_id = str(linked["id"])

    all_wallets = await list_wallets(user)
    is_primary = len(all_wallets) == 0

    return await sb.insert_one(
        "wallets",
        {
            "user_id": user.id,
            "kind": "due_vault",
            "due_wallet_id": due_wallet_id,
            "due_vault_key_id": key_id,
            "address": address,
            "network_family": "evm",
            "is_primary": is_primary,
        },
    )


async def link_external_wallet(
    user: CurrentUser,
    payload: LinkExternalWalletRequest,
    *,
    due: DueClient | None = None,
) -> dict[str, Any]:
    """Link a user-owned external Base/EVM or Starknet wallet to their Due account."""
    due = due or get_due_client()
    sb = get_supabase_client()
    _, due_account_id = await require_verified_user(user)

    existing = await sb.fetch_one(
        "wallets",
        {"user_id": user.id, "address": payload.address},
    )
    if existing:
        return existing

    prefixed = f"{payload.network_family}:{payload.address}"
    linked = await due.post(
        "/v1/wallets",
        account_id=due_account_id,
        json_body={"address": prefixed},
    )
    due_wallet_id = str(linked["id"])

    if payload.set_primary:
        await sb.update("wallets", {"is_primary": False}, {"user_id": user.id})

    return await sb.insert_one(
        "wallets",
        {
            "user_id": user.id,
            "kind": "external",
            "due_wallet_id": due_wallet_id,
            "due_vault_key_id": None,
            "address": payload.address,
            "network_family": payload.network_family,
            "is_primary": payload.set_primary,
        },
    )


async def get_wallet_balance(
    user: CurrentUser,
    wallet_id: str,
    *,
    due: DueClient | None = None,
) -> dict[str, Any]:
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    wallet = await get_owned_wallet(user.id, wallet_id)
    due_wallet_id = wallet.get("due_wallet_id")
    if not due_wallet_id:
        raise DueAPIError(409, "wallet_not_linked", "Wallet is not linked to Due.")
    return await due.get(f"/v1/wallets/{due_wallet_id}/balance", account_id=due_account_id)
