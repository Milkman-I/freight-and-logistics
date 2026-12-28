from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.db.models import WebhookEvent
from app.db.session import session_scope, translate_db_error
from app.utils.datetime import ensure_utc


async def get_webhook_event(provider_event_id: str) -> WebhookEvent | None:
    """Fetch a stored webhook audit row by Due's unique event ID."""
    try:
        async with session_scope() as session:
            stmt = select(WebhookEvent).where(WebhookEvent.provider_event_id == provider_event_id)
            return await session.scalar(stmt)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def save_webhook_event(
    *,
    kind: str,
    payload: dict[str, Any],
    provider_event_id: str | None = None,
    occurred_at: datetime | None = None,
    attempted_at: datetime | None = None,
    processed: bool = False,
    processing_error: str | None = None,
) -> WebhookEvent:
    """Persist or update a webhook audit/deduplication record."""
    norm_occurred = ensure_utc(occurred_at) if occurred_at is not None else None
    norm_attempted = ensure_utc(attempted_at) if attempted_at is not None else None
    try:
        async with session_scope() as session:
            existing: WebhookEvent | None = None
            if provider_event_id:
                existing = await session.scalar(
                    select(WebhookEvent)
                    .where(WebhookEvent.provider_event_id == provider_event_id)
                    .with_for_update()
                )
            if existing is not None:
                existing.kind = kind
                existing.payload = payload
                existing.occurred_at = norm_occurred
                existing.attempted_at = norm_attempted
                existing.processed = processed
                existing.processing_error = processing_error
                event = existing
            else:
                event = WebhookEvent(
                    provider_event_id=provider_event_id,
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
