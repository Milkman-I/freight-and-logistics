from typing import Any
from urllib.parse import quote
from uuid import UUID

from app.banks import get_bank_rail
from app.clients.due import require_field
from app.config import Settings
from app.core.enums import KycStatus, TosStatus, UserStatus, VirtualAccountStatus
from app.core.errors import DueUpstreamError
from app.utils.datetime import parse_iso_datetime

DUE_KYC_STATUS_MAP: dict[str, KycStatus] = {
    "pending": KycStatus.NOT_STARTED,
    "manual_review": KycStatus.UNDER_REVIEW,
    "resubmission_required": KycStatus.INCOMPLETE,
    "passed": KycStatus.APPROVED,
    "failed": KycStatus.REJECTED,
}


def _extract_beneficiary(details: dict[str, Any]) -> str | None:
    for key in ("accountName", "companyName", "beneficiaryName"):
        raw = details.get(key)
        if raw:
            cleaned = str(raw).strip()
            if cleaned:
                return cleaned
    first_name = str(details.get("firstName") or "").strip()
    if first_name:
        last_name = str(details.get("lastName") or "").strip()
        return f"{first_name} {last_name}".strip()
    return None


def _resolve_va_status(
    virtual_account: dict[str, Any], details: dict[str, Any]
) -> VirtualAccountStatus:
    due_status = str(virtual_account.get("status") or "").strip().lower()
    if due_status in {"failed", "rejected", "error"}:
        return VirtualAccountStatus.FAILED

    is_active = virtual_account.get("isActive", True)
    issued_at = virtual_account.get("issuedAt")
    has_issued_at = "issuedAt" not in virtual_account or bool(issued_at)

    if (
        virtual_account.get("deactivatedAt")
        or due_status in {"deactivated", "inactive", "closed"}
        or (is_active is False and issued_at)
    ):
        return VirtualAccountStatus.DEACTIVATED
    if (
        is_active is False
        or not has_issued_at
        or not details
        or due_status in {"pending", "in_review", "processing"}
    ):
        return VirtualAccountStatus.PENDING
    return VirtualAccountStatus.ACTIVE


def _require_non_blank(virtual_account: dict[str, Any], key: str) -> str:
    val = str(require_field(virtual_account, key, context="virtual account")).strip()
    if not val:
        raise DueUpstreamError(
            502,
            "due_malformed_response",
            f"Due API response missing '{key}' (virtual account).",
        )
    return val


def map_due_kyc_status(raw_status: str | None) -> KycStatus:
    """Normalize Due's kyc.status into profiles.kyc_status."""
    if not raw_status:
        return KycStatus.NOT_STARTED
    return DUE_KYC_STATUS_MAP.get(raw_status, KycStatus.UNDER_REVIEW)


def extract_account_updates(account: dict[str, Any]) -> dict[str, Any]:
    """Extract profile column updates from a Due account payload."""
    kyc_obj = account.get("kyc") or {}
    tos_obj = account.get("tos") or {}
    updates: dict[str, Any] = {}
    if kyc_obj.get("status"):
        updates["kyc_status"] = map_due_kyc_status(kyc_obj.get("status"))
    if tos_obj.get("status") in (TosStatus.PENDING, TosStatus.ACCEPTED):
        updates["tos_status"] = tos_obj["status"]
    if tos_obj.get("token"):
        updates["tos_token"] = tos_obj["token"]
    if tos_obj.get("link"):
        updates["tos_link"] = tos_obj["link"]
    accepted_at = parse_iso_datetime(tos_obj.get("acceptedAt"))
    if accepted_at is not None:
        updates["tos_accepted_at"] = accepted_at
    if account.get("status") == UserStatus.DEACTIVATED:
        updates["status"] = UserStatus.DEACTIVATED
    elif account.get("status") in (UserStatus.ACTIVE, "onboarding"):
        updates["status"] = UserStatus.ACTIVE
    return updates


def build_tos_url(
    tos_link: str | None, settings: Settings, redirect_url: str | None = None
) -> str | None:
    """Build a full Due Terms of Service URL with optional redirect query parameter."""
    if not tos_link:
        return None
    base = settings.due_app_url.rstrip("/")
    url = (
        tos_link
        if tos_link.startswith(("http://", "https://"))
        else f"{base}/{tos_link.lstrip('/')}"
    )
    if redirect_url:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}redirect={quote(redirect_url, safe='')}"
    return url


def find_video_id_check_id(submission: dict[str, Any]) -> str | None:
    """Return checkId if the submission contains a sumsub_video_id external check."""
    for check in submission.get("externalChecks") or []:
        if isinstance(check, dict) and check.get("type") == "sumsub_video_id" and check.get("id"):
            return str(check["id"])
    return None


def extract_va_fields(
    virtual_account: dict[str, Any], *, wallet_id: UUID | None = None
) -> dict[str, Any]:
    """Normalize a Due virtual account payload into virtual_accounts columns."""
    due_va_key = _require_non_blank(virtual_account, "key")
    schema_in = _require_non_blank(virtual_account, "schemaIn").lower()
    currency_in = _require_non_blank(virtual_account, "currencyIn").upper()
    rail_out = _require_non_blank(virtual_account, "railOut")
    currency_out = _require_non_blank(virtual_account, "currencyOut").upper()

    raw_details = virtual_account.get("details")
    details = raw_details if isinstance(raw_details, dict) else {}

    beneficiary = _extract_beneficiary(details)
    status = _resolve_va_status(virtual_account, details)
    is_named = bool(beneficiary and beneficiary != "Due Network S.L.")
    bank_fields = get_bank_rail(schema_in).extract_va_details(virtual_account)

    row: dict[str, Any] = {
        "due_va_id": virtual_account.get("id"),
        "due_va_key": due_va_key,
        "schema_in": schema_in,
        "currency_in": currency_in,
        "rail_out": rail_out,
        "currency_out": currency_out,
        "reference": virtual_account.get("reference"),
        "routing_number": bank_fields.get("routing_number"),
        "account_number": bank_fields.get("account_number"),
        "iban": bank_fields.get("iban"),
        "bank_name": bank_fields.get("bank_name"),
        "beneficiary_name": beneficiary,
        "details": raw_details,
        "is_named": is_named,
        "status": status,
    }
    if wallet_id is not None:
        row["wallet_id"] = wallet_id
    return row
