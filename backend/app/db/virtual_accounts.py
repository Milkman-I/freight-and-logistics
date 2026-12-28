from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.core.enums import VirtualAccountStatus
from app.db.models import VirtualAccount
from app.db.session import session_scope, translate_db_error
from app.utils.datetime import ensure_utc, is_older_event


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
    """Upsert a virtual account on due_va_key, ignoring stale updates."""
    norm_source_ts = ensure_utc(source_updated_at) if source_updated_at is not None else None
    try:
        async with session_scope() as session:
            existing = await session.scalar(
                select(VirtualAccount)
                .where(
                    VirtualAccount.user_id == user_id,
                    VirtualAccount.due_va_key == due_va_key,
                )
                .with_for_update()
            )
            if existing is not None:
                if is_older_event(norm_source_ts, existing.source_updated_at):
                    return existing
                existing.schema_in = schema_in
                existing.currency_in = currency_in
                existing.rail_out = rail_out
                existing.currency_out = currency_out
                existing.status = status
                existing.is_named = is_named
                if wallet_id is not None:
                    existing.wallet_id = wallet_id
                existing.due_va_id = due_va_id
                existing.reference = reference
                existing.routing_number = routing_number
                existing.account_number = account_number
                existing.iban = iban
                existing.bank_name = bank_name
                existing.beneficiary_name = beneficiary_name
                existing.details = details
                if norm_source_ts is not None:
                    existing.source_updated_at = norm_source_ts
                existing.updated_at = datetime.now(UTC)
                va = existing
            else:
                va = VirtualAccount(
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
                )
                session.add(va)

            await session.commit()
            await session.refresh(va)
            return va
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc
