from typing import Any

from postgrest.exceptions import APIError

from app.clients.due import DueClient, extract_items, get_due_client, require_field
from app.clients.supabase import SupabaseClient, get_supabase_client
from app.clients.vault import VaultClient
from app.core.auth import CurrentUser, require_due_account, require_verified_user
from app.core.errors import DueAPIError
from app.schemas.wallets import LinkExternalWalletRequest


async def _link_wallet_on_due(
    due: DueClient,
    due_account_id: str,
    prefixed_address: str,
) -> dict[str, Any]:
    """Link a wallet on Due, recovering an existing linked wallet on duplicate/409."""
    try:
        return await due.post(
            "/v1/wallets",
            account_id=due_account_id,
            json_body={"address": prefixed_address},
        )
    except DueAPIError as exc:
        if exc.status_code != 409 and "already" not in exc.message.lower():
            raise
        target = prefixed_address.lower()
        bare = target.split(":", 1)[-1]
        items = extract_items(await due.get("/v1/wallets", account_id=due_account_id))
        recovered = next(
            (w for w in items if str(w.get("address", "")).lower() in {target, bare}),
            None,
        )
        if not recovered:
            raise
        return recovered


async def _promote_wallet_primary(
    supabase: SupabaseClient,
    user_id: str,
    wallet_id: str,
) -> dict[str, Any]:
    """Promote an existing wallet to primary for the user."""
    await supabase.update("wallets", {"is_primary": False}, {"user_id": user_id})
    updated = await supabase.update(
        "wallets",
        {"is_primary": True},
        {"id": wallet_id, "user_id": user_id},
    )
    if not updated:
        raise DueAPIError(404, "wallet_not_found", "Wallet not found.")
    return updated[0]


def _normalize_wallet_address(raw_address: str) -> tuple[str, str]:
    addr = raw_address.strip().lower()
    if addr.startswith("starknet:"):
        return "starknet", addr.split(":", 1)[1]
    if addr.startswith("evm:"):
        return "evm", addr.split(":", 1)[1]
    return "evm", addr


async def list_wallets(
    user: CurrentUser,
    *,
    sync: bool = False,
    due: DueClient | None = None,
) -> list[dict[str, Any]]:
    """List all wallets owned by the current user, optionally syncing from Due."""
    supabase = get_supabase_client()
    if sync:
        due = due or get_due_client()
        _, due_account_id = await require_due_account(user)
        existing_rows = await supabase.fetch_many(
            "wallets",
            {"user_id": user.id},
            columns="id,due_wallet_id,address,kind",
        )
        known_due_ids = {r["due_wallet_id"] for r in existing_rows if r.get("due_wallet_id")}
        known_addrs = {str(r["address"]).lower() for r in existing_rows if r.get("address")}
        has_any = len(existing_rows) > 0

        for item in await due.paginate_items("/v1/wallets", account_id=due_account_id):
            due_wallet_id = item.get("id")
            raw_addr = item.get("address")
            if not due_wallet_id or not raw_addr:
                continue
            network_family, bare_addr = _normalize_wallet_address(str(raw_addr))
            if due_wallet_id in known_due_ids or bare_addr in known_addrs:
                continue
            await supabase.upsert_one(
                "wallets",
                {
                    "user_id": user.id,
                    "kind": "external",
                    "due_wallet_id": str(due_wallet_id),
                    "due_vault_key_id": None,
                    "address": bare_addr,
                    "network_family": network_family,
                    "is_primary": not has_any,
                },
                on_conflict="due_wallet_id",
            )
            has_any = True
            known_due_ids.add(str(due_wallet_id))
            known_addrs.add(bare_addr)

    return await supabase.fetch_many(
        "wallets",
        {"user_id": user.id},
        order_by="created_at",
    )


async def get_owned_wallet(user_id: str, wallet_id: str) -> dict[str, Any]:
    """Fetch a wallet row owned by user_id or raise 404."""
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
    supabase = get_supabase_client()
    _, due_account_id = await require_verified_user(user)

    existing = await supabase.fetch_one(
        "wallets",
        {"user_id": user.id, "kind": "due_vault"},
    )
    if existing:
        return existing

    vault = await vault_client.create_vault()
    key_id = str(require_field(vault, "id", context="create vault"))
    address = str(require_field(vault, "address", context="create vault")).lower()

    linked = await _link_wallet_on_due(due, due_account_id, f"evm:{address}")
    due_wallet_id = str(require_field(linked, "id", context="link vault wallet"))

    all_wallets = await list_wallets(user)
    is_primary = len(all_wallets) == 0

    try:
        return await supabase.upsert_one(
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
            on_conflict="due_wallet_id",
        )
    except APIError as exc:
        if exc.code == "23505":
            race_winner = await supabase.fetch_one(
                "wallets",
                {"user_id": user.id, "kind": "due_vault"},
            )
            if race_winner:
                return race_winner
        raise


async def link_external_wallet(
    user: CurrentUser,
    payload: LinkExternalWalletRequest,
    *,
    due: DueClient | None = None,
) -> dict[str, Any]:
    """Link a user-owned external Base/EVM or Starknet wallet to their Due account."""
    due = due or get_due_client()
    supabase = get_supabase_client()
    _, due_account_id = await require_verified_user(user)

    existing = await supabase.fetch_one(
        "wallets",
        {"user_id": user.id, "address": payload.address},
    )
    if existing:
        if payload.set_primary and not existing.get("is_primary"):
            return await _promote_wallet_primary(supabase, user.id, existing["id"])
        return existing

    prefixed = f"{payload.network_family}:{payload.address}"
    linked = await _link_wallet_on_due(due, due_account_id, prefixed)
    due_wallet_id = str(require_field(linked, "id", context="link external wallet"))

    all_wallets = await list_wallets(user)
    make_primary = payload.set_primary or len(all_wallets) == 0
    previous_primary = next((w for w in all_wallets if w.get("is_primary")), None)

    if make_primary and previous_primary is not None:
        await supabase.update("wallets", {"is_primary": False}, {"user_id": user.id})

    try:
        return await supabase.upsert_one(
            "wallets",
            {
                "user_id": user.id,
                "kind": "external",
                "due_wallet_id": due_wallet_id,
                "due_vault_key_id": None,
                "address": payload.address,
                "network_family": payload.network_family,
                "is_primary": make_primary,
            },
            on_conflict="due_wallet_id",
        )
    except Exception:
        if make_primary and previous_primary is not None:
            await supabase.update(
                "wallets",
                {"is_primary": True},
                {"id": previous_primary["id"], "user_id": user.id},
            )
        raise


async def get_wallet_balance(
    user: CurrentUser,
    wallet_id: str,
    *,
    due: DueClient | None = None,
) -> dict[str, Any]:
    """Fetch token balances for a linked Due wallet."""
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    wallet = await get_owned_wallet(user.id, wallet_id)
    due_wallet_id = wallet.get("due_wallet_id")
    if not due_wallet_id:
        raise DueAPIError(409, "wallet_not_linked", "Wallet is not linked to Due.")
    return await due.get(f"/v1/wallets/{due_wallet_id}/balance", account_id=due_account_id)
