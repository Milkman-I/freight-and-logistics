from typing import Any

from pydantic import BaseModel

type JsonValue = dict[str, Any] | list[Any] | str | int | float | bool | None


class RuntimeConfigResponse(BaseModel):
    """Non-secret runtime configuration exposed to the frontend."""

    default_settlement_rail: str
    default_settlement_currency: str
    default_payout_rail: str
    default_payout_currency: str
    is_sandbox: bool
    enable_sandbox_tools: bool
