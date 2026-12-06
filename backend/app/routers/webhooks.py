from typing import Any

from fastapi import APIRouter, Header, Request

from app.core.errors import DueAPIError
from app.services.webhooks import process_due_webhook

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])

_MAX_WEBHOOK_BYTES = 1_048_576  # 1 MiB


@router.post("/due")
async def receive_due_webhook(
    request: Request,
    x_webhook_signature: str = Header(default="", alias="X-Webhook-Signature"),
) -> dict[str, Any]:
    """Receive and Ed25519-verify Due Network webhook events."""
    raw_body = await request.body()
    if len(raw_body) > _MAX_WEBHOOK_BYTES:
        raise DueAPIError(413, "payload_too_large", "Webhook payload exceeds 1 MiB limit.")
    return await process_due_webhook(raw_body, x_webhook_signature)
