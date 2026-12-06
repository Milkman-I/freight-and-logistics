from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.auth import CurrentUser, get_current_user
from app.schemas.onboarding import (
    ComplianceTasksResponse,
    EndorsementRequestResponse,
    EndorsementSummary,
    HostedLinkResponse,
)
from app.services import compliance as svc

router = APIRouter(prefix="/api/compliance", tags=["compliance"])


@router.get("/tasks", response_model=ComplianceTasksResponse)
async def list_tasks(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    sync: bool = Query(default=False),
) -> ComplianceTasksResponse:
    """List open compliance tasks and endorsement statuses."""
    return await svc.get_compliance_tasks(user, sync=sync)


@router.get("/endorsements", response_model=list[EndorsementSummary])
async def list_endorsements(
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> list[EndorsementSummary]:
    """List all Due endorsements for the current user."""
    return await svc.list_endorsements(user)


@router.post("/endorsements/{code}", response_model=EndorsementRequestResponse)
async def request_endorsement(
    code: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> EndorsementRequestResponse:
    """Request a new Due channel endorsement."""
    return await svc.request_endorsement(user, code)


@router.post("/submissions/{submission_id}/link", response_model=HostedLinkResponse)
async def submission_link(
    submission_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> HostedLinkResponse:
    """Generate a hosted link for an open compliance submission."""
    return await svc.get_submission_hosted_link(user, submission_id)


@router.post("/rfi/{rfi_id}/link", response_model=HostedLinkResponse)
async def rfi_link(
    rfi_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> HostedLinkResponse:
    """Generate a hosted link for an information request (RFI)."""
    return await svc.get_rfi_hosted_link(user, rfi_id)
