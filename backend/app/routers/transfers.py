from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status

from app.core.auth import CurrentUser, get_current_user
from app.schemas.transfers import CreateTransferRequest, TransferEstimateOrQuoteRequest
from app.services import transfers as svc

router = APIRouter(prefix="/api/transfers", tags=["transfers"])


@router.post("/estimate")
async def estimate(
    payload: TransferEstimateOrQuoteRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, Any]:
    return await svc.estimate_transfer(user, payload)


@router.post("/quote")
async def quote(
    payload: TransferEstimateOrQuoteRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, Any]:
    return await svc.quote_transfer(user, payload)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_transfer(
    payload: CreateTransferRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, Any]:
    return await svc.create_transfer(user, payload)


@router.get("")
async def list_transfers(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    sync: bool = Query(default=False),
) -> dict[str, list[dict[str, Any]]]:
    return {"transfers": await svc.list_transfers(user, sync=sync)}


@router.get("/{transfer_id}")
async def get_transfer(
    transfer_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    sync: bool = Query(default=False),
) -> dict[str, Any]:
    return await svc.get_transfer(user, transfer_id, sync=sync)


@router.post("/{transfer_id}/funding-address")
async def funding_address(
    transfer_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, Any]:
    return await svc.get_funding_address(user, transfer_id)
