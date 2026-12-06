from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.core.auth import CurrentUser, get_current_user
from app.schemas.wallets import LinkExternalWalletRequest
from app.services import wallets as svc

router = APIRouter(prefix="/api/wallets", tags=["wallets"])


@router.get("")
async def list_wallets(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    sync: bool = Query(default=False),
) -> dict[str, list[dict[str, Any]]]:
    """List all wallets belonging to the authenticated user."""
    return {"wallets": await svc.list_wallets(user, sync=sync)}


@router.post("/vault")
async def create_vault_wallet(
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, Any]:
    """Provision or return the user's Due MPC Vault wallet."""
    return await svc.provision_vault_wallet(user)


@router.post("/external")
async def link_external_wallet(
    payload: LinkExternalWalletRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, Any]:
    """Link an external EVM or Starknet wallet to the user's Due account."""
    return await svc.link_external_wallet(user, payload)


@router.get("/{wallet_id}/balance")
async def get_balance(
    wallet_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, Any]:
    """Fetch balances for a linked wallet."""
    return await svc.get_wallet_balance(user, wallet_id)
