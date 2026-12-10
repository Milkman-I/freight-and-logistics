from enum import StrEnum

from app.core.errors import DueAPIError


class DueErrorCode(StrEnum):
    """Official Due Network API error codes (matched on response `code` / `dueCode`)."""

    # Auth & Platform
    UNAUTHORIZED = "err_unauthorized"
    FORBIDDEN = "err_forbidden"
    PLATFORM_DEACTIVATED = "err_platform_deactivated"
    API_KEY_LIMIT_REACHED = "err_api_key_limit_reached"
    VALIDATION = "err_validation"

    # Accounts & ToS
    ACCOUNT_EXTERNAL_ID_CONFLICT = "err_account_external_id_conflict"
    TOS_NOT_ACCEPTED = "err_tos_not_accepted"
    TOS_IP_ADDRESS_REQUIRED = "err_tos_ip_address_required"
    INVALID_FEATURE_FLAG = "err_invalid_feature_flag"

    # KYC & Endorsements
    KYC_NOT_PASSED = "err_kyc_not_passed"
    KYC_ALREADY_PASSED = "err_kyc_already_passed"
    ENDORSEMENT_REQUIRED = "err_endorsement_required"
    ENDORSEMENT_ALREADY_EXISTS = "err_endorsement_already_exists"
    ENDORSEMENT_NOT_AVAILABLE = "err_endorsement_not_available"
    KYC_SUBMISSION_FINALIZED = "err_kyc_submission_finalized"
    KYC_HAS_OPEN_SUBMISSIONS = "err_kyc_has_open_submissions"
    KYC_SHARING_NOT_POSSIBLE = "err_kyc_sharing_not_possible"

    # Channels, Virtual Accounts & Wallets
    CHANNEL_NOT_FOUND = "err_channel_not_found"
    CHANNEL_RESTRICTED = "err_channel_restricted"
    VIRTUAL_ACCOUNT_DEACTIVATED = "err_virtual_account_deactivated"
    VIRTUAL_ACCOUNT_ALREADY_EXISTS = "err_virtual_account_already_exists"
    VIRTUAL_ACCOUNT_CLOSURE_UNSUPPORTED = "err_channel_virtual_account_closure_unsupported"
    WALLET_ALREADY_EXISTS = "err_wallet_already_exists"

    # Quotes & Transfers
    QUOTE_LIMIT_BELOW_MINIMUM = "err_quote_limit_below_minimum"
    QUOTE_LIMIT_BELOW_FEE = "err_quote_limit_below_fee"
    QUOTE_LIMIT_EXCEEDED = "err_quote_limit_exceeded"
    QUOTE_APPLICATION_FEE_ONE_SIDE_ONLY = "err_quote_application_fee_one_side_only"
    QUOTE_APPLICATION_FEE_EXCEEDS_INTERNAL_FEE = "err_quote_application_fee_exceeds_internal_fee"
    TRANSFER_EXTERNAL_ID_EXISTS = "err_transfer_external_id_exists"
    PURPOSE_REQUIRED = "err_purpose_required"
    AML_RISK_SCORE_HIT = "err_aml_risk_score_hit"

    # Webhooks
    WEBHOOK_ENDPOINT_INVALID_URL = "err_webhook_endpoint_invalid_url"
    WEBHOOK_ENDPOINT_ALREADY_EXISTS = "err_webhook_endpoint_already_exists"
    WEBHOOK_ENDPOINT_LIMIT_REACHED = "err_webhook_endpoint_limit_reached"
    ACCOUNT_NOT_VERIFIED_BUSINESS = "err_account_not_verified_business"

    # MPC Vaults
    ACTION_SIGNATURE_REQUIRED = "ACTION_SIGNATURE_REQUIRED"


def is_due_conflict(exc: DueAPIError, *codes: DueErrorCode) -> bool:
    """Return True if a DueAPIError is HTTP 409 or matches one of the given DueErrorCodes."""
    return exc.status_code == 409 or exc.code in {c.value for c in codes}
