from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, and_, delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError

from app.db.models import WebhookEvent
from app.db.session import session_scope, translate_db_error
from app.utils.datetime import ensure_utc


async def get_webhook_event(provider_event_id: str) -> WebhookEvent | None:
    """Fetch a recorded webhook event by Due's envelope event ID."""
    try:
        async with session_scope() as session:
            stmt = select(WebhookEvent).where(WebhookEvent.provider_event_id == provider_event_id)
            return await session.scalar(stmt)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def get_processed_webhook_event_ids(provider_event_ids: list[str]) -> set[str]:
    """Return the subset of provider_event_ids already marked processed in one batch query."""
    if not provider_event_ids:
        return set()
    try:
        async with session_scope() as session:
            stmt = select(WebhookEvent.provider_event_id).where(
                WebhookEvent.provider_event_id.in_(provider_event_ids),
                WebhookEvent.processed.is_(True),
            )
            return {eid for eid in (await session.scalars(stmt)).all() if eid is not None}
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def claim_webhook_event(
    *,
    provider_event_id: str,
    kind: str,
    payload: dict[str, Any],
    occurred_at: datetime | None = None,
    attempted_at: datetime | None = None,
    inflight_stale_seconds: int = 60,
) -> tuple[bool, bool]:
    """Atomically claim an event ID for processing; returns (claimed, is_duplicate)."""
    norm_occurred = ensure_utc(occurred_at) if occurred_at is not None else None
    norm_attempted = ensure_utc(attempted_at) if attempted_at is not None else None
    now = datetime.now(UTC)
    try:
        async with session_scope() as session:
            stmt = (
                pg_insert(WebhookEvent)
                .values(
                    provider_event_id=provider_event_id,
                    kind=kind,
                    payload=payload,
                    occurred_at=norm_occurred,
                    attempted_at=norm_attempted,
                    processed=False,
                    processing_error=None,
                    created_at=now,
                )
                .on_conflict_do_nothing(index_elements=["provider_event_id"])
                .returning(WebhookEvent.id)
            )
            inserted_id = (await session.execute(stmt)).scalar_one_or_none()
            if inserted_id is not None:
                await session.commit()
                return True, False

            existing = await session.scalar(
                select(WebhookEvent)
                .where(WebhookEvent.provider_event_id == provider_event_id)
                .with_for_update()
            )
            if existing is None:
                return False, True
            if existing.processed:
                return False, True

            # Allow retry if previous attempt failed or an in-flight claim is stale.
            last_touch = ensure_utc(existing.attempted_at or existing.created_at)
            is_stale = (now - last_touch) >= timedelta(seconds=inflight_stale_seconds)
            if existing.processing_error is not None or is_stale:
                existing.kind = kind
                existing.payload = payload
                existing.occurred_at = norm_occurred
                existing.attempted_at = norm_attempted or now
                existing.processing_error = None
                await session.commit()
                return True, False

            return False, True
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def save_webhook_event(
    *,
    kind: str,
    payload: dict[str, Any],
    provider_event_id: str | None = None,
    occurred_at: datetime | None = None,
    attempted_at: datetime | None = None,
    processed: bool = True,
    processing_error: str | None = None,
) -> WebhookEvent:
    """Atomically persist or update a webhook delivery audit record in one query."""
    norm_occurred = ensure_utc(occurred_at) if occurred_at is not None else None
    norm_attempted = ensure_utc(attempted_at) if attempted_at is not None else None
    try:
        async with session_scope() as session:
            if provider_event_id is not None:
                insert_stmt = pg_insert(WebhookEvent).values(
                    provider_event_id=provider_event_id,
                    kind=kind,
                    payload=payload,
                    occurred_at=norm_occurred,
                    attempted_at=norm_attempted,
                    processed=processed,
                    processing_error=processing_error,
                )
                upsert_stmt = insert_stmt.on_conflict_do_update(
                    index_elements=["provider_event_id"],
                    set_={
                        "kind": insert_stmt.excluded.kind,
                        "payload": insert_stmt.excluded.payload,
                        "occurred_at": insert_stmt.excluded.occurred_at,
                        "attempted_at": insert_stmt.excluded.attempted_at,
                        "processed": insert_stmt.excluded.processed,
                        "processing_error": insert_stmt.excluded.processing_error,
                    },
                ).returning(WebhookEvent)
                event = await session.scalar(upsert_stmt)
                await session.commit()
                assert event is not None
                return event

            event = WebhookEvent(
                provider_event_id=None,
                kind=kind,
                payload=payload,
                occurred_at=norm_occurred,
                attempted_at=norm_attempted,
                processed=processed,
                processing_error=processing_error,
            )
            session.add(event)
            await session.commit()
            await session.refresh(event)
            return event
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def prune_old_webhook_events(older_than: datetime) -> int:
    """Delete processed webhook events older than the given UTC cutoff."""
    cutoff = ensure_utc(older_than)
    try:
        async with session_scope() as session:
            result = await session.execute(
                delete(WebhookEvent).where(
                    and_(
                        WebhookEvent.processed.is_(True),
                        WebhookEvent.created_at < cutoff,
                    )
                )
            )
            await session.commit()
            return int(cast(CursorResult[Any], result).rowcount or 0)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc
