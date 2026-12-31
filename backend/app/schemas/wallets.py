from datetime import datetime
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.enums import NetworkFamily, WalletKind
from app.core.errors import InvalidInputError
from app.db.models import Wallet
from app.utils.validation import normalize_wallet_address

# --- Request Schemas ---


class LinkExternalWalletRequest(BaseModel):
    """Request to link a user-owned EVM or Starknet wallet address."""

    address: str = Field(min_length=3, max_length=128)
    network_family: NetworkFamily = NetworkFamily.EVM
    set_primary: bool = False

    @model_validator(mode="after")
    def validate_address(self) -> Self:
        """Normalize address casing/prefix and validate against network_family."""
        raw = self.address.strip()
        lower = raw.lower()
        has_prefix = lower.startswith(("evm:", "starknet:"))
        prefixed = raw if has_prefix else f"{self.network_family}:{raw}"
        try:
            family, bare = normalize_wallet_address(prefixed)
        except InvalidInputError as exc:
            raise ValueError(exc.message) from exc
        if family != self.network_family:
            raise ValueError(
                f"Address prefix '{family}:' does not match network_family '{self.network_family}'."
            )
        self.address = bare
        return self


# --- Response Schemas ---


class WalletResponse(BaseModel):
    """Serialized wallet record returned by wallet endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    kind: WalletKind
    due_wallet_id: str | None
    address: str
    network_family: NetworkFamily
    is_primary: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_wallet(cls, wallet: Wallet, *, is_primary: bool) -> Self:
        """Build a WalletResponse from a Wallet ORM row and its resolved primary flag."""
        return cls(
            id=wallet.id,
            user_id=wallet.user_id,
            kind=WalletKind(wallet.kind),
            due_wallet_id=wallet.due_wallet_id,
            address=wallet.address,
            network_family=NetworkFamily(wallet.network_family),
            is_primary=is_primary,
            created_at=wallet.created_at,
            updated_at=wallet.updated_at,
        )


class WalletListResponse(BaseModel):
    """Collection envelope for user wallets."""

    wallets: list[WalletResponse]
