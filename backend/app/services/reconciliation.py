import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

import httpx

from app.clients.due import DueClient, get_due_client
from app.config import Settings, get_settings
from app.core.enums import TransferStatus
from app.core.errors import AppError
from app.db.profiles import get_profile
from app.db.transfers import list_expired_awaiting_transfers
from app.services.transfers import TransferService

logger = logging.getLogger(__name__)

_FAILED_DELIVERY_STATUSES: frozenset[str] = frozenset({"failed", "error", "timeout"})


def _is_failed_delivery(event: dict[str, Any]) -> bool:
    """Return True if a Due webhook endpoint delivery event failed and should be retried."""
    status = str(event.get("status") or "").strip().lower()
    if status in _FAILED_DELIVERY_STATUSES:
        return True
    if event.get("error") or event.get("failureReason"):
        return True
    raw_code = event.get("responseStatus") or event.get("httpStatus")
    return isinstance(raw_code, int) and not (200 <= raw_code < 300)


class ReconciliationService:
    """Background safety net for Due's two webhook gaps: failed deliveries and expired transfers."""

    def __init__(
        self,
        due: DueClient | None = None,
        settings: Settings | None = None,
        transfers: TransferService | None = None,
    ) -> None:
        self._due = due or get_due_client()
        self._settings = settings or get_settings()
        self._transfers = transfers or TransferService(due=self._due, settings=self._settings)

    async def retry_failed_webhook_deliveries(self) -> int:
        """Query Due for failed webhook deliveries on our endpoint and trigger manual retries."""
        endpoint_id = self._settings.due_webhook_endpoint_id.strip()
        if not endpoint_id:
            return 0

        events = await self._due.webhooks.list_events(endpoint_id, max_pages=20)
        retried = 0
        for item in events:
            event_id = item.get("id")
            if not event_id or not _is_failed_delivery(item):
                continue
            try:
                await self._due.webhooks.retry_event(endpoint_id, str(event_id))
                retried += 1
            except (AppError, httpx.HTTPError) as exc:
                logger.warning(
                    "Failed to retry Due webhook event %s on endpoint %s: %s",
                    event_id,
                    endpoint_id,
                    exc,
                )
        return retried

    async def sweep_expired_transfers(self, *, now: datetime | None = None) -> int:
        """Refresh local awaiting_funds transfers past expires_at (Due sends no expiry webhook)."""
        cutoff = now or datetime.now(UTC)
        expired_rows = await list_expired_awaiting_transfers(cutoff)
        updated = 0
        for row in expired_rows:
            if not row.due_transfer_id or row.due_transfer_id.startswith("txn_"):
                continue
            profile = await get_profile(row.user_id)
            if profile is None or not profile.due_account_id:
                continue
            try:
                due_tf = await self._due.transfers.get(profile.due_account_id, row.due_transfer_id)
            except (AppError, httpx.HTTPError) as exc:
                logger.warning(
                    "Failed to refresh expired transfer %s (%s): %s",
                    row.id,
                    row.due_transfer_id,
                    exc,
                )
                continue

            if due_tf.get("status") != TransferStatus.AWAITING_FUNDS:
                await self._transfers.upsert_transfer(
                    row.user_id,
                    due_tf,
                    direction=row.direction,
                    source_updated_at=cutoff,
                )
                updated += 1
        return updated

    async def run_once(self) -> dict[str, int]:
        """Run one reconciliation pass safely, isolating errors between checks."""
        retried = 0
        swept = 0
        try:
            retried = await self.retry_failed_webhook_deliveries()
        except (AppError, httpx.HTTPError) as exc:
            logger.warning("Webhook delivery retry pass failed: %s", exc)

        try:
            swept = await self.sweep_expired_transfers()
        except (AppError, httpx.HTTPError) as exc:
            logger.warning("Expired transfer sweep pass failed: %s", exc)

        return {"retried_webhooks": retried, "swept_transfers": swept}


async def run_reconciliation_loop(
    interval_seconds: int,
    *,
    startup_delay_seconds: float = 5.0,
) -> None:
    """Run an immediate catch-up pass after startup, then reconcile periodically."""
    if startup_delay_seconds > 0:
        await asyncio.sleep(startup_delay_seconds)
    while True:
        try:
            await ReconciliationService().run_once()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Unexpected error in reconciliation loop")
        await asyncio.sleep(interval_seconds)
