import asyncio
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.clients.due import close_due_client
from app.config import Settings, get_settings
from app.core.errors import (
    AppError,
    app_error_handler,
    http_exception_handler,
    validation_error_handler,
)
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

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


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


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Create and configure the F&L FastAPI application."""
    settings = settings_override or get_settings()
    docs_disabled = settings.is_live
    app = FastAPI(
        title="F&L Backend API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if docs_disabled else "/docs",
        redoc_url=None if docs_disabled else "/redoc",
        openapi_url=None if docs_disabled else "/openapi.json",
    )

    app.add_exception_handler(AppError, app_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(SQLAlchemyError, sqlalchemy_error_handler)  # type: ignore[arg-type]

    @app.middleware("http")
    async def request_id_and_security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        raw_req_id = (request.headers.get("x-request-id") or "").strip()
        request_id = raw_req_id if _REQUEST_ID_RE.match(raw_req_id) else uuid4().hex
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Accept",
            "X-Admin-Key",
            "X-Request-ID",
            "X-Webhook-Signature",
        ],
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
