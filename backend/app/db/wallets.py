from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError

from app.core.enums import NetworkFamily, WalletKind
from app.db.models import Wallet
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


async def get_user_vault_wallet(user_id: UUID) -> Wallet | None:
    """Fetch the user's Due MPC Vault wallet if provisioned."""
    try:
        async with session_scope() as session:
            stmt = select(Wallet).where(
                Wallet.user_id == user_id,
                Wallet.kind == WalletKind.DUE_VAULT,
            )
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
    due_vault_key_id: str | None,
    address: str,
    network_family: str = NetworkFamily.EVM,
    make_primary: bool = False,
) -> Wallet:
    """Atomically upsert a wallet and optionally promote it to the user's primary wallet."""
    try:
        async with session_scope() as session:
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
                    Wallet.due_wallet_id == due_wallet_id,
                )
            else:
                lookup_stmt = select(Wallet).where(
                    Wallet.user_id == user_id,
                    Wallet.address == address,
                )
            existing = await session.scalar(lookup_stmt)

            if existing is not None:
                existing.kind = kind
                existing.due_wallet_id = due_wallet_id
                existing.due_vault_key_id = due_vault_key_id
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
                    due_vault_key_id=due_vault_key_id,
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
