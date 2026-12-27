from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.auth import get_current_user
from app.schemas.auth import CurrentUser
from app.schemas.transfers import CreateRecipientRequest, RecipientListResponse, RecipientResponse
from app.services.recipients import RecipientService, get_recipient_service

router = APIRouter(prefix="/api/recipients", tags=["recipients"])


@router.get("", response_model=RecipientListResponse)
async def list_recipients(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[RecipientService, Depends(get_recipient_service)],
    sync: bool = Query(default=False),
) -> RecipientListResponse:
    """List active payout recipients for the authenticated user."""
    return RecipientListResponse(recipients=await svc.list_recipients(user, sync=sync))


@router.post("", response_model=RecipientResponse)
async def create_recipient(
    payload: CreateRecipientRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[RecipientService, Depends(get_recipient_service)],
) -> RecipientResponse:
    """Create a new payout recipient on Due."""
    return await svc.create_recipient(user, payload)


@router.get("/{recipient_id}", response_model=RecipientResponse)
async def get_recipient(
    recipient_id: UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[RecipientService, Depends(get_recipient_service)],
    sync: bool = Query(default=True),
) -> RecipientResponse:
    """Fetch a recipient by ID."""
    return await svc.get_recipient(user, recipient_id, sync=sync)


@router.delete("/{recipient_id}", response_model=RecipientResponse)
async def delete_recipient(
    recipient_id: UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[RecipientService, Depends(get_recipient_service)],
) -> RecipientResponse:
    """Delete a payout recipient."""
    return await svc.delete_recipient(user, recipient_id)
