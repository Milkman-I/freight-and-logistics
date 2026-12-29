import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from app.clients.due import close_due_client
from app.config import get_settings
from app.core.errors import AppError, app_error_handler
from app.db.session import close_db, sqlalchemy_error_handler
from app.routers import (
    admin,
    auth,
    compliance,
    health,
    meta,
    onboarding,
    recipients,
    sandbox,
    transfers,
    virtual_accounts,
    wallets,
    webhooks,
)
from app.services.drift_check import run_drift_check_loop
from app.services.reconciliation import run_reconciliation_loop


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage background workers and close shared clients cleanly on shutdown."""
    settings = get_settings()
    bg_tasks: list[asyncio.Task[None]] = []
    if settings.reconciliation_interval_seconds > 0:
        bg_tasks.append(
            asyncio.create_task(run_reconciliation_loop(settings.reconciliation_interval_seconds))
        )
    if settings.drift_check_interval_seconds > 0:
        bg_tasks.append(
            asyncio.create_task(run_drift_check_loop(settings.drift_check_interval_seconds))
        )
    try:
        yield
    finally:
        for task in bg_tasks:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        await close_due_client()
        await close_db()


def create_app() -> FastAPI:
    """Create and configure the F&L FastAPI application."""
    settings = get_settings()
    app = FastAPI(title="F&L Backend API", version="0.1.0", lifespan=lifespan)

    app.add_exception_handler(AppError, app_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(SQLAlchemyError, sqlalchemy_error_handler)  # type: ignore[arg-type]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(meta.router)
    app.include_router(onboarding.router)
    app.include_router(compliance.router)
    app.include_router(wallets.router)
    app.include_router(virtual_accounts.router)
    app.include_router(recipients.router)
    app.include_router(transfers.router)
    app.include_router(webhooks.router)
    app.include_router(sandbox.router)
    app.include_router(admin.router)
    return app


app = create_app()
