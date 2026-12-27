from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.auth import get_current_user
from app.schemas.auth import CurrentUser
from app.schemas.meta import JsonValue
from app.schemas.transfers import (
    CreateTransferRequest,
    TransferExecutionResponse,
    TransferInformationRequestsResponse,
    TransferListResponse,
    TransferQuoteRequest,
    TransferResponse,
)
from app.services import transfers as svc

router = APIRouter(prefix="/api/transfers", tags=["transfers"])


@router.post("/estimate")
async def estimate_transfer(
    payload: TransferQuoteRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> JsonValue:
    """Estimate fees and conversion rates for a transfer."""
    return await svc.estimate_transfer(user, payload)


@router.post("/quote")
async def quote_transfer(
    payload: TransferQuoteRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> JsonValue:
    """Create a short-lived executable quote token for a transfer."""
    return await svc.quote_transfer(user, payload)


@router.post("", status_code=status.HTTP_201_CREATED, response_model=TransferExecutionResponse)
async def create_transfer(
    payload: CreateTransferRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> TransferExecutionResponse:
    """Create and fund an outbound transfer."""
    return await svc.create_transfer(user, payload)


@router.get("", response_model=TransferListResponse)
async def list_transfers(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    sync: bool = Query(default=True),
) -> TransferListResponse:
    """List transfers for the authenticated user."""
    return TransferListResponse(transfers=await svc.list_transfers(user, sync=sync))


@router.get("/{transfer_id}", response_model=TransferResponse)
async def get_transfer(
    transfer_id: UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    sync: bool = Query(default=True),
) -> TransferResponse:
    """Fetch a transfer by ID."""
    return await svc.get_transfer(user, transfer_id, sync=sync)


@router.post("/{transfer_id}/funding-address")
async def create_funding_address(
    transfer_id: UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> JsonValue:
    """Fetch a one-time funding address for an external-wallet transfer."""
    return await svc.create_funding_address(user, transfer_id)


@router.get(
    "/{transfer_id}/information-requests",
    response_model=TransferInformationRequestsResponse,
)
async def list_transfer_information_requests(
    transfer_id: UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> TransferInformationRequestsResponse:
    """List compliance information requests (RFIs) attached to a transfer."""
    return await svc.list_transfer_information_requests(user, transfer_id)
