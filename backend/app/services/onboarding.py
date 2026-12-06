from typing import Any
from urllib.parse import quote

from app.clients.due import DueClient, get_due_client, require_field
from app.clients.supabase import get_supabase_client
from app.config import Settings, get_settings
from app.core.auth import CurrentUser, get_user_profile, require_due_account
from app.core.errors import DueAPIError
from app.schemas.onboarding import (
    CreateOnboardingAccountRequest,
    OnboardingAccountResponse,
    OnboardingStatusResponse,
)
from app.services.compliance import count_open_compliance_tasks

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


def build_tos_url(
    tos_link: str | None,
    settings: Settings,
    redirect_url: str | None = None,
) -> str | None:
    """Build a full Due Terms of Service URL with optional redirect query parameter."""
    if not tos_link:
        return None
    base = settings.due_app_url.rstrip("/")
    url = tos_link if tos_link.startswith("http") else f"{base}/{tos_link.lstrip('/')}"
    if redirect_url:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}redirect={quote(redirect_url, safe='')}"
    return url


def _assert_onboarding_eligible(profile: dict[str, Any]) -> None:
    if profile.get("status") == "deactivated":
        raise DueAPIError(403, "account_deactivated", "This account has been deactivated.")
    if profile.get("kyc_status") == "rejected":
        raise DueAPIError(403, "kyc_rejected", "Identity verification was rejected.")


async def _sync_account_fields(user_id: str, account: dict[str, Any]) -> dict[str, Any]:
    """Persist latest Due account KYC, ToS, and status into profiles."""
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
    if updates:
        await get_supabase_client().update("profiles", updates, {"id": user_id})
    return updates


async def _recover_due_account_by_external_id(
    due: DueClient,
    user_id: str,
) -> dict[str, Any] | None:
    for account in await due.paginate_items("/v1/accounts"):
        if account.get("externalId") == user_id:
            return account
    return None


async def get_onboarding_status(
    user: CurrentUser,
    *,
    sync: bool = False,
    due: DueClient | None = None,
    settings: Settings | None = None,
) -> OnboardingStatusResponse:
    """Return the user's onboarding, KYC, ToS, and open compliance task counts."""
    settings = settings or get_settings()
    due = due or get_due_client()
    profile = await get_user_profile(user.id)
    due_account_id = profile.get("due_account_id")

    if sync and due_account_id:
        account = await due.get(f"/v1/accounts/{due_account_id}")
        await _sync_account_fields(user.id, account)
        profile = await get_user_profile(user.id)

    open_count = await count_open_compliance_tasks(user.id, profile)
    return OnboardingStatusResponse(
        due_account_id=profile.get("due_account_id"),
        account_type=profile.get("account_type"),
        country=profile.get("country"),
        category=profile.get("category"),
        kyc_status=profile.get("kyc_status", "not_started"),
        tos_status=profile.get("tos_status", "pending"),
        tos_url=build_tos_url(profile.get("tos_link"), settings),
        open_tasks_count=open_count,
    )


async def ensure_onboarding_account(
    user: CurrentUser,
    payload: CreateOnboardingAccountRequest,
    *,
    due: DueClient | None = None,
    settings: Settings | None = None,
) -> OnboardingAccountResponse:
    """Create or resume a user's Due onboarding account and return ToS/KYC links."""
    settings = settings or get_settings()
    due = due or get_due_client()
    supabase = get_supabase_client()
    profile = await get_user_profile(user.id)
    _assert_onboarding_eligible(profile)
    due_account_id = profile.get("due_account_id")

    if not due_account_id:
        body: dict[str, Any] = {
            "type": payload.type,
            "name": payload.name.strip(),
            "email": profile.get("email") or user.email,
            "country": payload.country.upper(),
            "category": payload.category,
            "externalId": user.id,
        }
        if payload.kyc_return_url:
            body["kycReturnUrl"] = payload.kyc_return_url

        try:
            account = await due.post("/v1/accounts", json_body=body)
        except DueAPIError as exc:
            is_conflict = (
                exc.status_code == 409
                or exc.code == "err_account_external_id_conflict"
                or "external id already exists" in exc.message.lower()
            )
            if not is_conflict:
                raise
            recovered = await _recover_due_account_by_external_id(due, user.id)
            if not recovered:
                raise
            account = recovered

        due_account_id = str(require_field(account, "id", context="create account"))
        tos_obj = account.get("tos") or {}
        kyc_obj = account.get("kyc") or {}
        raw_tos_status = tos_obj.get("status")
        tos_status = raw_tos_status if raw_tos_status in ("pending", "accepted") else "pending"

        await supabase.update(
            "profiles",
            {
                "due_account_id": due_account_id,
                "account_type": payload.type,
                "country": payload.country.upper(),
                "category": payload.category,
                "full_name": profile.get("full_name") or payload.name.strip(),
                "kyc_status": map_due_kyc_status(kyc_obj.get("status")),
                "tos_status": tos_status,
                "tos_token": tos_obj.get("token"),
                "tos_link": tos_obj.get("link"),
                "tos_accepted_at": tos_obj.get("acceptedAt"),
                "status": "deactivated" if account.get("status") == "deactivated" else "active",
            },
            {"id": user.id},
        )
        profile = await get_user_profile(user.id)

    kyc_url: str | None = None
    if profile.get("kyc_status") != "approved":
        session = await due.post("/v1/kyc/session", account_id=due_account_id, json_body={})
        kyc_url = session.get("link")

    return OnboardingAccountResponse(
        due_account_id=str(due_account_id),
        kyc_status=profile.get("kyc_status", "not_started"),
        tos_status=profile.get("tos_status", "pending"),
        tos_url=build_tos_url(profile.get("tos_link"), settings, payload.kyc_return_url),
        kyc_url=kyc_url,
    )


async def get_tos_link(
    user: CurrentUser,
    *,
    redirect_url: str | None = None,
    due: DueClient | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Return the user's Terms of Service status and hosted acceptance URL."""
    settings = settings or get_settings()
    due = due or get_due_client()
    profile, due_account_id = await require_due_account(user)
    if not profile.get("tos_link"):
        account = await due.get(f"/v1/accounts/{due_account_id}")
        await _sync_account_fields(user.id, account)
        profile = await get_user_profile(user.id)

    return {
        "tos_status": profile.get("tos_status", "pending"),
        "tos_url": build_tos_url(profile.get("tos_link"), settings, redirect_url),
    }


async def get_kyc_link(
    user: CurrentUser,
    *,
    force: bool = False,
    due: DueClient | None = None,
) -> dict[str, Any]:
    """Generate a hosted Sumsub KYC link for an unapproved onboarding account."""
    due = due or get_due_client()
    profile, due_account_id = await require_due_account(user)
    _assert_onboarding_eligible(profile)
    if profile.get("kyc_status") == "approved":
        raise DueAPIError(409, "kyc_already_approved", "Identity verification is already approved.")
    body = {"force": True} if force else {}
    session = await due.post("/v1/kyc/session", account_id=due_account_id, json_body=body)
    return {
        "kyc_status": profile.get("kyc_status", "not_started"),
        "kyc_url": session.get("link"),
    }
