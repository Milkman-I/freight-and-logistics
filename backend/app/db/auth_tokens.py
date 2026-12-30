from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy import CursorResult, delete, or_, select, update
from sqlalchemy.exc import SQLAlchemyError

from app.db.models import PasswordResetToken, Profile, RefreshToken
from app.db.session import session_scope, translate_db_error
from app.utils.datetime import ensure_utc

# --- Refresh Tokens ---


async def create_refresh_token(
    *,
    user_id: UUID,
    token_hash: str,
    family_id: UUID,
    expires_at: datetime,
) -> RefreshToken:
    """Insert a hashed refresh token belonging to a token family."""
    try:
        async with session_scope() as session:
            token = RefreshToken(
                user_id=user_id,
                token_hash=token_hash,
                family_id=family_id,
                expires_at=ensure_utc(expires_at),
            )
            session.add(token)
            await session.commit()
            await session.refresh(token)
            return token
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def get_refresh_token_by_hash(token_hash: str) -> RefreshToken | None:
    """Fetch a refresh token by its SHA-256 hash."""
    try:
        async with session_scope() as session:
            stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
            return await session.scalar(stmt)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def rotate_refresh_token(
    old_token_id: UUID,
    *,
    user_id: UUID,
    family_id: UUID,
    new_token_hash: str,
    expires_at: datetime,
) -> RefreshToken:
    """Atomically revoke old_token_id (if still active) and insert its replacement."""
    try:
        async with session_scope() as session:
            now = datetime.now(UTC)
            revoked_id = (
                await session.execute(
                    update(RefreshToken)
                    .where(
                        RefreshToken.id == old_token_id,
                        RefreshToken.user_id == user_id,
                        RefreshToken.family_id == family_id,
                        RefreshToken.revoked_at.is_(None),
                    )
                    .values(revoked_at=now)
                    .returning(RefreshToken.id)
                )
            ).scalar_one_or_none()
            if revoked_id is None:
                raise ValueError("refresh_token_already_revoked")

            new_token = RefreshToken(
                user_id=user_id,
                token_hash=new_token_hash,
                family_id=family_id,
                expires_at=ensure_utc(expires_at),
            )
            session.add(new_token)
            await session.commit()
            await session.refresh(new_token)
            return new_token
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def revoke_refresh_token_by_hash(token_hash: str) -> bool:
    """Revoke an unrevoked refresh token by hash; return True if a row was updated."""
    try:
        async with session_scope() as session:
            now = datetime.now(UTC)
            revoked_id = (
                await session.execute(
                    update(RefreshToken)
                    .where(
                        RefreshToken.token_hash == token_hash,
                        RefreshToken.revoked_at.is_(None),
                    )
                    .values(revoked_at=now)
                    .returning(RefreshToken.id)
                )
            ).scalar_one_or_none()
            await session.commit()
            return revoked_id is not None
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def revoke_refresh_family(family_id: UUID) -> int:
    """Revoke all unrevoked refresh tokens in a family and return the count revoked."""
    try:
        async with session_scope() as session:
            now = datetime.now(UTC)
            result = await session.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.family_id == family_id,
                    RefreshToken.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            await session.commit()
            return int(cast(CursorResult[Any], result).rowcount or 0)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def revoke_all_user_refresh_tokens(user_id: UUID) -> int:
    """Revoke every active refresh token owned by user_id and return count revoked."""
    try:
        async with session_scope() as session:
            now = datetime.now(UTC)
            result = await session.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.user_id == user_id,
                    RefreshToken.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            await session.commit()
            return int(cast(CursorResult[Any], result).rowcount or 0)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


# --- Password Reset Tokens ---


async def invalidate_user_password_reset_tokens(user_id: UUID) -> int:
    """Mark all unused password reset tokens for user_id as used."""
    try:
        async with session_scope() as session:
            now = datetime.now(UTC)
            result = await session.execute(
                update(PasswordResetToken)
                .where(
                    PasswordResetToken.user_id == user_id,
                    PasswordResetToken.used_at.is_(None),
                )
                .values(used_at=now)
            )
            await session.commit()
            return int(cast(CursorResult[Any], result).rowcount or 0)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def create_password_reset_token(
    *,
    user_id: UUID,
    token_hash: str,
    expires_at: datetime,
) -> PasswordResetToken:
    """Insert a single-use hashed password reset token."""
    try:
        async with session_scope() as session:
            token = PasswordResetToken(
                user_id=user_id,
                token_hash=token_hash,
                expires_at=ensure_utc(expires_at),
            )
            session.add(token)
            await session.commit()
            await session.refresh(token)
            return token
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def get_valid_password_reset_token_by_hash(
    token_hash: str,
    *,
    now: datetime | None = None,
) -> PasswordResetToken | None:
    """Fetch an unused, unexpired password reset token by its SHA-256 hash."""
    try:
        async with session_scope() as session:
            effective_now = ensure_utc(now) if now is not None else datetime.now(UTC)
            stmt = select(PasswordResetToken).where(
                PasswordResetToken.token_hash == token_hash,
                PasswordResetToken.used_at.is_(None),
                PasswordResetToken.expires_at > effective_now,
            )
            return await session.scalar(stmt)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def consume_password_reset_and_set_password(
    token_hash: str,
    *,
    new_password_hash: str,
    now: datetime | None = None,
) -> Profile | None:
    """Atomically consume a valid reset token, update password, and revoke all sessions."""
    try:
        async with session_scope() as session:
            effective_now = ensure_utc(now) if now is not None else datetime.now(UTC)
            user_id = (
                await session.execute(
                    update(PasswordResetToken)
                    .where(
                        PasswordResetToken.token_hash == token_hash,
                        PasswordResetToken.used_at.is_(None),
                        PasswordResetToken.expires_at > effective_now,
                    )
                    .values(used_at=effective_now)
                    .returning(PasswordResetToken.user_id)
                )
            ).scalar_one_or_none()
            if user_id is None:
                return None

            profile = await session.get(Profile, user_id)
            if profile is None:
                await session.rollback()
                return None

            profile.password_hash = new_password_hash
            profile.must_reset_password = False
            profile.updated_at = effective_now

            await session.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.user_id == profile.id,
                    RefreshToken.revoked_at.is_(None),
                )
                .values(revoked_at=effective_now)
            )
            await session.commit()
            await session.refresh(profile)
            return profile
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def update_password_and_revoke_sessions(
    user_id: UUID,
    *,
    new_password_hash: str,
) -> Profile | None:
    """Atomically update a user's password hash and revoke all existing refresh tokens."""
    try:
        async with session_scope() as session:
            profile = await session.get(Profile, user_id)
            if profile is None:
                return None
            now = datetime.now(UTC)
            profile.password_hash = new_password_hash
            profile.must_reset_password = False
            profile.updated_at = now
            await session.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.user_id == user_id,
                    RefreshToken.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            await session.commit()
            await session.refresh(profile)
            return profile
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


# --- Retention Cleanup ---


async def prune_expired_auth_tokens(older_than: datetime) -> int:
    """Delete expired or revoked refresh and password-reset tokens older than cutoff."""
    cutoff = ensure_utc(older_than)
    try:
        async with session_scope() as session:
            res_refresh = await session.execute(
                delete(RefreshToken).where(
                    or_(
                        RefreshToken.expires_at < cutoff,
                        RefreshToken.revoked_at < cutoff,
                    )
                )
            )
            res_reset = await session.execute(
                delete(PasswordResetToken).where(
                    or_(
                        PasswordResetToken.expires_at < cutoff,
                        PasswordResetToken.used_at < cutoff,
                    )
                )
            )
            await session.commit()
            return int(cast(CursorResult[Any], res_refresh).rowcount or 0) + int(
                cast(CursorResult[Any], res_reset).rowcount or 0
            )
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc
