from collections.abc import Awaitable, Callable
from typing import Any, Self

from app.clients.due.http import DueHttp, extract_items, require_field
from app.clients.due.resources import (
    AccountsApi,
    FxApi,
    KycApi,
    MetaApi,
    RecipientsApi,
    SandboxApi,
    TransfersApi,
    VirtualAccountsApi,
    WalletsApi,
    WebhooksApi,
)
from app.config import Settings, get_settings
from app.core.due_errors import DueErrorCode
from app.schemas.meta import JsonValue


class DueClient:
    """Two-layer Due Network API client: clean HTTP verbs + typed domain namespaces."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self.http = DueHttp(
            base_url=self._settings.due_api_url,
            api_key=self._settings.due_api_key,
            timeout_seconds=self._settings.due_http_timeout_seconds,
            connect_timeout_seconds=self._settings.due_http_connect_timeout_seconds,
        )
        self.fx_http = DueHttp(
            base_url=self._settings.due_fx_url,
            api_key=None,
            timeout_seconds=self._settings.due_http_timeout_seconds,
            connect_timeout_seconds=self._settings.due_http_connect_timeout_seconds,
        )

        self.accounts = AccountsApi(self.http)
        self.kyc = KycApi(self.http)
        self.wallets = WalletsApi(self.http)
        self.virtual_accounts = VirtualAccountsApi(self.http)
        self.recipients = RecipientsApi(self.http)
        self.transfers = TransfersApi(self.http)
        self.webhooks = WebhooksApi(self.http)
        self.meta = MetaApi(self.http)
        self.fx = FxApi(self.fx_http)
        self.sandbox = SandboxApi(self.http)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        """Close underlying HTTP connection pools."""
        await self.http.aclose()
        await self.fx_http.aclose()

    # --- Direct HTTP Verbs ---

    async def get(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        account_id: str | None = None,
    ) -> JsonValue:
        """Send an authenticated GET request to Due."""
        return await self.http.get(path, params=params, account_id=account_id)

    async def post(
        self,
        path: str,
        *,
        json: Any = None,
        params: dict[str, Any] | None = None,
        account_id: str | None = None,
    ) -> JsonValue:
        """Send an authenticated POST request to Due."""
        return await self.http.post(path, json=json, params=params, account_id=account_id)

    async def put(
        self,
        path: str,
        *,
        json: Any = None,
        params: dict[str, Any] | None = None,
        account_id: str | None = None,
    ) -> JsonValue:
        """Send an authenticated PUT request to Due."""
        return await self.http.put(path, json=json, params=params, account_id=account_id)

    async def patch(
        self,
        path: str,
        *,
        json: Any = None,
        params: dict[str, Any] | None = None,
        account_id: str | None = None,
    ) -> JsonValue:
        """Send an authenticated PATCH request to Due."""
        return await self.http.patch(path, json=json, params=params, account_id=account_id)

    async def delete(self, path: str, *, account_id: str | None = None) -> JsonValue:
        """Send an authenticated DELETE request to Due."""
        return await self.http.delete(path, account_id=account_id)

    async def paginate(
        self,
        path: str,
        *,
        key: str = "items",
        params: dict[str, Any] | None = None,
        account_id: str | None = None,
        max_pages: int = 20,
    ) -> list[dict[str, Any]]:
        """Paginate a cursor-paginated Due list endpoint."""
        return await self.http.paginate(
            path, key=key, params=params, account_id=account_id, max_pages=max_pages
        )

    async def post_or_recover(
        self,
        path: str,
        *,
        json: Any,
        conflict_codes: tuple[DueErrorCode, ...],
        recover: Callable[[], Awaitable[dict[str, Any] | None]],
        account_id: str | None = None,
    ) -> dict[str, Any]:
        """POST to Due, recovering an existing resource on matching conflict errors."""
        return await self.http.post_or_recover(
            path,
            json=json,
            conflict_codes=conflict_codes,
            recover=recover,
            account_id=account_id,
        )


# --- Singleton Lifecycle ---


_due_client: DueClient | None = None


def get_due_client() -> DueClient:
    """Return the shared pooled DueClient instance."""
    global _due_client
    if _due_client is None:
        _due_client = DueClient()
    return _due_client


async def close_due_client() -> None:
    """Close and clear the shared DueClient HTTP connection pools."""
    global _due_client
    if _due_client is not None:
        await _due_client.aclose()
        _due_client = None


__all__ = [
    "DueClient",
    "DueHttp",
    "close_due_client",
    "extract_items",
    "get_due_client",
    "require_field",
]
