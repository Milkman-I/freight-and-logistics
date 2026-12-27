from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.auth import get_current_user
from app.schemas.auth import CurrentUser
from app.schemas.onboarding import (
    CreateOnboardingAccountRequest,
    KycLinkRequest,
    KycLinkResponse,
    OnboardingAccountResponse,
    OnboardingStatusResponse,
    TosLinkRequest,
    TosLinkResponse,
)
from app.services.onboarding import OnboardingService, get_onboarding_service

router = APIRouter(prefix="/api/onboarding", tags=["onboarding"])


@router.get("/status", response_model=OnboardingStatusResponse)
async def get_onboarding_status(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[OnboardingService, Depends(get_onboarding_service)],
    sync: bool = Query(default=True),
) -> OnboardingStatusResponse:
    """Return the user's onboarding, KYC, and ToS status."""
    return await svc.get_onboarding_status(user, sync=sync)


@router.post("/account", response_model=OnboardingAccountResponse)
async def create_onboarding_account(
    payload: CreateOnboardingAccountRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[OnboardingService, Depends(get_onboarding_service)],
) -> OnboardingAccountResponse:
    """Create or resume the user's Due onboarding account."""
    return await svc.create_onboarding_account(user, payload)


@router.post("/tos/link", response_model=TosLinkResponse)
async def create_tos_link(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[OnboardingService, Depends(get_onboarding_service)],
    payload: TosLinkRequest | None = None,
) -> TosLinkResponse:
    """Return the hosted Terms of Service acceptance URL."""
    return await svc.get_tos_link(
        user,
        redirect_url=payload.redirect_url if payload else None,
    )


@router.post("/kyc/link", response_model=KycLinkResponse)
async def create_kyc_link(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[OnboardingService, Depends(get_onboarding_service)],
    payload: KycLinkRequest | None = None,
) -> KycLinkResponse:
    """Generate a hosted Sumsub KYC link."""
    return await svc.create_kyc_link(
        user,
        force=payload.force if payload else False,
    )
