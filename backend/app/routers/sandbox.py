from typing import Annotated

from fastapi import APIRouter, Depends

from app.config import get_settings
from app.core.auth import get_current_user
from app.core.errors import DueAPIError
from app.schemas.auth import CurrentUser
from app.schemas.meta import JsonValue
from app.schemas.sandbox import SandboxKycResponse, SandboxPayinRequest, SandboxRejectRequest
from app.services import sandbox as svc


def _ensure_sandbox_enabled() -> None:
    settings = get_settings()
    if not settings.enable_sandbox_tools or not settings.is_sandbox:
        raise DueAPIError(404, "not_found", "Not found")


router = APIRouter(
    prefix="/api/dev",
    tags=["sandbox"],
    dependencies=[Depends(_ensure_sandbox_enabled)],
)


@router.post("/kyc/approve", response_model=SandboxKycResponse)
async def approve_kyc(
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> SandboxKycResponse:
    """Simulate Sumsub KYC approval in sandbox."""
    return await svc.approve_kyc(user)


@router.post("/kyc/reject", response_model=SandboxKycResponse)
async def reject_kyc(
    payload: SandboxRejectRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> SandboxKycResponse:
    """Simulate Sumsub KYC rejection or resubmission in sandbox."""
    return await svc.reject_kyc(user, payload)


@router.post("/payin")
async def simulate_payin(
    payload: SandboxPayinRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> JsonValue:
    """Simulate an incoming fiat pay-in in sandbox."""
    return await svc.simulate_payin(user, payload)
