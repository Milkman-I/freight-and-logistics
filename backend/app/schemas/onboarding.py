from typing import Any, Literal

from pydantic import BaseModel, Field


class CreateOnboardingAccountRequest(BaseModel):
    """Payload to create (or resume) a user's Due account for KYC/KYB + ToS."""

    type: Literal["individual", "business"]
    name: str = Field(min_length=1, max_length=200)
    country: str = Field(
        min_length=2,
        max_length=2,
        pattern=r"^[A-Za-z]{2}$",
        description="ISO 3166-1 alpha-2 country code",
    )
    category: str = Field(min_length=1, max_length=100)
    kyc_return_url: str | None = None


class TosLinkRequest(BaseModel):
    """Optional redirect override when requesting a ToS URL."""

    redirect_url: str | None = None


class KycLinkRequest(BaseModel):
    """Options for requesting a hosted Sumsub KYC link."""

    force: bool = False


class OnboardingStatusResponse(BaseModel):
    """Current onboarding, KYC, ToS, and open compliance task summary."""

    due_account_id: str | None = None
    account_type: str | None = None
    country: str | None = None
    category: str | None = None
    kyc_status: str
    tos_status: str
    tos_url: str | None = None
    open_tasks_count: int = 0


class OnboardingAccountResponse(BaseModel):
    """Response returned when creating or resuming a Due onboarding account."""

    due_account_id: str
    kyc_status: str
    tos_status: str
    tos_url: str | None = None
    kyc_url: str | None = None


class ComplianceTask(BaseModel):
    """Actionable open compliance submission or RFI task."""

    submission_id: str
    information_request_id: str | None = None
    kind: str
    preset_code: str | None = None
    subject_kind: str | None = None
    is_video_id: bool = False
    attempt_number: int = 1
    status: str


class EndorsementSummary(BaseModel):
    """Summary of a Due account endorsement and its status."""

    code: str
    status: str


class ComplianceTasksResponse(BaseModel):
    """Open compliance tasks and current endorsement statuses."""

    tasks: list[ComplianceTask]
    endorsements: list[EndorsementSummary]


class EndorsementRequestResponse(BaseModel):
    """Response after requesting a Due endorsement."""

    code: str
    status: str
    open_submission_id: str | None = None
    raw: dict[str, Any] | None = None


class HostedLinkResponse(BaseModel):
    """Hosted compliance submission, video-ID, or RFI session link."""

    url: str
    kind: Literal["hosted_submission", "sumsub_video_id", "rfi_session"]
