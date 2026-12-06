from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.core.auth import CurrentUser, get_current_user
from app.schemas.virtual_accounts import CreateVirtualAccountRequest
from app.services import virtual_accounts as svc

router = APIRouter(prefix="/api/virtual-accounts", tags=["virtual-accounts"])


@router.get("")
async def list_virtual_accounts(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    sync: bool = Query(default=False),
) -> dict[str, list[dict[str, Any]]]:
    """List virtual accounts for the authenticated user."""
    return {"accounts": await svc.list_virtual_accounts(user, sync=sync)}


@router.post("")
async def create_virtual_account(
    payload: CreateVirtualAccountRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, Any]:
    """Provision a static virtual account linked to a wallet."""
    return await svc.create_virtual_account(user, payload)


@router.get("/{account_id}")
async def get_virtual_account(
    account_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    refresh: bool = Query(default=False),
) -> dict[str, Any]:
    """Fetch a virtual account by ID."""
    return await svc.get_virtual_account(user, account_id, refresh=refresh)


@router.delete("/{account_id}")
async def delete_virtual_account(
    account_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, Any]:
    """Deactivate a virtual account."""
    return await svc.delete_virtual_account(user, account_id)


@router.get("/{account_id}/micro-deposits")
async def micro_deposits(
    account_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, Any]:
    """List micro-deposit verification transactions for a virtual account."""
    return await svc.get_micro_deposits(user, account_id)
