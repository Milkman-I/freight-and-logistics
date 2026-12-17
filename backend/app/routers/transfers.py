from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status

from app.core.auth import CurrentUser, get_current_user
from app.schemas.transfers import CreateTransferRequest, TransferQuoteRequest
from app.services import transfers as svc

router = APIRouter(prefix="/api/transfers", tags=["transfers"])


@router.post("/estimate")
async def estimate_transfer(
    payload: TransferQuoteRequest, user: Annotated[CurrentUser, Depends(get_current_user)]
) -> dict[str, Any]:
    """Estimate fees and conversion rates for a transfer."""
    return await svc.estimate_transfer(user, payload)


@router.post("/quote")
async def quote_transfer(
    payload: TransferQuoteRequest, user: Annotated[CurrentUser, Depends(get_current_user)]
) -> dict[str, Any]:
    """Create a short-lived executable quote token for a transfer."""
    return await svc.quote_transfer(user, payload)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_transfer(
    payload: CreateTransferRequest, user: Annotated[CurrentUser, Depends(get_current_user)]
) -> dict[str, Any]:
    """Create and fund an outbound transfer."""
    return await svc.create_transfer(user, payload)


@router.get("")
async def list_transfers(
    user: Annotated[CurrentUser, Depends(get_current_user)], sync: bool = Query(default=True)
) -> dict[str, list[dict[str, Any]]]:
    """List transfers for the authenticated user."""
    return {"transfers": await svc.list_transfers(user, sync=sync)}


@router.get("/{transfer_id}")
async def get_transfer(
    transfer_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    sync: bool = Query(default=True),
) -> dict[str, Any]:
    """Fetch a transfer by ID."""
    return await svc.get_transfer(user, transfer_id, sync=sync)


@router.post("/{transfer_id}/funding-address")
async def create_funding_address(
    transfer_id: str, user: Annotated[CurrentUser, Depends(get_current_user)]
) -> dict[str, Any]:
    """Fetch a one-time funding address for an external-wallet transfer."""
    return await svc.get_funding_address(user, transfer_id)


@router.get("/{transfer_id}/information-requests")
async def list_transfer_information_requests(
    transfer_id: str, user: Annotated[CurrentUser, Depends(get_current_user)]
) -> dict[str, Any]:
    """List compliance information requests (RFIs) attached to a transfer."""
    return await svc.get_transfer_information_requests(user, transfer_id)
