from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.errors import DueAPIError
from app.utils.validation import normalize_wallet_address


class LinkExternalWalletRequest(BaseModel):
    """Request to link a user-owned EVM or Starknet wallet address."""

    address: str = Field(min_length=3, max_length=128)
    network_family: Literal["evm", "starknet"] = "evm"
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
        except DueAPIError as exc:
            raise ValueError(exc.message) from exc
        if family != self.network_family:
            raise ValueError(
                f"Address prefix '{family}:' does not match network_family '{self.network_family}'."
            )
        self.address = bare
        return self


class WalletResponse(BaseModel):
    """Serialized wallet record returned by wallet endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    kind: Literal["due_vault", "external"]
    due_wallet_id: str | None
    due_vault_key_id: str | None
    address: str
    network_family: Literal["evm", "starknet"]
    is_primary: bool
    created_at: datetime
    updated_at: datetime


class WalletListResponse(BaseModel):
    """Collection envelope for user wallets."""

    wallets: list[WalletResponse]
