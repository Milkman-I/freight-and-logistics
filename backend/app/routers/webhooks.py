from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request

from app.config import get_settings
from app.core.errors import InvalidInputError
from app.services.webhooks import WebhookService, get_webhook_service

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


@router.post("/due")
async def due_webhook(
    request: Request,
    svc: Annotated[WebhookService, Depends(get_webhook_service)],
    x_webhook_signature: Annotated[str, Header(alias="X-Webhook-Signature")] = "",
) -> dict[str, Any]:
    """Receive and process signed Due Network webhook events."""
    max_bytes = get_settings().webhook_max_body_bytes
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > max_bytes:
                raise InvalidInputError(
                    "webhook_payload_too_large",
                    "Webhook payload exceeds maximum allowed size.",
                    status_code=413,
                )
        except ValueError:
            pass

    raw_body = await request.body()
    if len(raw_body) > max_bytes:
        raise InvalidInputError(
            "webhook_payload_too_large",
            "Webhook payload exceeds maximum allowed size.",
            status_code=413,
        )
    return await svc.process_due_webhook(raw_body, x_webhook_signature)
