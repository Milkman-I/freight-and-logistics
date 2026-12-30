from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.auth import get_current_user
from app.core.enums import TransferDirection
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
from app.services.transfers import TransferService, get_transfer_service

router = APIRouter(prefix="/api/transfers", tags=["transfers"])


# --- Estimates & Quotes ---


@router.post("/estimate")
async def estimate_transfer(
    payload: TransferQuoteRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[TransferService, Depends(get_transfer_service)],
) -> JsonValue:
    """Estimate fees and conversion rates for a transfer."""
    return await svc.estimate_transfer(user, payload)


@router.post("/quote")
async def quote_transfer(
    payload: TransferQuoteRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[TransferService, Depends(get_transfer_service)],
) -> JsonValue:
    """Create a short-lived executable quote token for a transfer."""
    return await svc.quote_transfer(user, payload)


# --- Transfer Lifecycle ---


@router.post("", status_code=status.HTTP_201_CREATED, response_model=TransferExecutionResponse)
async def create_transfer(
    payload: CreateTransferRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[TransferService, Depends(get_transfer_service)],
) -> TransferExecutionResponse:
    """Create and fund an outbound transfer."""
    return await svc.create_transfer(user, payload)


@router.get("", response_model=TransferListResponse)
async def list_transfers(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[TransferService, Depends(get_transfer_service)],
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
    direction: Annotated[TransferDirection | None, Query()] = None,
    transfer_status: Annotated[str | None, Query(alias="status", max_length=64)] = None,
) -> TransferListResponse:
    """List transfers for the authenticated user with optional pagination and filtering."""
    return TransferListResponse(
        transfers=await svc.list_transfers(
            user,
            limit=limit,
            offset=offset,
            direction=direction,
            status=transfer_status,
        )
    )


@router.get("/{transfer_id}", response_model=TransferResponse)
async def get_transfer(
    transfer_id: UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[TransferService, Depends(get_transfer_service)],
) -> TransferResponse:
    """Fetch a transfer by ID."""
    return await svc.get_transfer(user, transfer_id)


# --- Funding & Compliance ---


@router.post("/{transfer_id}/funding-address")
async def create_funding_address(
    transfer_id: UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[TransferService, Depends(get_transfer_service)],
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
    svc: Annotated[TransferService, Depends(get_transfer_service)],
) -> TransferInformationRequestsResponse:
    """List compliance information requests (RFIs) attached to a transfer."""
    return await svc.list_transfer_information_requests(user, transfer_id)
