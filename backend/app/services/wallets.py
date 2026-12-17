from typing import Any

from postgrest.exceptions import APIError

from app.clients.due import DueClient, extract_items, get_due_client, require_field
from app.clients.vault import VaultClient
from app.core.auth import CurrentUser, require_due_account, require_verified_user
from app.core.due_errors import DueErrorCode, is_due_conflict
from app.core.errors import DueAPIError
from app.db.wallets import (
    clear_primary_wallets,
    get_user_vault_wallet,
    get_user_wallet,
    get_user_wallet_by_address,
    list_user_wallets,
    promote_wallet_primary,
    save_wallet,
    set_wallet_primary,
)
from app.schemas.wallets import LinkExternalWalletRequest
from app.utils.validation import normalize_wallet_address


async def _link_wallet_on_due(
    due: DueClient, due_account_id: str, prefixed_address: str
) -> dict[str, Any]:
    """Link a wallet on Due, recovering an existing linked wallet on duplicate/409."""
    try:
        return await due.post(
            "/v1/wallets",
            account_id=due_account_id,
            json_body={"address": prefixed_address},
        )
    except DueAPIError as exc:
        if not is_due_conflict(exc, DueErrorCode.WALLET_ALREADY_EXISTS):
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


async def list_wallets(
    user: CurrentUser, *, sync: bool = False, due: DueClient | None = None
) -> list[dict[str, Any]]:
    """List all wallets owned by the current user, optionally syncing from Due."""
    if sync:
        due = due or get_due_client()
        _, due_account_id = await require_due_account(user)
        existing_rows = await list_user_wallets(user.id, columns="id,due_wallet_id,address,kind")
        known_due_ids = {r["due_wallet_id"] for r in existing_rows if r.get("due_wallet_id")}
        known_addrs = {str(r["address"]).lower() for r in existing_rows if r.get("address")}
        has_any = len(existing_rows) > 0

        for item in await due.paginate_items("/v1/wallets", account_id=due_account_id):
            due_wallet_id = item.get("id")
            raw_addr = item.get("address")
            if not due_wallet_id or not raw_addr:
                continue
            network_family, bare_addr = normalize_wallet_address(str(raw_addr))
            if due_wallet_id in known_due_ids or bare_addr in known_addrs:
                continue
            await save_wallet(
                {
                    "user_id": user.id,
                    "kind": "external",
                    "due_wallet_id": str(due_wallet_id),
                    "due_vault_key_id": None,
                    "address": bare_addr,
                    "network_family": network_family,
                    "is_primary": not has_any,
                }
            )
            has_any = True
            known_due_ids.add(str(due_wallet_id))
            known_addrs.add(bare_addr)

    return await list_user_wallets(user.id)


async def get_owned_wallet(user_id: str, wallet_id: str) -> dict[str, Any]:
    """Fetch a wallet row owned by user_id or raise 404."""
    row = await get_user_wallet(user_id, wallet_id)
    if not row:
        raise DueAPIError(404, "wallet_not_found", "Wallet not found.")
    return row


async def create_vault_wallet(
    user: CurrentUser, *, due: DueClient | None = None, vault_client: VaultClient | None = None
) -> dict[str, Any]:
    """Idempotently create a Due MPC Vault and link it to the user's Due account."""
    due = due or get_due_client()
    vault_client = vault_client or VaultClient(due=due)
    _, due_account_id = await require_verified_user(user)

    existing = await get_user_vault_wallet(user.id)
    if existing:
        return existing

    vault = await vault_client.create_vault()
    key_id = str(require_field(vault, "id", context="create vault"))
    address = str(require_field(vault, "address", context="create vault")).lower()

    linked = await _link_wallet_on_due(due, due_account_id, f"evm:{address}")
    due_wallet_id = str(require_field(linked, "id", context="link vault wallet"))

    all_wallets = await list_user_wallets(user.id, columns="id,is_primary")
    is_primary = len(all_wallets) == 0

    try:
        return await save_wallet(
            {
                "user_id": user.id,
                "kind": "due_vault",
                "due_wallet_id": due_wallet_id,
                "due_vault_key_id": key_id,
                "address": address,
                "network_family": "evm",
                "is_primary": is_primary,
            }
        )
    except APIError as exc:
        if exc.code == "23505":
            race_winner = await get_user_vault_wallet(user.id)
            if race_winner:
                return race_winner
        raise


async def link_external_wallet(
    user: CurrentUser, payload: LinkExternalWalletRequest, *, due: DueClient | None = None
) -> dict[str, Any]:
    """Link a user-owned external Base/EVM or Starknet wallet to their Due account."""
    due = due or get_due_client()
    _, due_account_id = await require_verified_user(user)

    existing = await get_user_wallet_by_address(user.id, payload.address)
    if existing:
        if payload.set_primary and not existing.get("is_primary"):
            return await promote_wallet_primary(user.id, existing["id"])
        return existing

    prefixed = f"{payload.network_family}:{payload.address}"
    linked = await _link_wallet_on_due(due, due_account_id, prefixed)
    due_wallet_id = str(require_field(linked, "id", context="link external wallet"))

    all_wallets = await list_user_wallets(user.id, columns="id,is_primary")
    make_primary = payload.set_primary or len(all_wallets) == 0
    previous_primary = next((w for w in all_wallets if w.get("is_primary")), None)

    if make_primary and previous_primary is not None:
        await clear_primary_wallets(user.id)

    try:
        return await save_wallet(
            {
                "user_id": user.id,
                "kind": "external",
                "due_wallet_id": due_wallet_id,
                "due_vault_key_id": None,
                "address": payload.address,
                "network_family": payload.network_family,
                "is_primary": make_primary,
            }
        )
    except Exception:
        if make_primary and previous_primary is not None:
            await set_wallet_primary(user.id, previous_primary["id"], is_primary=True)
        raise


async def get_wallet_balance(
    user: CurrentUser, wallet_id: str, *, due: DueClient | None = None
) -> dict[str, Any]:
    """Fetch token balances for a linked Due wallet."""
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    wallet = await get_owned_wallet(user.id, wallet_id)
    due_wallet_id = wallet.get("due_wallet_id")
    if not due_wallet_id:
        raise DueAPIError(409, "wallet_not_linked", "Wallet is not linked to Due.")
    return await due.get(f"/v1/wallets/{due_wallet_id}/balance", account_id=due_account_id)
