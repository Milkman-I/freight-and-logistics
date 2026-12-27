import logging
from typing import Any, cast
from uuid import UUID

from app.clients.due import DueClient, get_due_client, require_field
from app.clients.vault import VaultClient
from app.config import Settings, get_settings
from app.core.auth import require_due_account, require_verified_user
from app.core.due_errors import DueErrorCode
from app.core.enums import NetworkFamily, WalletKind
from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.db.models import Wallet
from app.db.wallets import (
    get_user_vault_wallet,
    get_user_wallet,
    get_user_wallet_by_address,
    list_user_wallets,
    promote_wallet_primary,
    save_wallet,
)
from app.schemas.auth import CurrentUser
from app.schemas.meta import JsonValue
from app.schemas.wallets import LinkExternalWalletRequest, WalletResponse
from app.utils.validation import normalize_wallet_address

logger = logging.getLogger(__name__)


class WalletService:
    """Due MPC Vault and external crypto wallet management."""

    def __init__(
        self,
        due: DueClient | None = None,
        vault_client: VaultClient | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._due = due or get_due_client()
        self._settings = settings or get_settings()
        self._vault = vault_client or VaultClient(due=self._due, settings=self._settings)

    @staticmethod
    async def get_owned_wallet(user_id: UUID, wallet_id: UUID) -> Wallet:
        """Fetch a wallet row owned by user_id or raise 404."""
        row = await get_user_wallet(user_id, wallet_id)
        if row is None:
            raise NotFoundError("wallet_not_found", "Wallet not found.")
        return row

    async def _link_wallet_on_due(
        self,
        due_account_id: str,
        prefixed_address: str,
    ) -> dict[str, Any]:
        """Link a wallet on Due, recovering an existing linked wallet across pages on 409."""
        target = prefixed_address.lower()
        bare = target.split(":", 1)[-1]

        async def _recover() -> dict[str, Any] | None:
            items = await self._due.paginate_items("/v1/wallets", account_id=due_account_id)
            return next(
                (w for w in items if str(w.get("address", "")).lower() in {target, bare}),
                None,
            )

        return await self._due.post_or_recover(
            "/v1/wallets",
            json_body={"address": prefixed_address},
            conflict_codes=(DueErrorCode.WALLET_ALREADY_EXISTS,),
            recover=_recover,
            account_id=due_account_id,
        )

    async def list_wallets(
        self,
        user: CurrentUser,
        *,
        sync: bool = False,
    ) -> list[WalletResponse]:
        """List all wallets owned by the current user, optionally syncing from Due."""
        if sync:
            _, due_account_id = await require_due_account(user)
            existing_rows = await list_user_wallets(user.id)
            known_due_ids = {r.due_wallet_id for r in existing_rows if r.due_wallet_id}
            known_addrs = {r.address.lower() for r in existing_rows if r.address}
            has_any = len(existing_rows) > 0

            for item in await self._due.paginate_items("/v1/wallets", account_id=due_account_id):
                raw_id = item.get("id")
                raw_addr = item.get("address")
                if not raw_id or not raw_addr:
                    continue
                due_wallet_id = str(raw_id)
                try:
                    network_family, bare_addr = normalize_wallet_address(str(raw_addr))
                except InvalidInputError:
                    logger.warning(
                        "Skipping Due wallet %s with unsupported address format %r",
                        due_wallet_id,
                        raw_addr,
                    )
                    continue
                if due_wallet_id in known_due_ids or bare_addr in known_addrs:
                    continue
                await save_wallet(
                    user_id=user.id,
                    kind=WalletKind.EXTERNAL,
                    due_wallet_id=due_wallet_id,
                    due_vault_key_id=None,
                    address=bare_addr,
                    network_family=network_family,
                    make_primary=not has_any,
                )
                has_any = True
                known_due_ids.add(due_wallet_id)
                known_addrs.add(bare_addr)

        return [WalletResponse.model_validate(w) for w in await list_user_wallets(user.id)]

    async def create_vault_wallet(self, user: CurrentUser) -> WalletResponse:
        """Idempotently create a Due MPC Vault and link it to the user's Due account."""
        _, due_account_id = await require_verified_user(user, due=self._due)

        existing = await get_user_vault_wallet(user.id)
        if existing is not None:
            return WalletResponse.model_validate(existing)

        vault = await self._vault.create_vault()
        key_id = str(require_field(vault, "id", context="create vault"))
        address = str(require_field(vault, "address", context="create vault")).lower()

        linked = await self._link_wallet_on_due(due_account_id, f"evm:{address}")
        due_wallet_id = str(require_field(linked, "id", context="link vault wallet"))

        all_wallets = await list_user_wallets(user.id)
        is_primary = len(all_wallets) == 0

        try:
            saved = await save_wallet(
                user_id=user.id,
                kind=WalletKind.DUE_VAULT,
                due_wallet_id=due_wallet_id,
                due_vault_key_id=key_id,
                address=address,
                network_family=NetworkFamily.EVM,
                make_primary=is_primary,
            )
            return WalletResponse.model_validate(saved)
        except ConflictError:
            race_winner = await get_user_vault_wallet(user.id)
            if race_winner is not None:
                return WalletResponse.model_validate(race_winner)
            if is_primary:
                retried = await save_wallet(
                    user_id=user.id,
                    kind=WalletKind.DUE_VAULT,
                    due_wallet_id=due_wallet_id,
                    due_vault_key_id=key_id,
                    address=address,
                    network_family=NetworkFamily.EVM,
                    make_primary=False,
                )
                return WalletResponse.model_validate(retried)
            raise

    async def link_external_wallet(
        self,
        user: CurrentUser,
        payload: LinkExternalWalletRequest,
    ) -> WalletResponse:
        """Link a user-owned external Base/EVM or Starknet wallet to their Due account."""
        _, due_account_id = await require_verified_user(user, due=self._due)

        existing = await get_user_wallet_by_address(user.id, payload.address)
        if existing is not None:
            if payload.set_primary and not existing.is_primary:
                promoted = await promote_wallet_primary(user.id, existing.id)
                if promoted is None:
                    raise NotFoundError("wallet_not_found", "Wallet not found.")
                return WalletResponse.model_validate(promoted)
            return WalletResponse.model_validate(existing)

        prefixed = f"{payload.network_family}:{payload.address}"
        linked = await self._link_wallet_on_due(due_account_id, prefixed)
        due_wallet_id = str(require_field(linked, "id", context="link external wallet"))

        all_wallets = await list_user_wallets(user.id)
        make_primary = payload.set_primary or len(all_wallets) == 0

        saved = await save_wallet(
            user_id=user.id,
            kind=WalletKind.EXTERNAL,
            due_wallet_id=due_wallet_id,
            due_vault_key_id=None,
            address=payload.address,
            network_family=payload.network_family,
            make_primary=make_primary,
        )
        return WalletResponse.model_validate(saved)

    async def get_wallet_balance(self, user: CurrentUser, wallet_id: UUID) -> JsonValue:
        """Fetch token balances for a linked Due wallet."""
        _, due_account_id = await require_due_account(user)
        wallet = await self.get_owned_wallet(user.id, wallet_id)
        if not wallet.due_wallet_id:
            raise ConflictError("wallet_not_linked", "Wallet is not linked to Due.")
        return cast(
            JsonValue,
            await self._due.get(
                f"/v1/wallets/{wallet.due_wallet_id}/balance",
                account_id=due_account_id,
            ),
        )


def get_wallet_service() -> WalletService:
    """FastAPI dependency provider for WalletService."""
    return WalletService()
