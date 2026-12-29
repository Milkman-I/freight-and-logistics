from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.enums import TransferDirection, TransferStatus
from app.db.models import Transfer
from app.db.session import session_scope, translate_db_error
from app.utils.datetime import ensure_utc, is_older_event


async def list_user_transfers(user_id: UUID, *, limit: int = 200) -> list[Transfer]:
    """List transfers for a user ordered newest first."""
    try:
        async with session_scope() as session:
            stmt = (
                select(Transfer)
                .where(Transfer.user_id == user_id)
                .order_by(Transfer.created_at.desc())
                .limit(limit)
            )
            return list((await session.scalars(stmt)).all())
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def list_user_outbound_transfers_since(
    user_id: UUID,
    since: datetime,
    *,
    exclude_transfer_id: UUID | None = None,
) -> list[Transfer]:
    """List outbound transfers created at or after since, optionally excluding one ID."""
    try:
        async with session_scope() as session:
            stmt = select(Transfer).where(
                Transfer.user_id == user_id,
                Transfer.direction == TransferDirection.OUT,
                Transfer.created_at >= ensure_utc(since),
            )
            if exclude_transfer_id is not None:
                stmt = stmt.where(Transfer.id != exclude_transfer_id)
            return list((await session.scalars(stmt)).all())
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def list_user_limit_rejected_due_ids(user_id: UUID) -> set[str]:
    """Return all due_transfer_ids currently marked limit_rejected for a user."""
    try:
        async with session_scope() as session:
            stmt = select(Transfer.due_transfer_id).where(
                Transfer.user_id == user_id,
                Transfer.status == TransferStatus.LIMIT_REJECTED,
            )
            return set((await session.scalars(stmt)).all())
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def list_expired_awaiting_transfers(
    now: datetime,
    *,
    stale_null_expiry_hours: int = 24,
    limit: int = 100,
) -> list[Transfer]:
    """List awaiting_funds transfers past expires_at or with NULL expires_at older than 24h."""
    cutoff = ensure_utc(now)
    stale_created_cutoff = cutoff - timedelta(hours=stale_null_expiry_hours)
    try:
        async with session_scope() as session:
            stmt = (
                select(Transfer)
                .where(
                    Transfer.status == TransferStatus.AWAITING_FUNDS,
                    or_(
                        and_(
                            Transfer.expires_at.is_not(None),
                            Transfer.expires_at <= cutoff,
                        ),
                        and_(
                            Transfer.expires_at.is_(None),
                            Transfer.created_at <= stale_created_cutoff,
                        ),
                    ),
                )
                .order_by(Transfer.created_at.asc())
                .limit(limit)
            )
            return list((await session.scalars(stmt)).all())
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def get_user_transfer(user_id: UUID, transfer_id: UUID) -> Transfer | None:
    """Fetch a transfer owned by a user."""
    try:
        async with session_scope() as session:
            stmt = select(Transfer).where(
                Transfer.id == transfer_id,
                Transfer.user_id == user_id,
            )
            return await session.scalar(stmt)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def get_user_transfer_by_external_id(user_id: UUID, external_id: str) -> Transfer | None:
    """Fetch a user's transfer by idempotent external_id."""
    try:
        async with session_scope() as session:
            stmt = select(Transfer).where(
                Transfer.user_id == user_id,
                Transfer.external_id == external_id,
            )
            return await session.scalar(stmt)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def save_transfer(
    *,
    user_id: UUID,
    due_transfer_id: str,
    direction: str,
    amount: Decimal,
    currency: str,
    status: str,
    fee: Decimal,
    app_fee: Decimal,
    description: str = "",
    counterparty: str = "",
    rail: str | None = None,
    source_currency: str | None = None,
    destination_currency: str | None = None,
    fx_rate: Decimal | None = None,
    expires_at: datetime | None = None,
    wallet_id: UUID | None = None,
    recipient_id: UUID | None = None,
    external_id: str | None = None,
    usd_equivalent: Decimal | None = None,
    category: str | None = None,
    source_updated_at: datetime | None = None,
) -> Transfer:
    """Upsert a transfer on due_transfer_id while preserving unset optional metadata."""
    norm_source_ts = ensure_utc(source_updated_at) if source_updated_at is not None else None
    try:
        async with session_scope() as session:
            normalized_expires = ensure_utc(expires_at) if expires_at is not None else None
            existing = await session.scalar(
                select(Transfer).where(
                    Transfer.user_id == user_id,
                    Transfer.due_transfer_id == due_transfer_id,
                )
            )
            if existing is not None:
                if is_older_event(norm_source_ts, existing.source_updated_at):
                    return existing
                existing.direction = direction
                existing.amount = amount
                existing.currency = currency
                existing.status = status
                existing.fee = fee
                existing.app_fee = app_fee
                existing.description = description
                existing.counterparty = counterparty
                existing.rail = rail
                existing.source_currency = source_currency
                existing.destination_currency = destination_currency
                existing.fx_rate = fx_rate
                existing.expires_at = normalized_expires
                if wallet_id is not None:
                    existing.wallet_id = wallet_id
                if recipient_id is not None:
                    existing.recipient_id = recipient_id
                if external_id is not None:
                    existing.external_id = external_id
                if usd_equivalent is not None:
                    existing.usd_equivalent = usd_equivalent
                if category is not None:
                    existing.category = category
                if norm_source_ts is not None:
                    existing.source_updated_at = norm_source_ts
                existing.updated_at = datetime.now(UTC)
                transfer = existing
            else:
                transfer = Transfer(
                    user_id=user_id,
                    due_transfer_id=due_transfer_id,
                    direction=direction,
                    amount=amount,
                    currency=currency,
                    status=status,
                    fee=fee,
                    app_fee=app_fee,
                    description=description,
                    counterparty=counterparty,
                    rail=rail,
                    source_currency=source_currency,
                    destination_currency=destination_currency,
                    fx_rate=fx_rate,
                    expires_at=normalized_expires,
                    wallet_id=wallet_id,
                    recipient_id=recipient_id,
                    external_id=external_id,
                    usd_equivalent=usd_equivalent,
                    category=category if category is not None else "",
                    source_updated_at=norm_source_ts,
                )
                session.add(transfer)

            await session.commit()
            await session.refresh(transfer)
            return transfer
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc
