import logging
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)


class DueAPIError(Exception):
    """Normalized error raised when Due API rejects a request or platform rules fail."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        fields: dict[str, Any] | None = None,
        request_id: str | None = None,
        raw: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.fields = fields
        self.request_id = request_id
        self.raw = raw or {}


async def due_api_error_handler(_request: Request, exc: DueAPIError) -> JSONResponse:
    """Render DueAPIError in the unified API error shape."""
    if exc.request_id or exc.status_code >= 500:
        logger.warning(
            "API error status=%s code=%s request_id=%s message=%s",
            exc.status_code,
            exc.code,
            exc.request_id,
            exc.message,
        )
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": {
                "code": exc.code,
                "message": exc.message,
                "fields": exc.fields,
            }
        },
    )


async def sqlalchemy_error_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    """Translate unexpected SQLAlchemy errors into the unified API error response."""
    from app.db.session import translate_db_error

    return await due_api_error_handler(request, translate_db_error(exc))
