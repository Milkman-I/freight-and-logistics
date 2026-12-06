import asyncio
from typing import Any, Self

from fastapi import status
from supabase import AsyncClient, acreate_client
from supabase.lib.client_options import AsyncClientOptions

from app.config import Settings, get_settings
from app.core.errors import DueAPIError


class SupabaseClient:
    """Async Supabase wrapper providing cached Auth/PostgREST access and query helpers."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        client: AsyncClient | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._client: AsyncClient | None = client
        self._owns_client = client is None
        self._lock = asyncio.Lock()

    async def _get_client(self) -> AsyncClient:
        if self._client is not None:
            return self._client

        async with self._lock:
            if self._client is not None:
                return self._client

            url = self._settings.supabase_url.strip()
            key = self._settings.supabase_service_role_key.strip()
            if not url or not key:
                raise DueAPIError(
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    "supabase_not_configured",
                    "Supabase credentials are missing.",
                )
            self._client = await acreate_client(
                url,
                key,
                options=AsyncClientOptions(auto_refresh_token=False, persist_session=False),
            )
            return self._client

    async def raw(self) -> AsyncClient:
        """Return the underlying initialized AsyncClient instance."""
        return await self._get_client()

    async def aclose(self) -> None:
        """Close underlying PostgREST and Auth HTTP pools if owned by this wrapper."""
        client = self._client
        self._client = None
        if client is None or not self._owns_client:
            return
        if getattr(client, "_postgrest", None) is not None:
            await client._postgrest.aclose()
        await client.auth.close()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def get_user_from_token(self, token: str) -> Any:
        """Verify a Supabase Auth JWT and return the user response."""
        client = await self._get_client()
        return await client.auth.get_user(token)

    async def fetch_one(
        self,
        table: str,
        filters: dict[str, Any],
        *,
        columns: str = "*",
        neq: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Fetch a single optional row matching exact equality and inequality filters."""
        client = await self._get_client()
        query = client.table(table).select(columns)
        for col, val in filters.items():
            query = query.eq(col, val)
        for col, val in (neq or {}).items():
            query = query.neq(col, val)
        res = await query.maybe_single().execute()
        return res.data if (res and res.data) else None

    async def fetch_many(
        self,
        table: str,
        filters: dict[str, Any] | None = None,
        *,
        columns: str = "*",
        in_filters: dict[str, list[Any]] | None = None,
        gte_filters: dict[str, Any] | None = None,
        neq_filters: dict[str, Any] | None = None,
        order_by: str | None = None,
        desc: bool = False,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch multiple rows matching equality, IN, GTE, and NEQ filters."""
        client = await self._get_client()
        query = client.table(table).select(columns)
        for col, val in (filters or {}).items():
            query = query.eq(col, val)
        for col, vals in (in_filters or {}).items():
            query = query.in_(col, vals)
        for col, val in (gte_filters or {}).items():
            query = query.gte(col, val)
        for col, val in (neq_filters or {}).items():
            query = query.neq(col, val)
        if order_by:
            query = query.order(order_by, desc=desc)
        if limit is not None:
            query = query.limit(limit)
        res = await query.execute()
        return list(res.data or [])

    async def count(self, table: str, filters: dict[str, Any]) -> int:
        """Return exact row count matching equality filters."""
        client = await self._get_client()
        query = client.table(table).select("id", count="exact")
        for col, val in filters.items():
            query = query.eq(col, val)
        res = await query.execute()
        return int(res.count or 0)

    async def insert_one(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        """Insert a single row and return the persisted record."""
        client = await self._get_client()
        res = await client.table(table).insert(row).execute()
        if not res.data:
            raise DueAPIError(500, "db_write_failed", f"Insert into {table} returned no rows.")
        return res.data[0]

    async def update(
        self,
        table: str,
        values: dict[str, Any],
        filters: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """Update rows matching equality filters and return updated records."""
        client = await self._get_client()
        query = client.table(table).update(values)
        for col, val in filters.items():
            query = query.eq(col, val)
        res = await query.execute()
        return list(res.data or [])

    async def upsert_one(
        self,
        table: str,
        row: dict[str, Any],
        *,
        on_conflict: str,
    ) -> dict[str, Any]:
        """Upsert a row using on_conflict key(s) and return the persisted record."""
        client = await self._get_client()
        res = await client.table(table).upsert(row, on_conflict=on_conflict).execute()
        if not res.data:
            raise DueAPIError(500, "db_write_failed", f"Upsert into {table} returned no rows.")
        return res.data[0]


_supabase_client: SupabaseClient | None = None


def get_supabase_client() -> SupabaseClient:
    """Return the shared SupabaseClient wrapper instance."""
    global _supabase_client
    if _supabase_client is None:
        _supabase_client = SupabaseClient()
    return _supabase_client


async def close_supabase_client() -> None:
    """Close and clear the shared SupabaseClient instance."""
    global _supabase_client
    if _supabase_client is not None:
        await _supabase_client.aclose()
        _supabase_client = None
