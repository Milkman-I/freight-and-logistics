import asyncio
import logging
import math
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any, Self

import httpx

from app.config import Settings, get_settings
from app.core.due_errors import DueErrorCode, is_due_conflict
from app.core.errors import DueUpstreamError, ServiceUnavailableError

logger = logging.getLogger(__name__)


def _parse_retry_after(header_value: str | None, attempt: int) -> float:
    """Parse an HTTP Retry-After header (seconds or HTTP-date), clamped to [0.0, 5.0]."""
    raw = (header_value or "").strip()
    if raw:
        try:
            seconds = float(raw)
        except ValueError:
            try:
                dt = parsedate_to_datetime(raw)
            except (TypeError, ValueError, OverflowError):
                dt = None
            if dt is not None:
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=UTC)
                delta = (dt - datetime.now(UTC)).total_seconds()
                return max(0.0, min(delta, 5.0))
        else:
            if math.isfinite(seconds):
                return max(0.0, min(seconds, 5.0))
    return min(0.25 * (2**attempt), 5.0)


# --- Response Helpers ---


def require_field(obj: Any, key: str, *, context: str) -> Any:
    """Return required field from a Due API dict response or raise 502."""
    if not isinstance(obj, dict) or obj.get(key) in (None, ""):
        raise DueUpstreamError(
            502,
            "due_malformed_response",
            f"Due API response missing '{key}' ({context}).",
        )
    return obj[key]


def extract_items(raw: Any, key: str = "items") -> list[dict[str, Any]]:
    """Normalize a Due list or paginated dict response into a list of dicts."""
    if isinstance(raw, list):
        items = raw
    elif isinstance(raw, dict):
        items = raw.get(key) or []
    else:
        items = []
    return [item for item in items if isinstance(item, dict)]


# --- Client ---


class DueClient:
    """Async HTTP client wrapping Due /v1, /fx, and /dev endpoints."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(30.0, connect=10.0),
                limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
            )
        return self._client

    def _headers(self, *, account_id: str | None = None, with_auth: bool = True) -> dict[str, str]:
        headers: dict[str, str] = {"Accept": "application/json"}
        if with_auth:
            key = self._settings.due_api_key.strip()
            if not key:
                raise ServiceUnavailableError(
                    "due_not_configured", "DUE_API_KEY is not configured."
                )
            headers["Authorization"] = f"Bearer {key}"
        if account_id:
            headers["Due-Account-Id"] = account_id
        return headers

    def _raise_for_response(self, res: httpx.Response) -> None:
        if res.is_success:
            return
        try:
            body = res.json()
        except ValueError:
            body = {"message": res.text or f"HTTP {res.status_code}"}

        if not isinstance(body, dict):
            body = {"message": str(body)}

        code = str(body.get("code") or body.get("dueCode") or "due_api_error")
        message = str(body.get("message") or f"Due API error ({res.status_code})")
        data = body.get("data")
        fields = data if isinstance(data, dict) else None
        request_id = body.get("requestId")

        # Never forward an upstream Due 401 as 401 to the client (it would log out the user).
        status_code = 502 if res.status_code == 401 else res.status_code
        if res.status_code == 401 and code == "due_api_error":
            code = "due_upstream_unauthorized"

        raise DueUpstreamError(
            status_code=status_code,
            code=code,
            message=message,
            fields=fields,
            request_id=str(request_id) if request_id else None,
            raw=body,
        )

    async def aclose(self) -> None:
        """Close the underlying HTTPX connection pool."""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
        self._client = None

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        account_id: str | None = None,
        base_url: str | None = None,
        with_auth: bool = True,
    ) -> Any:
        """Send an HTTP request to Due and return parsed JSON."""
        root = (base_url or self._settings.due_api_url).rstrip("/")
        headers = self._headers(account_id=account_id, with_auth=with_auth)
        clean_params = {k: v for k, v in (params or {}).items() if v is not None}
        url = f"{root}/{path.lstrip('/')}"
        res: httpx.Response | None = None
        for attempt in range(4):
            try:
                res = await self._get_client().request(
                    method,
                    url,
                    headers=headers,
                    params=clean_params or None,
                    json=json_body,
                )
            except httpx.TimeoutException as exc:
                raise DueUpstreamError(504, "due_timeout", "Due API request timed out.") from exc
            except httpx.HTTPError as exc:
                raise DueUpstreamError(
                    502, "due_network_error", "Failed to reach Due API."
                ) from exc

            if res.status_code != 429 or attempt == 3:
                break
            await asyncio.sleep(_parse_retry_after(res.headers.get("Retry-After"), attempt))

        if res is None:
            raise DueUpstreamError(502, "due_network_error", "Failed to reach Due API.")

        self._raise_for_response(res)
        if not res.content:
            return {}
        try:
            return res.json()
        except ValueError as exc:
            raise DueUpstreamError(
                502, "due_invalid_json", "Due API returned non-JSON response."
            ) from exc

    async def get(
        self, path: str, *, params: dict[str, Any] | None = None, account_id: str | None = None
    ) -> Any:
        """Send an authenticated GET request to Due /v1."""
        return await self.request("GET", path, params=params, account_id=account_id)

    async def post(
        self,
        path: str,
        *,
        json_body: Any = None,
        params: dict[str, Any] | None = None,
        account_id: str | None = None,
    ) -> Any:
        """Send an authenticated POST request to Due /v1."""
        return await self.request(
            "POST", path, params=params, json_body=json_body, account_id=account_id
        )

    async def post_or_recover(
        self,
        path: str,
        *,
        json_body: Any,
        conflict_codes: tuple[DueErrorCode, ...],
        recover: Callable[[], Awaitable[dict[str, Any] | None]],
        account_id: str | None = None,
    ) -> dict[str, Any]:
        """POST to Due, recovering an existing resource on matching conflict errors."""
        try:
            resp = await self.post(path, json_body=json_body, account_id=account_id)
        except DueUpstreamError as exc:
            if not is_due_conflict(exc, *conflict_codes):
                raise
            recovered = await recover()
            if recovered is not None:
                return recovered
            raise
        if not isinstance(resp, dict):
            raise DueUpstreamError(
                502,
                "due_malformed_response",
                f"Due API response from POST {path} must be a JSON object.",
            )
        return resp

    async def delete(self, path: str, *, account_id: str | None = None) -> Any:
        """Send an authenticated DELETE request to Due /v1."""
        return await self.request("DELETE", path, account_id=account_id)

    async def paginate_items(
        self,
        path: str,
        *,
        key: str = "items",
        params: dict[str, Any] | None = None,
        account_id: str | None = None,
        max_pages: int = 20,
    ) -> list[dict[str, Any]]:
        """Fetch all pages of a Due list endpoint using cursor pagination."""
        results: list[dict[str, Any]] = []
        cursor: str | None = None
        seen_cursors: set[str] = set()
        for _ in range(max_pages):
            page_params = dict(params or {})
            if cursor:
                page_params["next"] = cursor
            raw = await self.get(path, params=page_params or None, account_id=account_id)
            results.extend(extract_items(raw, key=key))
            next_cursor = raw.get("next") if isinstance(raw, dict) else None
            if not next_cursor:
                cursor = None
                break
            cursor_str = str(next_cursor)
            if cursor_str in seen_cursors:
                logger.warning(
                    "Due pagination returned repeated cursor %r on %s; stopping",
                    cursor_str,
                    path,
                )
                break
            seen_cursors.add(cursor_str)
            cursor = cursor_str
        else:
            if cursor:
                logger.warning("Due pagination truncated after %s pages on %s", max_pages, path)
        return results

    async def fx_get(self, path: str, *, params: dict[str, Any] | None = None) -> Any:
        """Send a public GET request to Due /fx."""
        return await self.request(
            "GET",
            path,
            params=params,
            base_url=self._settings.due_fx_url,
            with_auth=False,
        )

    async def fx_post(self, path: str, *, json_body: Any = None) -> Any:
        """Send a public POST request to Due /fx."""
        return await self.request(
            "POST",
            path,
            json_body=json_body,
            base_url=self._settings.due_fx_url,
            with_auth=False,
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
    """Close and clear the shared DueClient HTTP connection pool."""
    global _due_client
    if _due_client is not None:
        await _due_client.aclose()
        _due_client = None
