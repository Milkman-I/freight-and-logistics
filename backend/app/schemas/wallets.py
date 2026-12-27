import re
from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

_EVM_RE = re.compile(r"^0x[a-fA-F0-9]{40}$")
_STARKNET_RE = re.compile(r"^0x[a-fA-F0-9]{1,64}$")


class LinkExternalWalletRequest(BaseModel):
    """Request to link a user-owned EVM or Starknet wallet address."""

    address: str = Field(min_length=3, max_length=128)
    network_family: Literal["evm", "starknet"] = "evm"
    set_primary: bool = False

    @model_validator(mode="after")
    def validate_address(self) -> Self:
        """Normalize address casing/prefix and validate against network_family."""
        addr = self.address.strip()
        lower = addr.lower()
        for prefix in ("evm:", "starknet:"):
            if lower.startswith(prefix):
                family = prefix.rstrip(":")
                if family != self.network_family:
                    raise ValueError(
                        f"Address prefix '{family}:' does not match network_family "
                        f"'{self.network_family}'."
                    )
                addr = addr.split(":", 1)[1]
                break

        if self.network_family == "evm" and not _EVM_RE.match(addr):
            raise ValueError("Invalid EVM address; expected 0x followed by 40 hex characters.")
        if self.network_family == "starknet" and not _STARKNET_RE.match(addr):
            raise ValueError("Invalid Starknet address.")
        self.address = addr.lower()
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
