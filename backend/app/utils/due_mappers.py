from typing import Any
from urllib.parse import quote

from app.config import Settings

DUE_KYC_STATUS_MAP: dict[str, str] = {
    "pending": "not_started",
    "manual_review": "under_review",
    "resubmission_required": "incomplete",
    "passed": "approved",
    "failed": "rejected",
}


def map_due_kyc_status(raw_status: str | None) -> str:
    """Normalize Due's kyc.status into profiles.kyc_status."""
    if not raw_status:
        return "not_started"
    return DUE_KYC_STATUS_MAP.get(raw_status, "under_review")


def build_tos_url(tos_link: str | None, settings: Settings, redirect_url: str | None = None) -> str | None:
    """Build a full Due Terms of Service URL with optional redirect query parameter."""
    if not tos_link:
        return None
    base = settings.due_app_url.rstrip("/")
    url = tos_link if tos_link.startswith("http") else f"{base}/{tos_link.lstrip('/')}"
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


def extract_va_fields(virtual_account: dict[str, Any], *, wallet_row: dict[str, Any] | None = None) -> dict[str, Any]:
    """Normalize a Due virtual account payload into Supabase virtual_accounts columns."""
    schema_in = str(virtual_account.get("schemaIn") or "")
    currency_in = str(virtual_account.get("currencyIn") or "").upper()
    raw_details = virtual_account.get("details")
    details = raw_details if isinstance(raw_details, dict) else {}
    is_active = virtual_account.get("isActive", True)
    due_status = str(virtual_account.get("status") or "").strip().lower()
    deactivated_at = virtual_account.get("deactivatedAt")
    has_issued_at = "issuedAt" not in virtual_account or bool(virtual_account.get("issuedAt"))

    beneficiary = (
        details.get("accountName") or details.get("companyName") or details.get("beneficiaryName")
    )
    if not beneficiary and details.get("firstName"):
        beneficiary = f"{details.get('firstName', '')} {details.get('lastName', '')}".strip()

    if (
        deactivated_at
        or due_status in {"deactivated", "inactive", "closed"}
        or (is_active is False and virtual_account.get("issuedAt"))
    ):
        status = "deactivated"
    elif (
        is_active is False
        or not has_issued_at
        or not details
        or due_status in {"pending", "in_review", "processing"}
    ):
        status = "pending"
    else:
        status = "active"

    is_named = bool(beneficiary and beneficiary != "Due Network S.L.")

    row: dict[str, Any] = {
        "due_va_id": virtual_account.get("id"),
        "due_va_key": virtual_account.get("key"),
        "schema_in": schema_in,
        "currency_in": currency_in,
        "rail_out": virtual_account.get("railOut"),
        "currency_out": virtual_account.get("currencyOut"),
        "reference": virtual_account.get("reference"),
        "routing_number": (
            details.get("routingNumber")
            or details.get("routingNumberACH")
            or details.get("routingNumberWire")
            or details.get("routingNumberRTP")
        ),
        "account_number": details.get("accountNumber"),
        "iban": details.get("IBAN") or details.get("iban"),
        "bank_name": details.get("bankName"),
        "beneficiary_name": beneficiary,
        "details": raw_details,
        "is_named": is_named,
        "status": status,
    }
    if wallet_row:
        row["wallet_id"] = wallet_row["id"]
    return row


def extract_account_updates(account: dict[str, Any]) -> dict[str, Any]:
    """Extract profile column updates from a Due account payload."""
    kyc_obj = account.get("kyc") or {}
    tos_obj = account.get("tos") or {}
    updates: dict[str, Any] = {}
    if kyc_obj.get("status"):
        updates["kyc_status"] = map_due_kyc_status(kyc_obj.get("status"))
    if tos_obj.get("status") in ("pending", "accepted"):
        updates["tos_status"] = tos_obj["status"]
    if tos_obj.get("token"):
        updates["tos_token"] = tos_obj["token"]
    if tos_obj.get("link"):
        updates["tos_link"] = tos_obj["link"]
    if tos_obj.get("acceptedAt"):
        updates["tos_accepted_at"] = tos_obj["acceptedAt"]
    if account.get("status") == "deactivated":
        updates["status"] = "deactivated"
    elif account.get("status") in ("active", "onboarding"):
        updates["status"] = "active"
    return updates
