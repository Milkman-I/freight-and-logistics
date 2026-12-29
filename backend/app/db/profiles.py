from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import ColumnElement, String, cast, or_, select
from sqlalchemy.exc import SQLAlchemyError

from app.db.models import Profile
from app.db.session import session_scope, translate_db_error

_UPDATABLE_PROFILE_COLUMNS: frozenset[str] = frozenset(
    col.name for col in Profile.__table__.columns if col.name != "id"
)


async def get_profile(user_id: UUID) -> Profile | None:
    """Fetch a profile by primary UUID."""
    try:
        async with session_scope() as session:
            return await session.get(Profile, user_id)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def get_profile_by_canonical_email(canonical_email: str) -> Profile | None:
    """Fetch a profile by its normalized canonical email."""
    try:
        async with session_scope() as session:
            stmt = select(Profile).where(Profile.canonical_email == canonical_email)
            return await session.scalar(stmt)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def get_profile_by_due_account(due_account_id: str) -> Profile | None:
    """Fetch a profile by its Due Network account ID."""
    try:
        async with session_scope() as session:
            stmt = select(Profile).where(Profile.due_account_id == due_account_id)
            return await session.scalar(stmt)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def list_profiles_with_due_account() -> list[Profile]:
    """List all profiles linked to a Due account ordered oldest first."""
    try:
        async with session_scope() as session:
            stmt = (
                select(Profile)
                .where(Profile.due_account_id.is_not(None))
                .order_by(Profile.created_at.asc())
            )
            return list((await session.scalars(stmt)).all())
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def list_profiles(
    *,
    search: str | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> list[Profile]:
    """List profiles newest first with optional case-insensitive search and pagination."""
    try:
        async with session_scope() as session:
            stmt = select(Profile).order_by(Profile.created_at.desc())
            term = search.strip() if search is not None else ""
            if term:
                pattern = f"%{term}%"
                conditions: list[ColumnElement[bool]] = [
                    Profile.email.ilike(pattern),
                    Profile.full_name.ilike(pattern),
                    Profile.due_account_id.ilike(pattern),
                    cast(Profile.id, String).ilike(pattern),
                ]
                try:
                    parsed_uuid = UUID(term)
                except ValueError:
                    parsed_uuid = None
                if parsed_uuid is not None:
                    conditions.append(Profile.id == parsed_uuid)
                stmt = stmt.where(or_(*conditions))
            if offset:
                stmt = stmt.offset(offset)
            if limit is not None:
                stmt = stmt.limit(limit)
            return list((await session.scalars(stmt)).all())
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def create_profile(
    *,
    email: str,
    canonical_email: str,
    password_hash: str | None,
    full_name: str = "",
    must_reset_password: bool = False,
    app_fee_bps: int = 250,
) -> Profile:
    """Create and persist a new user profile."""
    try:
        async with session_scope() as session:
            profile = Profile(
                email=email,
                canonical_email=canonical_email,
                password_hash=password_hash,
                full_name=full_name,
                must_reset_password=must_reset_password,
                app_fee_bps=app_fee_bps,
            )
            session.add(profile)
            await session.commit()
            await session.refresh(profile)
            return profile
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def update_profile(user_id: UUID, **values: object) -> Profile | None:
    """Update allowed columns on a user's profile and bump updated_at."""
    unknown = sorted(set(values) - _UPDATABLE_PROFILE_COLUMNS)
    if unknown:
        raise ValueError(f"Unknown profile column(s): {', '.join(unknown)}")

    try:
        async with session_scope() as session:
            profile = await session.get(Profile, user_id)
            if profile is None:
                return None
            for key, value in values.items():
                setattr(profile, key, value)
            profile.updated_at = datetime.now(UTC)
            await session.commit()
            await session.refresh(profile)
            return profile
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc
