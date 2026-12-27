from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.auth import get_current_user
from app.schemas.auth import CurrentUser
from app.schemas.meta import JsonValue
from app.schemas.wallets import LinkExternalWalletRequest, WalletListResponse, WalletResponse
from app.services.wallets import WalletService, get_wallet_service

router = APIRouter(prefix="/api/wallets", tags=["wallets"])


@router.get("", response_model=WalletListResponse)
async def list_wallets(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[WalletService, Depends(get_wallet_service)],
    sync: bool = Query(default=False),
) -> WalletListResponse:
    """List all wallets belonging to the authenticated user."""
    return WalletListResponse(wallets=await svc.list_wallets(user, sync=sync))


@router.post("/vault", response_model=WalletResponse)
async def create_vault_wallet(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[WalletService, Depends(get_wallet_service)],
) -> WalletResponse:
    """Provision or return the user's Due MPC Vault wallet."""
    return await svc.create_vault_wallet(user)


@router.post("/external", response_model=WalletResponse)
async def link_external_wallet(
    payload: LinkExternalWalletRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[WalletService, Depends(get_wallet_service)],
) -> WalletResponse:
    """Link an external EVM or Starknet wallet to the user's Due account."""
    return await svc.link_external_wallet(user, payload)


@router.get("/{wallet_id}/balance")
async def get_wallet_balance(
    wallet_id: UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[WalletService, Depends(get_wallet_service)],
) -> JsonValue:
    """Fetch balances for a linked wallet."""
    return await svc.get_wallet_balance(user, wallet_id)
