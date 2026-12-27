from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator

AccountType = Literal["individual", "business"]
KycStatus = Literal["not_started", "incomplete", "under_review", "approved", "rejected"]
TosStatus = Literal["pending", "accepted"]
EndorsementStatus = Literal[
    "requested",
    "processing",
    "awaiting_approval",
    "approved",
    "processing_error",
    "rejected",
    "revoked",
]


def _validate_http_url(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    parsed = urlsplit(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must be a valid http:// or https:// URL.")
    return cleaned


class CreateOnboardingAccountRequest(BaseModel):
    """Payload to create (or resume) a user's Due account for KYC/KYB + ToS."""

    type: AccountType
    name: str = Field(min_length=1, max_length=200)
    country: str = Field(
        min_length=2,
        max_length=2,
        pattern=r"^[A-Za-z]{2}$",
        description="ISO 3166-1 alpha-2 country code",
    )
    category: str = Field(min_length=1, max_length=100)
    kyc_return_url: str | None = None

    @field_validator("name", "category", mode="before")
    @classmethod
    def _strip_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("kyc_return_url")
    @classmethod
    def _validate_return_url(cls, value: str | None) -> str | None:
        return _validate_http_url(value)


class TosLinkRequest(BaseModel):
    """Optional redirect override when requesting a ToS URL."""

    redirect_url: str | None = None

    @field_validator("redirect_url")
    @classmethod
    def _validate_redirect_url(cls, value: str | None) -> str | None:
        return _validate_http_url(value)


class KycLinkRequest(BaseModel):
    """Options for requesting a hosted Sumsub KYC link."""

    force: bool = False


class OnboardingStatusResponse(BaseModel):
    """Current onboarding, KYC, ToS, and open compliance task summary."""

    due_account_id: str | None = None
    account_type: AccountType | None = None
    country: str | None = None
    category: str | None = None
    kyc_status: KycStatus
    tos_status: TosStatus
    tos_url: str | None = None
    open_tasks_count: int = 0


class OnboardingAccountResponse(BaseModel):
    """Response returned when creating or resuming a Due onboarding account."""

    due_account_id: str
    kyc_status: KycStatus
    tos_status: TosStatus
    tos_url: str | None = None
    kyc_url: str | None = None


class TosLinkResponse(BaseModel):
    """Response returned when requesting a Terms of Service acceptance URL."""

    tos_status: TosStatus
    tos_url: str | None = None


class KycLinkResponse(BaseModel):
    """Response returned when generating a hosted Sumsub KYC link."""

    kyc_status: KycStatus
    kyc_url: str | None = None


class ComplianceTask(BaseModel):
    """Actionable open compliance submission or RFI task."""

    submission_id: str | None = None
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
    status: EndorsementStatus


class ComplianceTasksResponse(BaseModel):
    """Open compliance tasks and current endorsement statuses."""

    tasks: list[ComplianceTask]
    endorsements: list[EndorsementSummary]


class EndorsementRequestResponse(BaseModel):
    """Response after requesting a Due endorsement."""

    code: str
    status: EndorsementStatus
    open_submission_id: str | None = None
    raw: dict[str, Any] | None = None


class HostedLinkResponse(BaseModel):
    """Hosted compliance submission, video-ID, or RFI session link."""

    url: str
    kind: Literal["hosted_submission", "sumsub_video_id", "rfi_session"]
