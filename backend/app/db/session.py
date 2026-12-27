import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy import event
from sqlalchemy.exc import DataError, IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from app.config import Settings, get_settings
from app.core.errors import (
    AppError,
    ConflictError,
    DatabaseError,
    InvalidInputError,
    ServiceUnavailableError,
    app_error_handler,
)

logger = logging.getLogger(__name__)

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def _enable_sqlite_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
    """Enable SQLite foreign key enforcement on every DBAPI connection."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


def create_engine_from_url(database_url: str) -> AsyncEngine:
    """Create a configured AsyncEngine for PostgreSQL (asyncpg) or SQLite (aiosqlite)."""
    url = database_url.strip()
    if url.startswith("sqlite"):
        if ":memory:" in url or url in {"sqlite+aiosqlite://", "sqlite://"}:
            engine = create_async_engine(
                url,
                poolclass=StaticPool,
                connect_args={"check_same_thread": False},
            )
        else:
            engine = create_async_engine(
                url,
                connect_args={"check_same_thread": False},
            )
        event.listen(engine.sync_engine, "connect", _enable_sqlite_foreign_keys)
        return engine

    return create_async_engine(
        url,
        pool_size=10,
        max_overflow=10,
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args={"command_timeout": 30},
    )


def configure_engine(engine: AsyncEngine) -> None:
    """Bind an explicit AsyncEngine and refresh the module session factory."""
    global _engine, _session_factory
    _engine = engine
    _session_factory = async_sessionmaker(engine, expire_on_commit=False)


def get_engine(settings: Settings | None = None) -> AsyncEngine:
    """Return the active AsyncEngine, lazily initializing from Settings when unset."""
    global _engine, _session_factory
    if _engine is not None and settings is None:
        return _engine

    cfg = settings or get_settings()
    database_url = cfg.database_url.strip()
    if not database_url:
        raise ServiceUnavailableError(
            "database_not_configured",
            "DATABASE_URL is not configured.",
        )

    if _engine is None:
        _engine = create_engine_from_url(database_url)
        _session_factory = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the async session factory bound to the active engine."""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(get_engine(), expire_on_commit=False)
    return _session_factory


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """Yield an AsyncSession bound to the active engine and roll back on exceptions."""
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def close_db() -> None:
    """Dispose the active AsyncEngine and clear cached session factory state."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None


def translate_db_error(exc: SQLAlchemyError) -> AppError:
    """Map a SQLAlchemy exception to a normalized AppError without leaking SQL."""
    if isinstance(exc, IntegrityError):
        logger.warning("Database %s: %s", type(exc).__name__, exc)
        return ConflictError("db_conflict", "A database conflict occurred.")
    if isinstance(exc, DataError):
        logger.warning("Database %s: %s", type(exc).__name__, exc)
        return InvalidInputError(
            "invalid_db_input", "Invalid data provided for database operation."
        )
    if isinstance(exc, OperationalError):
        logger.error("Database %s: %s", type(exc).__name__, exc, exc_info=exc)
        return ServiceUnavailableError(
            "database_unavailable", "Database is temporarily unavailable."
        )
    logger.error("Database %s: %s", type(exc).__name__, exc, exc_info=exc)
    return DatabaseError("database_error", "An unexpected database error occurred.")


async def sqlalchemy_error_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    """Translate unexpected SQLAlchemy errors into the unified API error response."""
    return await app_error_handler(request, translate_db_error(exc))
