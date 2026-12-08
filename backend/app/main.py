from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.clients.due import close_due_client
from app.clients.supabase import close_supabase_client
from app.config import get_settings
from app.core.errors import DueAPIError, due_api_error_handler
from app.routers import (
    admin,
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


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Close shared Due and Supabase async clients cleanly on application shutdown."""
    try:
        yield
    finally:
        await close_due_client()
        await close_supabase_client()


def create_app() -> FastAPI:
    """Create and configure the F&L FastAPI application."""
    settings = get_settings()
    app = FastAPI(title="F&L Backend API", version="0.1.0", lifespan=lifespan)

    app.add_exception_handler(DueAPIError, due_api_error_handler)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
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
