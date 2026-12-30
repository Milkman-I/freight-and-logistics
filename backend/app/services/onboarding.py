from typing import Any
from urllib.parse import quote, urlsplit

from app.clients.due import DueClient, get_due_client, require_field
from app.config import Settings, get_settings
from app.core.auth import (
    extract_account_updates,
    get_user_profile,
    require_due_account,
    sync_profile_from_due,
)
from app.core.enums import AccountType, KycStatus, TosStatus
from app.core.errors import ConflictError, InvalidInputError, PermissionDeniedError
from app.db.models import Profile
from app.db.profiles import update_profile
from app.schemas.auth import CurrentUser
from app.schemas.onboarding import (
    CreateOnboardingAccountRequest,
    KycLinkResponse,
    OnboardingAccountResponse,
    OnboardingStatusResponse,
    TosLinkResponse,
)
from app.services.compliance import ComplianceService


class OnboardingService:
    """Due account creation, KYC/KYB status, and ToS/Sumsub onboarding links."""

    def __init__(
        self,
        due: DueClient | None = None,
        settings: Settings | None = None,
        compliance: ComplianceService | None = None,
    ) -> None:
        self._due = due or get_due_client()
        self._settings = settings or get_settings()
        self._compliance = compliance or ComplianceService(due=self._due, settings=self._settings)

    # --- Helpers ---

    @staticmethod
    def _build_tos_url(
        tos_link: str | None,
        settings: Settings,
        redirect_url: str | None = None,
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

    @staticmethod
    def _require_kyc_not_rejected(profile: Profile) -> None:
        if profile.kyc_status == KycStatus.REJECTED:
            raise PermissionDeniedError("kyc_rejected", "Identity verification was rejected.")

    @staticmethod
    def _extract_kyc_link(session: Any) -> str | None:
        if not isinstance(session, dict):
            return None
        raw_link = session.get("link")
        return str(raw_link) if raw_link else None

    @staticmethod
    def _validate_redirect_origin(url: str | None, settings: Settings) -> str | None:
        """In live mode, restrict redirect/return URLs to configured frontend/CORS origins."""
        if not url:
            return None
        if not settings.is_live:
            return url
        allowed_hosts = {
            urlsplit(origin).netloc.lower()
            for origin in [*settings.cors_origins, settings.frontend_base_url]
            if urlsplit(origin).netloc
        }
        target_host = urlsplit(url).netloc.lower()
        if target_host not in allowed_hosts:
            raise InvalidInputError(
                "invalid_redirect_url",
                "Redirect URL host is not in the allowed origins list.",
            )
        return url

    async def _find_due_account_by_external_id(self, user_id: str) -> dict[str, Any] | None:
        for account in await self._due.accounts.list(external_id=user_id):
            if account.get("externalId") == user_id:
                return account
        return None

    # --- Public API ---

    async def get_onboarding_status(
        self,
        user: CurrentUser,
    ) -> OnboardingStatusResponse:
        """Return the user's onboarding, KYC, ToS, and open compliance task counts."""
        profile = await get_user_profile(user.id)

        open_count = await self._compliance.count_open_compliance_tasks(user.id, profile)
        return OnboardingStatusResponse(
            due_account_id=profile.due_account_id,
            account_type=AccountType(profile.account_type)
            if profile.account_type is not None
            else None,
            country=profile.country,
            category=profile.category,
            kyc_status=KycStatus(profile.kyc_status),
            tos_status=TosStatus(profile.tos_status),
            tos_url=self._build_tos_url(profile.tos_link, self._settings),
            open_tasks_count=open_count,
        )

    async def create_onboarding_account(
        self,
        user: CurrentUser,
        payload: CreateOnboardingAccountRequest,
    ) -> OnboardingAccountResponse:
        """Create or resume a user's Due onboarding account and return ToS/KYC links."""
        profile = await get_user_profile(user.id)
        self._require_kyc_not_rejected(profile)
        return_url = self._validate_redirect_origin(payload.kyc_return_url, self._settings)
        due_account_id = profile.due_account_id

        if not due_account_id:
            user_id_str = str(user.id)
            body: dict[str, Any] = {
                "type": payload.type,
                "name": payload.name,
                "email": profile.email or user.email,
                "country": payload.country.upper(),
                "category": payload.category,
                "externalId": user_id_str,
            }
            if return_url:
                body["kycReturnUrl"] = return_url

            account = await self._due.accounts.create_or_recover(
                body,
                recover=lambda: self._find_due_account_by_external_id(user_id_str),
            )

            due_account_id = str(require_field(account, "id", context="create account"))
            account_updates = extract_account_updates(account)

            updates: dict[str, object] = {
                "tos_status": TosStatus.PENDING,
                "due_account_id": due_account_id,
                "account_type": payload.type,
                "country": payload.country.upper(),
                "category": payload.category,
                "full_name": profile.full_name or payload.name,
                **account_updates,
            }
            updated = await update_profile(user.id, **updates)
            profile = updated if updated is not None else await get_user_profile(user.id)

        kyc_url: str | None = None
        if profile.kyc_status != KycStatus.APPROVED:
            session = await self._due.kyc.create_session(due_account_id)
            kyc_url = self._extract_kyc_link(session)

        return OnboardingAccountResponse(
            due_account_id=due_account_id,
            kyc_status=KycStatus(profile.kyc_status),
            tos_status=TosStatus(profile.tos_status),
            tos_url=self._build_tos_url(profile.tos_link, self._settings, return_url),
            kyc_url=kyc_url,
        )

    async def get_tos_link(
        self,
        user: CurrentUser,
        *,
        redirect_url: str | None = None,
    ) -> TosLinkResponse:
        """Return the user's Terms of Service status and hosted acceptance URL."""
        safe_redirect = self._validate_redirect_origin(redirect_url, self._settings)
        profile, due_account_id = await require_due_account(user)
        if not profile.tos_link:
            profile = await sync_profile_from_due(user.id, due_account_id, due=self._due)

        return TosLinkResponse(
            tos_status=TosStatus(profile.tos_status),
            tos_url=self._build_tos_url(profile.tos_link, self._settings, safe_redirect),
        )

    async def create_kyc_link(
        self,
        user: CurrentUser,
        *,
        force: bool = False,
    ) -> KycLinkResponse:
        """Generate a hosted Sumsub KYC link for an unapproved onboarding account."""
        profile, due_account_id = await require_due_account(user)
        self._require_kyc_not_rejected(profile)
        if profile.kyc_status == KycStatus.APPROVED:
            raise ConflictError(
                "kyc_already_approved", "Identity verification is already approved."
            )
        session = await self._due.kyc.create_session(due_account_id, force=force)
        return KycLinkResponse(
            kyc_status=KycStatus(profile.kyc_status),
            kyc_url=self._extract_kyc_link(session),
        )


def get_onboarding_service() -> OnboardingService:
    """FastAPI dependency provider for OnboardingService."""
    return OnboardingService()
