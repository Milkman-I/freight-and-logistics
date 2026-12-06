from typing import Any
from urllib.parse import quote

from app.clients.due import DueClient, get_due_client
from app.clients.supabase import get_supabase_client
from app.config import Settings, get_settings
from app.core.auth import CurrentUser, get_user_profile, require_due_account
from app.core.errors import DueAPIError
from app.schemas.onboarding import (
    CreateOnboardingAccountRequest,
    OnboardingAccountResponse,
    OnboardingStatusResponse,
)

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
    if not tos_link:
        return None
    base = settings.due_app_url.rstrip("/")
    url = tos_link if tos_link.startswith("http") else f"{base}{tos_link}"
    if redirect_url:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}redirect={quote(redirect_url, safe='')}"
    return url


async def _sync_account_fields(user_id: str, account: dict[str, Any]) -> dict[str, Any]:
    """Persist latest Due account KYC & ToS state into profiles."""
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
    if updates:
        await get_supabase_client().update("profiles", updates, {"id": user_id})
    return updates


async def get_onboarding_status(
    user: CurrentUser,
    *,
    sync: bool = False,
    due: DueClient | None = None,
    settings: Settings | None = None,
) -> OnboardingStatusResponse:
    settings = settings or get_settings()
    due = due or get_due_client()
    sb = get_supabase_client()
    profile = await get_user_profile(user.id)
    due_account_id = profile.get("due_account_id")

    if (
        sync
        and due_account_id
        and (profile.get("kyc_status") != "approved" or profile.get("tos_status") != "accepted")
    ):
        account = await due.get(f"/v1/accounts/{due_account_id}")
        await _sync_account_fields(user.id, account)
        profile = await get_user_profile(user.id)

    open_count = await sb.count(
        "compliance_submissions",
        {"user_id": user.id, "status": "open"},
    )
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


async def create_or_resume_onboarding_account(
    user: CurrentUser,
    payload: CreateOnboardingAccountRequest,
    *,
    due: DueClient | None = None,
    settings: Settings | None = None,
) -> OnboardingAccountResponse:
    settings = settings or get_settings()
    due = due or get_due_client()
    sb = get_supabase_client()
    profile = await get_user_profile(user.id)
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

        account = await due.post("/v1/accounts", json_body=body)
        due_account_id = str(account["id"])
        tos_obj = account.get("tos") or {}
        kyc_obj = account.get("kyc") or {}

        await sb.update(
            "profiles",
            {
                "due_account_id": due_account_id,
                "account_type": payload.type,
                "country": payload.country.upper(),
                "category": payload.category,
                "full_name": profile.get("full_name") or payload.name.strip(),
                "kyc_status": map_due_kyc_status(kyc_obj.get("status")),
                "tos_status": tos_obj.get("status") or "pending",
                "tos_token": tos_obj.get("token"),
                "tos_link": tos_obj.get("link"),
                "tos_accepted_at": tos_obj.get("acceptedAt"),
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
    due = due or get_due_client()
    profile, due_account_id = await require_due_account(user)
    if profile.get("kyc_status") == "approved":
        raise DueAPIError(409, "kyc_already_approved", "Identity verification is already approved.")
    body = {"force": True} if force else {}
    session = await due.post("/v1/kyc/session", account_id=due_account_id, json_body=body)
    return {
        "kyc_status": profile.get("kyc_status", "not_started"),
        "kyc_url": session.get("link"),
    }
