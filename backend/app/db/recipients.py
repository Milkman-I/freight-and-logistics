from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import ConflictError
from app.db.models import Recipient
from app.db.session import session_scope, translate_db_error


async def list_user_recipients(user_id: UUID) -> list[Recipient]:
    """List all recipients (active and inactive) for a user ordered newest first."""
    try:
        async with session_scope() as session:
            stmt = (
                select(Recipient)
                .where(Recipient.user_id == user_id)
                .order_by(Recipient.created_at.desc())
            )
            return list((await session.scalars(stmt)).all())
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def list_user_active_recipients(user_id: UUID) -> list[Recipient]:
    """List active recipients for a user ordered newest first."""
    try:
        async with session_scope() as session:
            stmt = (
                select(Recipient)
                .where(Recipient.user_id == user_id, Recipient.is_active.is_(True))
                .order_by(Recipient.created_at.desc())
            )
            return list((await session.scalars(stmt)).all())
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def get_user_recipient(
    user_id: UUID,
    recipient_id: UUID,
    *,
    active_only: bool = False,
) -> Recipient | None:
    """Fetch a recipient owned by a user, optionally restricting to active rows."""
    try:
        async with session_scope() as session:
            stmt = select(Recipient).where(
                Recipient.id == recipient_id,
                Recipient.user_id == user_id,
            )
            if active_only:
                stmt = stmt.where(Recipient.is_active.is_(True))
            return await session.scalar(stmt)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def save_recipient(
    *,
    user_id: UUID,
    due_recipient_id: str,
    label: str,
    schema: str,
    is_external: bool,
    is_active: bool,
    details: dict[str, Any],
) -> Recipient:
    """Atomically upsert a recipient record on due_recipient_id."""
    now = datetime.now(UTC)
    try:
        async with session_scope() as session:
            insert_stmt = pg_insert(Recipient).values(
                id=uuid4(),
                user_id=user_id,
                due_recipient_id=due_recipient_id,
                label=label,
                schema=schema,
                is_external=is_external,
                is_active=is_active,
                details=details,
                created_at=now,
                updated_at=now,
            )
            upsert_stmt = insert_stmt.on_conflict_do_update(
                index_elements=["due_recipient_id"],
                set_={
                    "label": insert_stmt.excluded.label,
                    "schema": insert_stmt.excluded.schema,
                    "is_external": insert_stmt.excluded.is_external,
                    "is_active": insert_stmt.excluded.is_active,
                    "details": insert_stmt.excluded.details,
                    "updated_at": now,
                },
                where=(Recipient.user_id == user_id),
            ).returning(Recipient)
            recipient = await session.scalar(upsert_stmt)
            await session.commit()
            if recipient is not None:
                return recipient
            existing = await session.scalar(
                select(Recipient).where(
                    Recipient.user_id == user_id,
                    Recipient.due_recipient_id == due_recipient_id,
                )
            )
            if existing is None:
                raise ConflictError(
                    "recipient_ownership_conflict",
                    "Recipient belongs to a different account.",
                )
            return existing
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def deactivate_user_recipient(user_id: UUID, recipient_id: UUID) -> Recipient | None:
    """Soft-deactivate a recipient owned by a user and return the updated row."""
    try:
        async with session_scope() as session:
            recipient = await session.scalar(
                select(Recipient).where(
                    Recipient.id == recipient_id,
                    Recipient.user_id == user_id,
                )
            )
            if recipient is None:
                return None

            recipient.is_active = False
            recipient.updated_at = datetime.now(UTC)
            await session.commit()
            await session.refresh(recipient)
            return recipient
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc
