from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.auth import get_current_user
from app.schemas.auth import CurrentUser
from app.schemas.meta import JsonValue
from app.schemas.virtual_accounts import (
    CreateVirtualAccountRequest,
    VirtualAccountListResponse,
    VirtualAccountResponse,
)
from app.services.virtual_accounts import VirtualAccountService, get_virtual_account_service

router = APIRouter(prefix="/api/virtual-accounts", tags=["virtual-accounts"])


@router.get("", response_model=VirtualAccountListResponse)
async def list_virtual_accounts(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[VirtualAccountService, Depends(get_virtual_account_service)],
    sync: bool = Query(default=True),
) -> VirtualAccountListResponse:
    """List virtual accounts for the authenticated user."""
    return VirtualAccountListResponse(accounts=await svc.list_virtual_accounts(user, sync=sync))


@router.post("", response_model=VirtualAccountResponse)
async def create_virtual_account(
    payload: CreateVirtualAccountRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[VirtualAccountService, Depends(get_virtual_account_service)],
) -> VirtualAccountResponse:
    """Provision a static virtual account linked to a wallet."""
    return await svc.create_virtual_account(user, payload)


@router.get("/{account_id}", response_model=VirtualAccountResponse)
async def get_virtual_account(
    account_id: UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[VirtualAccountService, Depends(get_virtual_account_service)],
    refresh: bool = Query(default=False),
) -> VirtualAccountResponse:
    """Fetch a virtual account by ID."""
    return await svc.get_virtual_account(user, account_id, refresh=refresh)


@router.get("/{account_id}/micro-deposits")
async def list_micro_deposits(
    account_id: UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[VirtualAccountService, Depends(get_virtual_account_service)],
) -> JsonValue:
    """List micro-deposit verification transactions for a virtual account."""
    return await svc.list_micro_deposits(user, account_id)
