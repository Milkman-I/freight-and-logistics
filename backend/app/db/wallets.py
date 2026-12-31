from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import delete, exists, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError

from app.core.enums import NetworkFamily
from app.core.errors import DatabaseError
from app.db.models import Profile, Wallet
from app.db.session import session_scope, translate_db_error


async def list_user_wallets(user_id: UUID) -> list[Wallet]:
    """List all wallets owned by a user ordered oldest first."""
    try:
        async with session_scope() as session:
            stmt = select(Wallet).where(Wallet.user_id == user_id).order_by(Wallet.created_at.asc())
            return list((await session.scalars(stmt)).all())
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def get_user_wallet(user_id: UUID, wallet_id: UUID) -> Wallet | None:
    """Fetch a single wallet owned by a user."""
    try:
        async with session_scope() as session:
            stmt = select(Wallet).where(Wallet.id == wallet_id, Wallet.user_id == user_id)
            return await session.scalar(stmt)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def get_user_wallet_by_address(user_id: UUID, address: str) -> Wallet | None:
    """Fetch a user's wallet by normalized address."""
    try:
        async with session_scope() as session:
            stmt = select(Wallet).where(Wallet.user_id == user_id, Wallet.address == address)
            return await session.scalar(stmt)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def get_user_wallet_by_due_id(user_id: UUID, due_wallet_id: str) -> Wallet | None:
    """Fetch a user's wallet by its Due wallet ID."""
    try:
        async with session_scope() as session:
            stmt = select(Wallet).where(
                Wallet.user_id == user_id,
                Wallet.due_wallet_id == due_wallet_id,
            )
            return await session.scalar(stmt)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def save_wallet(
    *,
    user_id: UUID,
    kind: str,
    due_wallet_id: str | None,
    address: str,
    network_family: str = NetworkFamily.EVM,
    make_primary: bool = False,
) -> Wallet:
    """Atomically upsert a wallet and set profiles.primary_wallet_id if requested or unset."""
    now = datetime.now(UTC)
    try:
        async with session_scope() as session:
            insert_stmt = pg_insert(Wallet).values(
                id=uuid4(),
                user_id=user_id,
                kind=kind,
                due_wallet_id=due_wallet_id,
                address=address,
                network_family=network_family,
                created_at=now,
                updated_at=now,
            )
            upsert_stmt = insert_stmt.on_conflict_do_update(
                constraint="wallets_user_address_uidx",
                set_={
                    "kind": insert_stmt.excluded.kind,
                    "due_wallet_id": func.coalesce(
                        insert_stmt.excluded.due_wallet_id, Wallet.due_wallet_id
                    ),
                    "network_family": insert_stmt.excluded.network_family,
                    "updated_at": now,
                },
            ).returning(Wallet)
            wallet = await session.scalar(upsert_stmt)
            if wallet is None:
                raise DatabaseError("wallet_upsert_failed", "Failed to save wallet.")

            primary_stmt = update(Profile).where(Profile.id == user_id)
            if not make_primary:
                primary_stmt = primary_stmt.where(Profile.primary_wallet_id.is_(None))
            await session.execute(primary_stmt.values(primary_wallet_id=wallet.id, updated_at=now))

            await session.commit()
            return wallet
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def promote_wallet_primary(user_id: UUID, wallet_id: UUID) -> Wallet | None:
    """Atomically promote an existing user wallet to primary via profiles.primary_wallet_id."""
    try:
        async with session_scope() as session:
            wallet = await session.scalar(
                select(Wallet).where(Wallet.id == wallet_id, Wallet.user_id == user_id)
            )
            if wallet is None:
                return None

            promoted_id = await session.scalar(
                update(Profile)
                .where(
                    Profile.id == user_id,
                    exists().where(Wallet.id == wallet_id, Wallet.user_id == user_id),
                )
                .values(primary_wallet_id=wallet_id, updated_at=datetime.now(UTC))
                .returning(Profile.primary_wallet_id)
            )
            if promoted_id is None:
                return None

            await session.commit()
            return wallet
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def delete_user_wallet(user_id: UUID, wallet_id: UUID) -> Wallet | None:
    """Delete a user's wallet and promote the oldest remaining wallet if it was primary."""
    try:
        async with session_scope() as session:
            wallet: Wallet | None = await session.scalar(
                delete(Wallet)
                .where(Wallet.id == wallet_id, Wallet.user_id == user_id)
                .returning(Wallet)
            )
            if wallet is None:
                return None

            next_wallet_subq = (
                select(Wallet.id)
                .where(Wallet.user_id == user_id)
                .order_by(Wallet.created_at.asc(), Wallet.id.asc())
                .limit(1)
                .scalar_subquery()
            )
            await session.execute(
                update(Profile)
                .where(Profile.id == user_id, Profile.primary_wallet_id.is_(None))
                .values(primary_wallet_id=next_wallet_subq, updated_at=datetime.now(UTC))
            )

            await session.commit()
            return wallet
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc
