from enum import StrEnum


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


class VirtualAccountStatus(StrEnum):
    """Static virtual account status matching virtual_accounts.status."""

    PENDING = "pending"
    ACTIVE = "active"
    FAILED = "failed"
    DEACTIVATED = "deactivated"


class WalletKind(StrEnum):
    """Wallet custody type matching wallets.kind."""

    DUE_VAULT = "due_vault"
    EXTERNAL = "external"


class NetworkFamily(StrEnum):
    """Supported blockchain address family matching wallets.network_family."""

    EVM = "evm"
    STARKNET = "starknet"


class TransferDirection(StrEnum):
    """Transfer flow direction matching transfers.direction."""

    IN = "in"
    OUT = "out"


class ExecutionMode(StrEnum):
    """Outbound transfer execution mode returned by POST /api/transfers."""

    VAULT_SUBMITTED = "vault_submitted"
    FUNDING_ADDRESS = "funding_address"
    FIAT_INSTRUCTIONS = "fiat_instructions"
    IDEMPOTENT_REPLAY = "idempotent_replay"
