import logging
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


# --- Exception Hierarchy ---


class AppError(Exception):
    """Base application exception rendered in the unified API error shape."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        fields: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.fields = fields


class InvalidInputError(AppError):
    """Raised when caller input or bank rail details fail validation (422 or 400)."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 422,
        fields: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(status_code, code, message, fields=fields)


class AuthenticationError(AppError):
    """Raised when credentials or bearer/refresh tokens are missing or invalid (401)."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        fields: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(401, code, message, fields=fields)


class PermissionDeniedError(AppError):
    """Raised when an authenticated caller lacks permission or account eligibility (403)."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        fields: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(403, code, message, fields=fields)


class NotFoundError(AppError):
    """Raised when a requested resource does not exist or is not owned by the caller (404)."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        fields: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(404, code, message, fields=fields)


class ConflictError(AppError):
    """Raised on database uniqueness conflicts or invalid resource state transitions (409)."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        fields: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(409, code, message, fields=fields)


class RateLimitError(AppError):
    """Raised when an auth or API sliding-window rate limit is exceeded (429)."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        fields: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(429, code, message, fields=fields)


class TransferLimitError(AppError):
    """Raised when an outbound transfer breaches per-tx (400) or 24h rolling (429) limits."""


class ServiceUnavailableError(AppError):
    """Raised when required server configuration or database connectivity is unavailable (503)."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        fields: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(503, code, message, fields=fields)


class DatabaseError(AppError):
    """Raised on unexpected internal database failures (500)."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        fields: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(500, code, message, fields=fields)


class DueUpstreamError(AppError):
    """Raised when the Due Network API fails, times out, or returns invalid data."""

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
        super().__init__(status_code, code, message, fields=fields)
        self.request_id = request_id
        self.raw = raw or {}


# --- FastAPI Handler ---


async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    """Render AppError in the unified API error shape."""
    request_id = exc.request_id if isinstance(exc, DueUpstreamError) else None
    if request_id or exc.status_code >= 500:
        logger.warning(
            "API error status=%s code=%s request_id=%s message=%s",
            exc.status_code,
            exc.code,
            request_id,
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


async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """Render FastAPI/Pydantic 422 validation errors in the unified API error shape."""
    fields: dict[str, str] = {}
    first_message = "Request validation failed."
    for idx, err in enumerate(exc.errors()):
        loc_parts = [
            str(part) for part in err.get("loc", ()) if part not in {"body", "query", "path"}
        ]
        field_key = ".".join(loc_parts) or "request"
        msg = str(err.get("msg") or "Invalid value")
        if idx == 0:
            first_message = msg
        fields[field_key] = msg

    return JSONResponse(
        status_code=422,
        content={
            "detail": {
                "code": "validation_error",
                "message": first_message,
                "fields": fields or None,
            }
        },
    )


async def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Render Starlette/FastAPI HTTPExceptions in the unified API error shape."""
    if isinstance(exc.detail, dict) and {"code", "message"} <= exc.detail.keys():
        content: dict[str, Any] = {"detail": exc.detail}
    else:
        message = str(exc.detail) if exc.detail else f"HTTP {exc.status_code}"
        content = {
            "detail": {
                "code": f"http_{exc.status_code}",
                "message": message,
                "fields": None,
            }
        }
    return JSONResponse(status_code=exc.status_code, content=content, headers=exc.headers)
