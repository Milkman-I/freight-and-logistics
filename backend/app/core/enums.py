from enum import StrEnum

# --- Account & Onboarding ---


class AccountType(StrEnum):
    """Account holder classification matching profiles.account_type."""

    INDIVIDUAL = "individual"
    BUSINESS = "business"


class UserStatus(StrEnum):
    """Account lifecycle status matching profiles.status."""

    ACTIVE = "active"
    DEACTIVATED = "deactivated"


class KycStatus(StrEnum):
    """Normalized KYC/KYB status matching profiles.kyc_status."""

    NOT_STARTED = "not_started"
    INCOMPLETE = "incomplete"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"


class TosStatus(StrEnum):
    """Terms of Service acceptance status matching profiles.tos_status."""

    PENDING = "pending"
    ACCEPTED = "accepted"


# --- Compliance ---


class EndorsementStatus(StrEnum):
    """Payment rail endorsement status matching endorsements.status."""

    REQUESTED = "requested"
    PROCESSING = "processing"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    PROCESSING_ERROR = "processing_error"
    REJECTED = "rejected"
    REVOKED = "revoked"


class SubmissionStatus(StrEnum):
    """Compliance submission status matching compliance_submissions.status."""

    OPEN = "open"
    PROCESSING = "processing"
    COMPLETED = "completed"


class RfiStatus(StrEnum):
    """Known information request status values tracked locally."""

    REQUESTED = "requested"


class ComplianceTaskKind(StrEnum):
    """Actionable compliance task categories surfaced to the UI."""

    DUE_DILIGENCE = "due_diligence"
    BASE_KYC = "base_kyc"


class HostedLinkKind(StrEnum):
    """Hosted compliance verification link types returned to clients."""

    HOSTED_SUBMISSION = "hosted_submission"
    SUMSUB_VIDEO_ID = "sumsub_video_id"
    RFI_SESSION = "rfi_session"


# --- Wallets & Virtual Accounts ---


class VirtualAccountStatus(StrEnum):
    """Static virtual account status matching virtual_accounts.status."""

    PENDING = "pending"
    ACTIVE = "active"
    FAILED = "failed"
    DEACTIVATED = "deactivated"


class ChannelType(StrEnum):
    """Due payment channel types supported on transfer quotes and VAs."""

    DEPOSIT = "deposit"
    STATIC_DEPOSIT = "static_deposit"
    WITHDRAWAL = "withdrawal"


class WalletKind(StrEnum):
    """Wallet custody type matching wallets.kind."""

    EXTERNAL = "external"


class NetworkFamily(StrEnum):
    """Supported blockchain address family matching wallets.network_family."""

    EVM = "evm"
    STARKNET = "starknet"


# --- Transfers & Sandbox ---


class TransferDirection(StrEnum):
    """Transfer flow direction matching transfers.direction."""

    IN = "in"
    OUT = "out"


class TransferStatus(StrEnum):
    """Known transfer statuses checked by limit enforcement and sync logic."""

    AWAITING_FUNDS = "awaiting_funds"
    LIMIT_REJECTED = "limit_rejected"
    FAILED = "failed"
    CANCELED = "canceled"
    EXPIRED = "expired"
    REFUND_PROCESSED = "refund_processed"


class ExecutionMode(StrEnum):
    """Outbound transfer execution mode returned by POST /api/transfers."""

    FUNDING_ADDRESS = "funding_address"
    FIAT_INSTRUCTIONS = "fiat_instructions"
    IDEMPOTENT_REPLAY = "idempotent_replay"


class SandboxRejectType(StrEnum):
    """Simulated Sumsub KYC rejection types supported in sandbox."""

    FINAL = "FINAL"
    RETRY = "RETRY"
