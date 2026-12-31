from typing import Any
from uuid import UUID

from app.clients.due import DueClient, get_due_client, require_field
from app.core.auth import get_user_profile, require_due_account, require_verified_user
from app.core.enums import WalletKind
from app.core.errors import ConflictError, NotFoundError
from app.db.models import Wallet
from app.db.wallets import (
    delete_user_wallet,
    get_user_wallet,
    get_user_wallet_by_address,
    list_user_wallets,
    promote_wallet_primary,
    save_wallet,
)
from app.schemas.auth import CurrentUser
from app.schemas.meta import JsonValue
from app.schemas.wallets import LinkExternalWalletRequest, WalletResponse


class WalletService:
    """External crypto wallet linking and balance lookup."""

    def __init__(self, due: DueClient | None = None) -> None:
        self._due = due or get_due_client()

    # --- Helpers ---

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
            items = await self._due.wallets.list(due_account_id)
            return next(
                (w for w in items if str(w.get("address", "")).lower() in {target, bare}),
                None,
            )

        return await self._due.wallets.link_or_recover(
            due_account_id,
            prefixed_address,
            recover=_recover,
        )

    # --- Public API ---

    async def list_wallets(
        self,
        user: CurrentUser,
    ) -> list[WalletResponse]:
        """List all stored wallets owned by the current active user from PostgreSQL."""
        profile = await get_user_profile(user.id)
        return [
            WalletResponse.from_wallet(w, is_primary=w.id == profile.primary_wallet_id)
            for w in await list_user_wallets(user.id)
        ]

    async def link_external_wallet(
        self,
        user: CurrentUser,
        payload: LinkExternalWalletRequest,
    ) -> WalletResponse:
        """Link a user-owned external Base/EVM or Starknet wallet to their Due account."""
        profile, due_account_id = await require_verified_user(user, due=self._due)

        existing = await get_user_wallet_by_address(user.id, payload.address)
        if existing is not None:
            if payload.set_primary and existing.id != profile.primary_wallet_id:
                promoted = await promote_wallet_primary(user.id, existing.id)
                if promoted is None:
                    raise NotFoundError("wallet_not_found", "Wallet not found.")
                return WalletResponse.from_wallet(promoted, is_primary=True)
            return WalletResponse.from_wallet(
                existing, is_primary=existing.id == profile.primary_wallet_id
            )

        prefixed = f"{payload.network_family}:{payload.address}"
        linked = await self._link_wallet_on_due(due_account_id, prefixed)
        due_wallet_id = str(require_field(linked, "id", context="link external wallet"))

        saved = await save_wallet(
            user_id=user.id,
            kind=WalletKind.EXTERNAL,
            due_wallet_id=due_wallet_id,
            address=payload.address,
            network_family=payload.network_family,
            make_primary=payload.set_primary,
        )
        is_primary = (
            payload.set_primary
            or profile.primary_wallet_id is None
            or saved.id == profile.primary_wallet_id
        )
        return WalletResponse.from_wallet(saved, is_primary=is_primary)

    async def get_wallet_balance(self, user: CurrentUser, wallet_id: UUID) -> JsonValue:
        """Fetch token balances for a linked Due wallet."""
        _, due_account_id = await require_due_account(user)
        wallet = await self.get_owned_wallet(user.id, wallet_id)
        if not wallet.due_wallet_id:
            raise ConflictError("wallet_not_linked", "Wallet is not linked to Due.")
        return await self._due.wallets.get_balance(due_account_id, wallet.due_wallet_id)

    async def set_primary_wallet(self, user: CurrentUser, wallet_id: UUID) -> WalletResponse:
        """Promote an existing owned wallet to the user's primary wallet."""
        await get_user_profile(user.id)
        promoted = await promote_wallet_primary(user.id, wallet_id)
        if promoted is None:
            raise NotFoundError("wallet_not_found", "Wallet not found.")
        return WalletResponse.from_wallet(promoted, is_primary=True)

    async def delete_wallet(self, user: CurrentUser, wallet_id: UUID) -> WalletResponse:
        """Remove a stored wallet from the user's account, promoting another if primary."""
        profile = await get_user_profile(user.id)
        deleted = await delete_user_wallet(user.id, wallet_id)
        if deleted is None:
            raise NotFoundError("wallet_not_found", "Wallet not found.")
        return WalletResponse.from_wallet(
            deleted, is_primary=deleted.id == profile.primary_wallet_id
        )


def get_wallet_service() -> WalletService:
    """FastAPI dependency provider for WalletService."""
    return WalletService()
