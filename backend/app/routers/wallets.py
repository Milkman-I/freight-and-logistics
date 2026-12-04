from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.core.auth import CurrentUser, get_current_user
from app.schemas.wallets import LinkExternalWalletRequest
from app.services import wallets as svc

router = APIRouter(prefix="/api/wallets", tags=["wallets"])


@router.get("")
async def list_wallets(
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, list[dict[str, Any]]]:
    return {"wallets": await svc.list_wallets(user)}


@router.post("/vault")
async def create_vault_wallet(
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, Any]:
    return await svc.provision_vault_wallet(user)


@router.post("/external")
async def link_external_wallet(
    payload: LinkExternalWalletRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, Any]:
    return await svc.link_external_wallet(user, payload)


@router.get("/{wallet_id}/balance")
async def get_balance(
    wallet_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, Any]:
    return await svc.get_wallet_balance(user, wallet_id)
