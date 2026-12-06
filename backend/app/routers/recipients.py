from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.core.auth import CurrentUser, get_current_user
from app.schemas.transfers import CreateRecipientRequest
from app.services import recipients as svc

router = APIRouter(prefix="/api/recipients", tags=["recipients"])


@router.get("")
async def list_recipients(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    sync: bool = Query(default=False),
) -> dict[str, list[dict[str, Any]]]:
    """List active payout recipients for the authenticated user."""
    return {"recipients": await svc.list_recipients(user, sync=sync)}


@router.post("")
async def create_recipient(
    payload: CreateRecipientRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, Any]:
    """Create a new payout recipient on Due."""
    return await svc.create_recipient(user, payload)


@router.get("/{recipient_id}")
async def get_recipient(
    recipient_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, Any]:
    """Fetch a recipient by ID."""
    return await svc.get_recipient(user, recipient_id)


@router.delete("/{recipient_id}")
async def delete_recipient(
    recipient_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, Any]:
    """Delete a payout recipient."""
    return await svc.delete_recipient(user, recipient_id)
