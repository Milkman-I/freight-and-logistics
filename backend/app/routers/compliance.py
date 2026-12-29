from typing import Annotated

from fastapi import APIRouter, Depends, Path

from app.core.auth import get_current_user
from app.schemas.auth import CurrentUser
from app.schemas.onboarding import (
    ComplianceTasksResponse,
    EndorsementRequestResponse,
    EndorsementSummary,
    HostedLinkResponse,
)
from app.services.compliance import ComplianceService, get_compliance_service

router = APIRouter(prefix="/api/compliance", tags=["compliance"])


# --- Tasks & Endorsements ---


@router.get("/tasks", response_model=ComplianceTasksResponse)
async def get_compliance_tasks(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[ComplianceService, Depends(get_compliance_service)],
) -> ComplianceTasksResponse:
    """List open compliance tasks and endorsement statuses."""
    return await svc.get_compliance_tasks(user)


@router.get("/endorsements", response_model=list[EndorsementSummary])
async def list_endorsements(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[ComplianceService, Depends(get_compliance_service)],
) -> list[EndorsementSummary]:
    """List all Due endorsements for the current user."""
    return await svc.list_endorsements(user)


@router.post("/endorsements/{code}", response_model=EndorsementRequestResponse)
async def request_endorsement(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[ComplianceService, Depends(get_compliance_service)],
    code: str = Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$"),
) -> EndorsementRequestResponse:
    """Request a new Due channel endorsement."""
    return await svc.request_endorsement(user, code)


# --- Hosted Links ---


@router.post("/submissions/{submission_id}/link", response_model=HostedLinkResponse)
async def create_submission_link(
    submission_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[ComplianceService, Depends(get_compliance_service)],
) -> HostedLinkResponse:
    """Generate a hosted link for an open compliance submission."""
    return await svc.create_submission_hosted_link(user, submission_id)


@router.post("/rfi/{rfi_id}/link", response_model=HostedLinkResponse)
async def create_rfi_link(
    rfi_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[ComplianceService, Depends(get_compliance_service)],
) -> HostedLinkResponse:
    """Generate a hosted link for an information request (RFI)."""
    return await svc.create_rfi_hosted_link(user, rfi_id)
