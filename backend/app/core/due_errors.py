from enum import StrEnum

from app.core.errors import DueUpstreamError


class DueErrorCode(StrEnum):
    """Official Due Network API error codes (matched on response `code` / `dueCode`)."""

    ACCOUNT_EXTERNAL_ID_CONFLICT = "err_account_external_id_conflict"
    VIRTUAL_ACCOUNT_ALREADY_EXISTS = "err_virtual_account_already_exists"
    WALLET_ALREADY_EXISTS = "err_wallet_already_exists"
    TRANSFER_EXTERNAL_ID_EXISTS = "err_transfer_external_id_exists"
    ACTION_SIGNATURE_REQUIRED = "ACTION_SIGNATURE_REQUIRED"


def is_due_conflict(exc: DueUpstreamError, *codes: DueErrorCode) -> bool:
    """Return True if a DueUpstreamError is HTTP 409 or matches one of the given DueErrorCodes."""
    return exc.status_code == 409 or exc.code in {c.value for c in codes}
