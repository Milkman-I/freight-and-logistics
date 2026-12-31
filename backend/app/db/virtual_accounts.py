from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError

from app.core.enums import VirtualAccountStatus
from app.core.errors import ConflictError
from app.db.models import VirtualAccount, Wallet
from app.db.session import session_scope, translate_db_error
from app.utils.datetime import ensure_utc


async def list_user_virtual_accounts(user_id: UUID) -> list[VirtualAccount]:
    """List all virtual accounts for a user ordered oldest first."""
    try:
        async with session_scope() as session:
            stmt = (
                select(VirtualAccount)
                .where(VirtualAccount.user_id == user_id)
                .order_by(VirtualAccount.created_at.asc())
            )
            return list((await session.scalars(stmt)).all())
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def get_user_virtual_account(user_id: UUID, va_id: UUID) -> VirtualAccount | None:
    """Fetch a virtual account owned by a user."""
    try:
        async with session_scope() as session:
            stmt = select(VirtualAccount).where(
                VirtualAccount.id == va_id,
                VirtualAccount.user_id == user_id,
            )
            return await session.scalar(stmt)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def get_active_virtual_account(
    user_id: UUID,
    *,
    wallet_id: UUID,
    schema_in: str,
    currency_in: str,
    rail_out: str,
    currency_out: str,
) -> VirtualAccount | None:
    """Return the oldest pending or active virtual account matching the requested rail."""
    try:
        async with session_scope() as session:
            stmt = (
                select(VirtualAccount)
                .where(
                    VirtualAccount.user_id == user_id,
                    VirtualAccount.wallet_id == wallet_id,
                    VirtualAccount.schema_in == schema_in,
                    VirtualAccount.currency_in == currency_in,
                    VirtualAccount.rail_out == rail_out,
                    VirtualAccount.currency_out == currency_out,
                    VirtualAccount.status.in_(
                        (VirtualAccountStatus.PENDING, VirtualAccountStatus.ACTIVE)
                    ),
                )
                .order_by(VirtualAccount.created_at.asc())
                .limit(1)
            )
            return await session.scalar(stmt)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def get_va_wallet_sweep_info(
    user_id: UUID,
    due_va_id: str,
) -> tuple[UUID, str] | None:
    """Resolve (wallet_id, wallet_kind) for a user's virtual account in one SQL join."""
    try:
        async with session_scope() as session:
            stmt = (
                select(VirtualAccount.wallet_id, Wallet.kind)
                .join(Wallet, Wallet.id == VirtualAccount.wallet_id)
                .where(
                    VirtualAccount.user_id == user_id,
                    VirtualAccount.due_va_id == due_va_id,
                )
                .limit(1)
            )
            row = (await session.execute(stmt)).first()
            if row is None or row[0] is None:
                return None
            return row[0], str(row[1])
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def save_virtual_account(
    *,
    user_id: UUID,
    due_va_key: str,
    schema_in: str,
    currency_in: str,
    rail_out: str,
    currency_out: str,
    status: str,
    is_named: bool = False,
    wallet_id: UUID | None = None,
    due_va_id: str | None = None,
    reference: str | None = None,
    routing_number: str | None = None,
    account_number: str | None = None,
    iban: str | None = None,
    bank_name: str | None = None,
    beneficiary_name: str | None = None,
    details: dict[str, Any] | None = None,
    source_updated_at: datetime | None = None,
) -> VirtualAccount:
    """Atomically upsert a virtual account on due_va_key, preserving existing wallet_id if None."""
    norm_source_ts = ensure_utc(source_updated_at) if source_updated_at is not None else None
    now = datetime.now(UTC)
    newer_where = (
        VirtualAccount.source_updated_at.is_(None)
        if norm_source_ts is None
        else or_(
            VirtualAccount.source_updated_at.is_(None),
            VirtualAccount.source_updated_at <= norm_source_ts,
        )
    )
    try:
        async with session_scope() as session:
            insert_stmt = pg_insert(VirtualAccount).values(
                id=uuid4(),
                user_id=user_id,
                due_va_key=due_va_key,
                schema_in=schema_in,
                currency_in=currency_in,
                rail_out=rail_out,
                currency_out=currency_out,
                status=status,
                is_named=is_named,
                wallet_id=wallet_id,
                due_va_id=due_va_id,
                reference=reference,
                routing_number=routing_number,
                account_number=account_number,
                iban=iban,
                bank_name=bank_name,
                beneficiary_name=beneficiary_name,
                details=details,
                source_updated_at=norm_source_ts,
                created_at=now,
                updated_at=now,
            )
            upsert_stmt = insert_stmt.on_conflict_do_update(
                index_elements=["due_va_key"],
                set_={
                    "schema_in": insert_stmt.excluded.schema_in,
                    "currency_in": insert_stmt.excluded.currency_in,
                    "rail_out": insert_stmt.excluded.rail_out,
                    "currency_out": insert_stmt.excluded.currency_out,
                    "status": insert_stmt.excluded.status,
                    "is_named": insert_stmt.excluded.is_named,
                    "wallet_id": func.coalesce(
                        insert_stmt.excluded.wallet_id,
                        VirtualAccount.wallet_id,
                    ),
                    "due_va_id": insert_stmt.excluded.due_va_id,
                    "reference": insert_stmt.excluded.reference,
                    "routing_number": insert_stmt.excluded.routing_number,
                    "account_number": insert_stmt.excluded.account_number,
                    "iban": insert_stmt.excluded.iban,
                    "bank_name": insert_stmt.excluded.bank_name,
                    "beneficiary_name": insert_stmt.excluded.beneficiary_name,
                    "details": insert_stmt.excluded.details,
                    "source_updated_at": func.coalesce(
                        insert_stmt.excluded.source_updated_at,
                        VirtualAccount.source_updated_at,
                    ),
                    "updated_at": now,
                },
                where=(VirtualAccount.user_id == user_id) & newer_where,
            ).returning(VirtualAccount)
            va = await session.scalar(upsert_stmt)
            await session.commit()
            if va is not None:
                return va
            existing = await session.scalar(
                select(VirtualAccount).where(
                    VirtualAccount.user_id == user_id,
                    VirtualAccount.due_va_key == due_va_key,
                )
            )
            if existing is None:
                raise ConflictError(
                    "virtual_account_ownership_conflict",
                    "Virtual account belongs to a different account.",
                )
            return existing
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc
