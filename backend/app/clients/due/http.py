import asyncio
import logging
import math
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any, Self, cast

import httpx

from app.core.due_errors import DueErrorCode, is_due_conflict
from app.core.errors import DueUpstreamError, ServiceUnavailableError
from app.schemas.meta import JsonValue

logger = logging.getLogger(__name__)


# --- HTTP Transport ---


class DueHttp:
    """Async HTTP transport for Due APIs with auth headers, 429 retry, and error translation."""

    HTTP_TIMEOUT = httpx.Timeout(30.0, connect=10.0)
    HTTP_LIMITS = httpx.Limits(max_connections=100, max_keepalive_connections=20)
    MAX_429_ATTEMPTS = 4
    BASE_RETRY_DELAY_SECONDS = 0.25
    MAX_RETRY_DELAY_SECONDS = 5.0
    DEFAULT_MAX_PAGES = 20

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str | None = None,
        timeout_seconds: float = 30.0,
        connect_timeout_seconds: float = 10.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = httpx.Timeout(timeout_seconds, connect=connect_timeout_seconds)
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    # --- Retry & Response Helpers ---

    @classmethod
    def _clamp_delay(cls, seconds: float) -> float:
        return max(0.0, min(seconds, cls.MAX_RETRY_DELAY_SECONDS))

    @staticmethod
    def _parse_retry_after_seconds(raw: str) -> float | None:
        """Parse Retry-After as float seconds or an HTTP-date relative to now."""
        try:
            seconds = float(raw)
            return seconds if math.isfinite(seconds) else None
        except ValueError:
            pass

        try:
            dt = parsedate_to_datetime(raw)
        except (TypeError, ValueError, OverflowError):
            return None
        if dt is None:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return (dt - datetime.now(UTC)).total_seconds()

    @classmethod
    def _parse_retry_after(cls, header_value: str | None, attempt: int) -> float:
        """Return bounded retry delay using Retry-After when valid, else exponential backoff."""
        raw = (header_value or "").strip()
        if raw:
            parsed = cls._parse_retry_after_seconds(raw)
            if parsed is not None:
                return cls._clamp_delay(parsed)
        return min(cls.BASE_RETRY_DELAY_SECONDS * (2**attempt), cls.MAX_RETRY_DELAY_SECONDS)

    @staticmethod
    def require_field(obj: Any, key: str, *, context: str) -> Any:
        """Return required field from a Due API dict response or raise 502."""
        if not isinstance(obj, dict) or obj.get(key) in (None, ""):
            raise DueUpstreamError(
                502,
                "due_malformed_response",
                f"Due API response missing '{key}' ({context}).",
            )
        return obj[key]

    @staticmethod
    def extract_items(raw: Any, key: str = "items") -> list[dict[str, Any]]:
        """Normalize a Due list or paginated dict response into a list of dicts."""
        if isinstance(raw, list):
            items = raw
        elif isinstance(raw, dict):
            items = raw.get(key) or []
        else:
            items = []
        return [item for item in items if isinstance(item, dict)]

    # --- Internal Transport ---

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=self._timeout, limits=self.HTTP_LIMITS)
        return self._client

    def _headers(self, *, account_id: str | None = None) -> dict[str, str]:
        headers: dict[str, str] = {"Accept": "application/json"}
        if self._api_key is not None:
            key = self._api_key.strip()
            if not key:
                raise ServiceUnavailableError(
                    "due_not_configured", "DUE_API_KEY is not configured."
                )
            headers["Authorization"] = f"Bearer {key}"
        if account_id:
            headers["Due-Account-Id"] = account_id
        return headers

    @staticmethod
    def _raise_for_response(res: httpx.Response) -> None:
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

    @staticmethod
    def _decode_json(res: httpx.Response) -> JsonValue:
        if not res.content:
            return {}
        try:
            return cast(JsonValue, res.json())
        except ValueError as exc:
            raise DueUpstreamError(
                502, "due_invalid_json", "Due API returned non-JSON response."
            ) from exc

    @staticmethod
    def _require_object(resp: JsonValue, *, method: str, path: str) -> dict[str, Any]:
        if not isinstance(resp, dict):
            raise DueUpstreamError(
                502,
                "due_malformed_response",
                f"Due API response from {method} {path} must be a JSON object.",
            )
        return resp

    async def _send_with_retry(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str],
        params: dict[str, Any] | None,
        json: Any,
    ) -> httpx.Response:
        client = self._get_client()
        for attempt in range(self.MAX_429_ATTEMPTS):
            try:
                res = await client.request(method, url, headers=headers, params=params, json=json)
            except httpx.TimeoutException as exc:
                raise DueUpstreamError(504, "due_timeout", "Due API request timed out.") from exc
            except httpx.HTTPError as exc:
                raise DueUpstreamError(
                    502, "due_network_error", "Failed to reach Due API."
                ) from exc

            if res.status_code != 429 or attempt == self.MAX_429_ATTEMPTS - 1:
                return res
            await asyncio.sleep(self._parse_retry_after(res.headers.get("Retry-After"), attempt))

        raise DueUpstreamError(502, "due_network_error", "Failed to reach Due API.")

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
        json: Any = None,
        account_id: str | None = None,
    ) -> JsonValue:
        """Send an HTTP request to Due and return parsed JSON."""
        headers = self._headers(account_id=account_id)
        clean_params = {k: v for k, v in (params or {}).items() if v is not None}
        url = f"{self._base_url}/{path.lstrip('/')}"
        res = await self._send_with_retry(
            method,
            url,
            headers=headers,
            params=clean_params or None,
            json=json,
        )
        self._raise_for_response(res)
        return self._decode_json(res)

    async def get(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        account_id: str | None = None,
    ) -> JsonValue:
        """Send a GET request to Due."""
        return await self.request("GET", path, params=params, account_id=account_id)

    async def get_object(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        account_id: str | None = None,
    ) -> dict[str, Any]:
        """Send a GET request and require a JSON object response."""
        return self._require_object(
            await self.get(path, params=params, account_id=account_id), method="GET", path=path
        )

    async def post(
        self,
        path: str,
        *,
        json: Any = None,
        params: dict[str, Any] | None = None,
        account_id: str | None = None,
    ) -> JsonValue:
        """Send a POST request to Due."""
        return await self.request("POST", path, params=params, json=json, account_id=account_id)

    async def post_object(
        self,
        path: str,
        *,
        json: Any = None,
        params: dict[str, Any] | None = None,
        account_id: str | None = None,
    ) -> dict[str, Any]:
        """Send a POST request and require a JSON object response."""
        return self._require_object(
            await self.post(path, json=json, params=params, account_id=account_id),
            method="POST",
            path=path,
        )

    async def put(
        self,
        path: str,
        *,
        json: Any = None,
        params: dict[str, Any] | None = None,
        account_id: str | None = None,
    ) -> JsonValue:
        """Send a PUT request to Due."""
        return await self.request("PUT", path, params=params, json=json, account_id=account_id)

    async def patch(
        self,
        path: str,
        *,
        json: Any = None,
        params: dict[str, Any] | None = None,
        account_id: str | None = None,
    ) -> JsonValue:
        """Send a PATCH request to Due."""
        return await self.request("PATCH", path, params=params, json=json, account_id=account_id)

    async def delete(self, path: str, *, account_id: str | None = None) -> JsonValue:
        """Send a DELETE request to Due."""
        return await self.request("DELETE", path, account_id=account_id)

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
        try:
            return await self.post_object(path, json=json, account_id=account_id)
        except DueUpstreamError as exc:
            if not is_due_conflict(exc, *conflict_codes):
                raise
            recovered = await recover()
            if recovered is not None:
                return recovered
            raise

    async def paginate(
        self,
        path: str,
        *,
        key: str = "items",
        params: dict[str, Any] | None = None,
        account_id: str | None = None,
        max_pages: int | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch all pages of a Due cursor-paginated list endpoint."""
        page_limit = max_pages if max_pages is not None else self.DEFAULT_MAX_PAGES
        results: list[dict[str, Any]] = []
        cursor: str | None = None
        seen_cursors: set[str] = set()
        for _ in range(page_limit):
            page_params = dict(params or {})
            if cursor:
                page_params["next"] = cursor
            raw = await self.get(path, params=page_params or None, account_id=account_id)
            results.extend(self.extract_items(raw, key=key))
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
                cursor = None
                break
            seen_cursors.add(cursor_str)
            cursor = cursor_str

        if cursor:
            logger.warning("Due pagination truncated after %s pages on %s", page_limit, path)
        return results


require_field = DueHttp.require_field
extract_items = DueHttp.extract_items
