from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.core.auth import CurrentUser, get_current_user
from app.schemas.onboarding import (
    CreateOnboardingAccountRequest,
    KycLinkRequest,
    OnboardingAccountResponse,
    OnboardingStatusResponse,
    TosLinkRequest,
)
from app.services import onboarding as svc

router = APIRouter(prefix="/api/onboarding", tags=["onboarding"])


@router.get("/status", response_model=OnboardingStatusResponse)
async def get_status(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    sync: bool = Query(default=False),
) -> OnboardingStatusResponse:
    return await svc.get_onboarding_status(user, sync=sync)


@router.post("/account", response_model=OnboardingAccountResponse)
async def create_account(
    payload: CreateOnboardingAccountRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> OnboardingAccountResponse:
    return await svc.create_or_resume_onboarding_account(user, payload)


@router.post("/tos/link")
async def get_tos_link(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    payload: TosLinkRequest | None = None,
) -> dict[str, Any]:
    return await svc.get_tos_link(
        user,
        redirect_url=payload.redirect_url if payload else None,
    )


@router.post("/kyc/link")
async def get_kyc_link(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    payload: KycLinkRequest | None = None,
) -> dict[str, Any]:
    return await svc.get_kyc_link(
        user,
        force=payload.force if payload else False,
    )
