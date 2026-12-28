from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request

from app.services.webhooks import WebhookService, get_webhook_service

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


@router.post("/due")
async def due_webhook(
    request: Request,
    svc: Annotated[WebhookService, Depends(get_webhook_service)],
    x_webhook_signature: Annotated[str, Header(alias="X-Webhook-Signature")] = "",
) -> dict[str, Any]:
    """Receive and process signed Due Network webhook events."""
    raw_body = await request.body()
    return await svc.process_due_webhook(raw_body, x_webhook_signature)
