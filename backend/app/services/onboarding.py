from typing import Any

from app.clients.due import DueClient, get_due_client, require_field
from app.config import Settings, get_settings
from app.core.auth import CurrentUser, get_user_profile, require_due_account, sync_profile_from_due
from app.core.due_errors import DueErrorCode, is_due_conflict
from app.core.errors import DueAPIError
from app.db.profiles import update_profile
from app.schemas.onboarding import (
    CreateOnboardingAccountRequest,
    OnboardingAccountResponse,
    OnboardingStatusResponse,
)
from app.services.compliance import count_open_compliance_tasks
from app.utils.due_mappers import (
    build_tos_url,
    extract_account_updates,
)


def _check_onboarding_eligible(profile: dict[str, Any]) -> None:
    if profile.get("status") == "deactivated":
        raise DueAPIError(403, "account_deactivated", "This account has been deactivated.")
    if profile.get("kyc_status") == "rejected":
        raise DueAPIError(403, "kyc_rejected", "Identity verification was rejected.")


async def _find_due_account_by_external_id(due: DueClient, user_id: str) -> dict[str, Any] | None:
    for account in await due.paginate_items("/v1/accounts/paginate"):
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
        profile = await sync_profile_from_due(user.id, due_account_id, due=due)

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


async def create_onboarding_account(
    user: CurrentUser,
    payload: CreateOnboardingAccountRequest,
    *,
    due: DueClient | None = None,
    settings: Settings | None = None,
) -> OnboardingAccountResponse:
    """Create or resume a user's Due onboarding account and return ToS/KYC links."""
    settings = settings or get_settings()
    due = due or get_due_client()
    profile = await get_user_profile(user.id)
    _check_onboarding_eligible(profile)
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
            if not is_due_conflict(exc, DueErrorCode.ACCOUNT_EXTERNAL_ID_CONFLICT):
                raise
            recovered = await _find_due_account_by_external_id(due, user.id)
            if not recovered:
                raise
            account = recovered

        due_account_id = str(require_field(account, "id", context="create account"))
        account_updates = extract_account_updates(account)
        updated = await update_profile(
            user.id,
            {
                "tos_status": "pending",
                "due_account_id": due_account_id,
                "account_type": payload.type,
                "country": payload.country.upper(),
                "category": payload.category,
                "full_name": profile.get("full_name") or payload.name.strip(),
                **account_updates,
            },
        )
        profile = updated[0] if updated else await get_user_profile(user.id)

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
        profile = await sync_profile_from_due(user.id, due_account_id, due=due)

    return {
        "tos_status": profile.get("tos_status", "pending"),
        "tos_url": build_tos_url(profile.get("tos_link"), settings, redirect_url),
    }


async def get_kyc_link(
    user: CurrentUser, *, force: bool = False, due: DueClient | None = None
) -> dict[str, Any]:
    """Generate a hosted Sumsub KYC link for an unapproved onboarding account."""
    due = due or get_due_client()
    profile, due_account_id = await require_due_account(user)
    _check_onboarding_eligible(profile)
    if profile.get("kyc_status") == "approved":
        raise DueAPIError(409, "kyc_already_approved", "Identity verification is already approved.")
    body = {"force": True} if force else {}
    session = await due.post("/v1/kyc/session", account_id=due_account_id, json_body=body)
    return {
        "kyc_status": profile.get("kyc_status", "not_started"),
        "kyc_url": session.get("link"),
    }
