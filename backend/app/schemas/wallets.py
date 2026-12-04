import re
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

_EVM_RE = re.compile(r"^0x[a-fA-F0-9]{40}$")
_STARKNET_RE = re.compile(r"^0x[a-fA-F0-9]{1,64}$")


class LinkExternalWalletRequest(BaseModel):
    address: str = Field(min_length=3, max_length=128)
    network_family: Literal["evm", "starknet"] = "evm"
    set_primary: bool = False

    @model_validator(mode="after")
    def validate_address(self) -> Self:
        addr = self.address.strip()
        if addr.startswith(("evm:", "starknet:")):
            addr = addr.split(":", 1)[1]
        if self.network_family == "evm" and not _EVM_RE.match(addr):
            raise ValueError("Invalid EVM address; expected 0x followed by 40 hex characters.")
        if self.network_family == "starknet" and not _STARKNET_RE.match(addr):
            raise ValueError("Invalid Starknet address.")
        self.address = addr.lower()
        return self


class WalletResponse(BaseModel):
    id: str
    user_id: str
    kind: Literal["due_vault", "external"]
    due_wallet_id: str | None = None
    due_vault_key_id: str | None = None
    address: str
    network_family: str
    is_primary: bool = False
    created_at: str | None = None
