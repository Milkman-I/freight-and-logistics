import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DataError, IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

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


# --- Internal Engine Resolution ---


def _get_engine(settings: Settings | None = None) -> AsyncEngine:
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
        _engine = create_engine_from_url(
            database_url,
            pool_size=cfg.db_pool_size,
            max_overflow=cfg.db_max_overflow,
            pool_recycle=cfg.db_pool_recycle_seconds,
            command_timeout=cfg.db_command_timeout_seconds,
        )
        _session_factory = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


def _get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(_get_engine(), expire_on_commit=False)
    return _session_factory


# --- Engine & Session Lifecycle ---


def create_engine_from_url(
    database_url: str,
    *,
    pool_size: int = 10,
    max_overflow: int = 10,
    pool_recycle: int = 1800,
    command_timeout: int = 30,
) -> AsyncEngine:
    """Create a configured async PostgreSQL engine with connection pooling."""
    return create_async_engine(
        database_url.strip(),
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_pre_ping=True,
        pool_recycle=pool_recycle,
        connect_args={"command_timeout": command_timeout},
    )


def configure_engine(engine: AsyncEngine) -> None:
    """Bind an explicit AsyncEngine and refresh the module session factory."""
    global _engine, _session_factory
    _engine = engine
    _session_factory = async_sessionmaker(engine, expire_on_commit=False)


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """Yield an AsyncSession bound to the active engine and roll back on exceptions."""
    factory = _get_session_factory()
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def check_db_ready() -> bool:
    """Execute a lightweight SELECT 1 probe to verify database readiness."""
    try:
        async with session_scope() as session:
            await session.execute(text("SELECT 1"))
        return True
    except (SQLAlchemyError, ServiceUnavailableError) as exc:
        logger.warning("Database readiness probe failed: %s", type(exc).__name__)
        return False


async def close_db() -> None:
    """Dispose the active AsyncEngine and clear cached session factory state."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None


# --- Database Error Translation ---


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
