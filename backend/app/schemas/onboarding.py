from typing import Any, Literal

from pydantic import BaseModel, Field


class CreateOnboardingAccountRequest(BaseModel):
    """Payload to create (or resume) a user's Due account for KYC/KYB + ToS."""

    type: Literal["individual", "business"]
    name: str = Field(min_length=1, max_length=200)
    country: str = Field(min_length=2, max_length=2, description="ISO 3166-1 alpha-2 country code")
    category: str = Field(min_length=1, max_length=100)
    kyc_return_url: str | None = None


class TosLinkRequest(BaseModel):
    redirect_url: str | None = None


class KycLinkRequest(BaseModel):
    force: bool = False


class OnboardingStatusResponse(BaseModel):
    due_account_id: str | None = None
    account_type: str | None = None
    country: str | None = None
    category: str | None = None
    kyc_status: str
    tos_status: str
    tos_url: str | None = None
    open_tasks_count: int = 0


class OnboardingAccountResponse(BaseModel):
    due_account_id: str
    kyc_status: str
    tos_status: str
    tos_url: str | None = None
    kyc_url: str | None = None


class ComplianceTask(BaseModel):
    submission_id: str
    information_request_id: str | None = None
    kind: str
    preset_code: str | None = None
    subject_kind: str | None = None
    is_video_id: bool = False
    attempt_number: int = 1
    status: str


class EndorsementSummary(BaseModel):
    code: str
    status: str


class ComplianceTasksResponse(BaseModel):
    tasks: list[ComplianceTask]
    endorsements: list[EndorsementSummary]


class EndorsementRequestResponse(BaseModel):
    code: str
    status: str
    open_submission_id: str | None = None
    raw: dict[str, Any] | None = None


class HostedLinkResponse(BaseModel):
    url: str
    kind: Literal["hosted_submission", "sumsub_video_id", "rfi_session"]
