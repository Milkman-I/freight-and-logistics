import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from app.clients.due import DueClient, get_due_client
from app.config import Settings, get_settings
from app.core.enums import TransferStatus
from app.core.errors import AppError
from app.db.auth_tokens import prune_expired_auth_tokens
from app.db.profiles import get_due_account_ids_for_users
from app.db.transfers import list_expired_awaiting_transfers
from app.db.webhooks import get_processed_webhook_event_ids, prune_old_webhook_events
from app.services.transfers import TransferService
from app.utils.datetime import parse_iso_datetime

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


def _retry_attempts(event: dict[str, Any]) -> int:
    """Extract retry/attempt count from a Due webhook event summary."""
    for key in ("retryCount", "attempts", "attemptCount"):
        val = event.get(key)
        if isinstance(val, int):
            return val
    return 0


class ReconciliationService:
    """Background safety net for failed webhook deliveries, expired transfers, and retention."""

    def __init__(
        self,
        due: DueClient | None = None,
        settings: Settings | None = None,
        transfers: TransferService | None = None,
    ) -> None:
        self._due = due or get_due_client()
        self._settings = settings or get_settings()
        self._transfers = transfers or TransferService(due=self._due, settings=self._settings)

    async def retry_failed_webhook_deliveries(
        self,
        *,
        now: datetime | None = None,
        max_event_age_hours: int | None = None,
        max_retries: int | None = None,
    ) -> int:
        """Query Due for failed webhook deliveries and retry eligible unrecorded events."""
        endpoint_id = self._settings.due_webhook_endpoint_id.strip()
        if not endpoint_id:
            return 0

        eff_max_age = (
            max_event_age_hours
            if max_event_age_hours is not None
            else self._settings.webhook_retry_max_age_hours
        )
        eff_max_retries = (
            max_retries if max_retries is not None else self._settings.webhook_retry_max_attempts
        )
        cutoff = (now or datetime.now(UTC)) - timedelta(hours=eff_max_age)
        events = await self._due.webhooks.list_events(endpoint_id, max_pages=20)

        candidate_ids: list[str] = []
        for item in events:
            event_id = item.get("id")
            if not event_id or not _is_failed_delivery(item):
                continue
            if _retry_attempts(item) >= eff_max_retries:
                continue
            event_ts = parse_iso_datetime(
                item.get("occurredAt") or item.get("createdAt") or item.get("attemptedAt")
            )
            if event_ts is not None and event_ts < cutoff:
                continue
            candidate_ids.append(str(event_id))

        if not candidate_ids:
            return 0

        already_processed = await get_processed_webhook_event_ids(candidate_ids)
        retried = 0
        for event_id_str in candidate_ids:
            if event_id_str in already_processed:
                continue
            try:
                await self._due.webhooks.retry_event(endpoint_id, event_id_str)
                retried += 1
            except (AppError, httpx.HTTPError) as exc:
                logger.warning(
                    "Failed to retry Due webhook event %s on endpoint %s: %s",
                    event_id_str,
                    endpoint_id,
                    exc,
                )
        return retried

    async def sweep_expired_transfers(
        self,
        *,
        now: datetime | None = None,
        max_rows: int | None = None,
    ) -> int:
        """Paginate and refresh local awaiting_funds transfers past expires_at."""
        cutoff = now or datetime.now(UTC)
        batch_size = self._settings.transfer_sweep_batch_size
        eff_max_rows = (
            max_rows if max_rows is not None else self._settings.transfer_sweep_max_rows_per_pass
        )
        updated = 0
        scanned = 0
        offset = 0

        while scanned < eff_max_rows:
            batch_limit = min(batch_size, eff_max_rows - scanned)
            expired_rows = await list_expired_awaiting_transfers(
                cutoff,
                limit=batch_limit,
                offset=offset,
            )
            if not expired_rows:
                break

            due_accounts = await get_due_account_ids_for_users(
                list({row.user_id for row in expired_rows})
            )
            still_awaiting_in_batch = 0
            for row in expired_rows:
                scanned += 1
                if not row.due_transfer_id or row.due_transfer_id.startswith("txn_"):
                    still_awaiting_in_batch += 1
                    continue
                due_account_id = due_accounts.get(row.user_id)
                if not due_account_id:
                    still_awaiting_in_batch += 1
                    continue
                try:
                    due_tf = await self._due.transfers.get(due_account_id, row.due_transfer_id)
                except (AppError, httpx.HTTPError) as exc:
                    still_awaiting_in_batch += 1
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
                else:
                    still_awaiting_in_batch += 1

            # Rows that transitioned out of awaiting_funds leave the query result set,
            # so only advance offset by the rows that remained awaiting_funds.
            offset += still_awaiting_in_batch
            if len(expired_rows) < batch_limit:
                break

        return updated

    async def prune_expired_records(
        self,
        *,
        now: datetime | None = None,
        auth_token_retention_days: int | None = None,
        webhook_retention_days: int | None = None,
    ) -> dict[str, int]:
        """Prune old expired/revoked auth tokens and processed webhook audit records."""
        effective_now = now or datetime.now(UTC)
        token_days = (
            auth_token_retention_days
            if auth_token_retention_days is not None
            else self._settings.auth_token_retention_days
        )
        webhook_days = (
            webhook_retention_days
            if webhook_retention_days is not None
            else self._settings.webhook_event_retention_days
        )
        pruned_tokens = await prune_expired_auth_tokens(effective_now - timedelta(days=token_days))
        pruned_webhooks = await prune_old_webhook_events(
            effective_now - timedelta(days=webhook_days)
        )
        if pruned_tokens or pruned_webhooks:
            logger.info(
                "Retention prune complete: auth_tokens=%d webhook_events=%d",
                pruned_tokens,
                pruned_webhooks,
            )
        return {"pruned_auth_tokens": pruned_tokens, "pruned_webhook_events": pruned_webhooks}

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
            svc = ReconciliationService()
            await svc.run_once()
            await svc.prune_expired_records()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Unexpected error in reconciliation loop")
        await asyncio.sleep(interval_seconds)
