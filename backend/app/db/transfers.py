from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError

from app.core.enums import TransferDirection, TransferStatus
from app.core.errors import ConflictError
from app.db.models import Transfer
from app.db.session import session_scope, translate_db_error
from app.utils.datetime import ensure_utc


async def list_user_transfers(
    user_id: UUID,
    *,
    limit: int = 200,
    offset: int = 0,
    direction: str | None = None,
    status: str | None = None,
) -> list[Transfer]:
    """List transfers for a user ordered newest first with optional filters and pagination."""
    try:
        async with session_scope() as session:
            stmt = select(Transfer).where(Transfer.user_id == user_id)
            if direction is not None:
                stmt = stmt.where(Transfer.direction == direction)
            if status is not None:
                stmt = stmt.where(Transfer.status == status)
            stmt = stmt.order_by(Transfer.created_at.desc(), Transfer.id.desc())
            if offset:
                stmt = stmt.offset(offset)
            stmt = stmt.limit(limit)
            return list((await session.scalars(stmt)).all())
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def list_user_transfers_by_due_ids(
    user_id: UUID,
    due_transfer_ids: list[str],
) -> dict[str, Transfer]:
    """Fetch local transfers for a user indexed by due_transfer_id in batches."""
    if not due_transfer_ids:
        return {}
    try:
        results: dict[str, Transfer] = {}
        async with session_scope() as session:
            for idx in range(0, len(due_transfer_ids), 500):
                batch = due_transfer_ids[idx : idx + 500]
                stmt = select(Transfer).where(
                    Transfer.user_id == user_id,
                    Transfer.due_transfer_id.in_(batch),
                )
                for row in (await session.scalars(stmt)).all():
                    results[row.due_transfer_id] = row
        return results
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def list_user_active_outbound_amounts_since(
    user_id: UUID,
    since: datetime,
    *,
    excluded_statuses: frozenset[str],
    exclude_transfer_id: UUID | None = None,
) -> list[tuple[Decimal, str, Decimal | None]]:
    """Fetch (amount, currency, usd_equivalent) for non-excluded outbound transfers since cutoff."""
    try:
        async with session_scope() as session:
            stmt = select(
                Transfer.amount,
                Transfer.currency,
                Transfer.usd_equivalent,
            ).where(
                Transfer.user_id == user_id,
                Transfer.direction == TransferDirection.OUT,
                Transfer.created_at >= ensure_utc(since),
                Transfer.status.not_in(excluded_statuses),
            )
            if exclude_transfer_id is not None:
                stmt = stmt.where(Transfer.id != exclude_transfer_id)
            return [(row[0], row[1], row[2]) for row in (await session.execute(stmt)).all()]
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def is_transfer_limit_rejected(user_id: UUID, due_transfer_id: str) -> bool:
    """Return True if a specific Due transfer is currently marked limit_rejected."""
    try:
        async with session_scope() as session:
            stmt = select(
                exists().where(
                    Transfer.user_id == user_id,
                    Transfer.due_transfer_id == due_transfer_id,
                    Transfer.status == TransferStatus.LIMIT_REJECTED,
                )
            )
            return bool(await session.scalar(stmt))
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def list_expired_awaiting_transfers(
    now: datetime,
    *,
    stale_null_expiry_hours: int = 24,
    limit: int = 100,
    offset: int = 0,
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
                .order_by(Transfer.created_at.asc(), Transfer.id.asc())
            )
            if offset:
                stmt = stmt.offset(offset)
            stmt = stmt.limit(limit)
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
    """Atomically upsert a transfer on due_transfer_id while preserving unset metadata."""
    norm_source_ts = ensure_utc(source_updated_at) if source_updated_at is not None else None
    normalized_expires = ensure_utc(expires_at) if expires_at is not None else None
    now = datetime.now(UTC)
    newer_where = (
        Transfer.source_updated_at.is_(None)
        if norm_source_ts is None
        else or_(
            Transfer.source_updated_at.is_(None),
            Transfer.source_updated_at <= norm_source_ts,
        )
    )
    try:
        async with session_scope() as session:
            insert_stmt = pg_insert(Transfer).values(
                id=uuid4(),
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
                created_at=now,
                updated_at=now,
            )
            update_values: dict[str, object] = {
                "direction": insert_stmt.excluded.direction,
                "amount": insert_stmt.excluded.amount,
                "currency": insert_stmt.excluded.currency,
                "status": insert_stmt.excluded.status,
                "fee": insert_stmt.excluded.fee,
                "app_fee": insert_stmt.excluded.app_fee,
                "description": insert_stmt.excluded.description,
                "counterparty": insert_stmt.excluded.counterparty,
                "rail": insert_stmt.excluded.rail,
                "source_currency": insert_stmt.excluded.source_currency,
                "destination_currency": insert_stmt.excluded.destination_currency,
                "fx_rate": insert_stmt.excluded.fx_rate,
                "expires_at": insert_stmt.excluded.expires_at,
                "wallet_id": func.coalesce(insert_stmt.excluded.wallet_id, Transfer.wallet_id),
                "recipient_id": func.coalesce(
                    insert_stmt.excluded.recipient_id, Transfer.recipient_id
                ),
                "external_id": func.coalesce(
                    insert_stmt.excluded.external_id, Transfer.external_id
                ),
                "usd_equivalent": func.coalesce(
                    insert_stmt.excluded.usd_equivalent, Transfer.usd_equivalent
                ),
                "source_updated_at": func.coalesce(
                    insert_stmt.excluded.source_updated_at, Transfer.source_updated_at
                ),
                "updated_at": now,
            }
            if category is not None:
                update_values["category"] = insert_stmt.excluded.category

            upsert_stmt = insert_stmt.on_conflict_do_update(
                index_elements=["due_transfer_id"],
                set_=update_values,
                where=(Transfer.user_id == user_id) & newer_where,
            ).returning(Transfer)
            transfer = await session.scalar(upsert_stmt)
            await session.commit()
            if transfer is not None:
                return transfer
            existing = await session.scalar(
                select(Transfer).where(
                    Transfer.user_id == user_id,
                    Transfer.due_transfer_id == due_transfer_id,
                )
            )
            if existing is None:
                raise ConflictError(
                    "transfer_ownership_conflict",
                    "Transfer belongs to a different account.",
                )
            return existing
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc
