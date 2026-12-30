from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import exists, or_, select, update
from sqlalchemy.exc import SQLAlchemyError

from app.core.enums import NetworkFamily
from app.db.models import Profile, Wallet
from app.db.session import session_scope, translate_db_error


async def user_has_wallets(user_id: UUID) -> bool:
    """Return True if the user already has at least one wallet."""
    try:
        async with session_scope() as session:
            stmt = select(exists().where(Wallet.user_id == user_id))
            return bool(await session.scalar(stmt))
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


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
    """Atomically upsert a wallet and optionally promote it to the user's primary wallet."""
    try:
        async with session_scope() as session:
            await session.execute(select(Profile.id).where(Profile.id == user_id).with_for_update())
            now = datetime.now(UTC)
            if make_primary:
                await session.execute(
                    update(Wallet)
                    .where(Wallet.user_id == user_id, Wallet.is_primary.is_(True))
                    .values(is_primary=False, updated_at=now)
                )
                await session.flush()

            if due_wallet_id is not None:
                lookup_stmt = select(Wallet).where(
                    Wallet.user_id == user_id,
                    or_(Wallet.due_wallet_id == due_wallet_id, Wallet.address == address),
                )
            else:
                lookup_stmt = select(Wallet).where(
                    Wallet.user_id == user_id,
                    Wallet.address == address,
                )
            existing = await session.scalar(lookup_stmt)

            if existing is not None:
                existing.kind = kind
                existing.due_wallet_id = due_wallet_id or existing.due_wallet_id
                existing.address = address
                existing.network_family = network_family
                if make_primary:
                    existing.is_primary = True
                existing.updated_at = now
                wallet = existing
            else:
                wallet = Wallet(
                    user_id=user_id,
                    kind=kind,
                    due_wallet_id=due_wallet_id,
                    address=address,
                    network_family=network_family,
                    is_primary=make_primary,
                )
                session.add(wallet)

            await session.commit()
            await session.refresh(wallet)
            return wallet
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def promote_wallet_primary(user_id: UUID, wallet_id: UUID) -> Wallet | None:
    """Atomically promote an existing user wallet to primary without violating uniqueness."""
    try:
        async with session_scope() as session:
            await session.execute(select(Profile.id).where(Profile.id == user_id).with_for_update())
            wallet = await session.scalar(
                select(Wallet).where(Wallet.id == wallet_id, Wallet.user_id == user_id)
            )
            if wallet is None:
                return None

            now = datetime.now(UTC)
            await session.execute(
                update(Wallet)
                .where(
                    Wallet.user_id == user_id,
                    Wallet.id != wallet_id,
                    Wallet.is_primary.is_(True),
                )
                .values(is_primary=False, updated_at=now)
            )
            await session.flush()

            wallet.is_primary = True
            wallet.updated_at = now
            await session.commit()
            await session.refresh(wallet)
            return wallet
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def delete_user_wallet(user_id: UUID, wallet_id: UUID) -> Wallet | None:
    """Delete a user's wallet and promote the oldest remaining wallet if it was primary."""
    try:
        async with session_scope() as session:
            await session.execute(select(Profile.id).where(Profile.id == user_id).with_for_update())
            wallet = await session.scalar(
                select(Wallet).where(Wallet.id == wallet_id, Wallet.user_id == user_id)
            )
            if wallet is None:
                return None

            was_primary = wallet.is_primary
            await session.delete(wallet)
            await session.flush()

            if was_primary:
                next_wallet = await session.scalar(
                    select(Wallet)
                    .where(Wallet.user_id == user_id)
                    .order_by(Wallet.created_at.asc())
                    .limit(1)
                )
                if next_wallet is not None:
                    next_wallet.is_primary = True
                    next_wallet.updated_at = datetime.now(UTC)

            await session.commit()
            return wallet
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc
