from typing import Any

import httpx


class AdminApiError(Exception):
    """Raised when the F&L Admin API returns an error response."""

    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        self.message = message
        super().__init__(f"Admin API {status_code}: {message}")


class AdminApiClient:
    """Async client for F&L Admin API endpoints."""

    def __init__(self, base_url: str, admin_key: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.admin_key = admin_key

    def _headers(self) -> dict[str, str]:
        return {
            "X-Admin-Key": self.admin_key,
            "Accept": "application/json",
        }

    def _extract_error(self, res: httpx.Response) -> str:
        try:
            body = res.json()
            detail = body.get("detail")
            if isinstance(detail, dict) and detail.get("message"):
                return str(detail["message"])
            if isinstance(detail, str):
                return detail
        except Exception:
            pass
        return res.text or f"HTTP {res.status_code}"

    async def list_users(self, search: str | None = None) -> dict[str, Any]:
        """Fetch all users and their current fees from GET /api/admin/users."""
        params = {"search": search.strip()} if search and search.strip() else None
        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.get(
                f"{self.base_url}/api/admin/users",
                headers=self._headers(),
                params=params,
            )
        if res.status_code >= 400:
            raise AdminApiError(res.status_code, self._extract_error(res))
        return dict(res.json())

    async def update_user_status(self, user_id: str, status: str) -> dict[str, Any]:
        """Block or reactivate a user via PATCH /api/admin/users/{user_id}/status."""
        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.patch(
                f"{self.base_url}/api/admin/users/{user_id}/status",
                headers=self._headers(),
                json={"status": status},
            )
        if res.status_code >= 400:
            raise AdminApiError(res.status_code, self._extract_error(res))
        return dict(res.json())

    async def update_user_fees(
        self,
        user_id: str,
        *,
        app_fee_bps: int | None = None,
        app_fee_amount: float | None = None,
        update_bps: bool = False,
        update_amount: bool = False,
    ) -> dict[str, Any]:
        """Update per-user fees via PATCH /api/admin/users/{user_id}/fees."""
        payload: dict[str, Any] = {}
        if update_bps:
            payload["app_fee_bps"] = app_fee_bps
        if update_amount:
            payload["app_fee_amount"] = app_fee_amount

        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.patch(
                f"{self.base_url}/api/admin/users/{user_id}/fees",
                headers=self._headers(),
                json=payload,
            )
        if res.status_code >= 400:
            raise AdminApiError(res.status_code, self._extract_error(res))
        return dict(res.json())

    async def update_user_status(self, user_id: str, status: str) -> dict[str, Any]:
        """Block or reactivate a user via PATCH /api/admin/users/{user_id}/status."""
        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.patch(
                f"{self.base_url}/api/admin/users/{user_id}/status",
                headers=self._headers(),
                json={"status": status},
            )
        if res.status_code >= 400:
            raise AdminApiError(res.status_code, self._extract_error(res))
        return dict(res.json())
