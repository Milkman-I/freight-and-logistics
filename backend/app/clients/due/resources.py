from collections.abc import Awaitable, Callable
from typing import Any

from app.clients.due.http import DueHttp
from app.core.due_errors import DueErrorCode
from app.schemas.meta import JsonValue


class _Resource:
    """Base namespace bound to a DueHttp transport."""

    def __init__(self, http: DueHttp) -> None:
        self._http = http


class AccountsApi(_Resource):
    """Due /v1/accounts operations."""

    async def get(self, account_id: str) -> dict[str, Any]:
        """Fetch a Due sub-account by ID."""
        return await self._http.get_object(f"/v1/accounts/{account_id}")

    async def list(
        self,
        *,
        external_id: str | None = None,
        max_pages: int = 50,
    ) -> list[dict[str, Any]]:
        """Paginate Due sub-accounts under this platform, optionally filtered by externalId."""
        params = {"externalId": external_id} if external_id else None
        return await self._http.paginate(
            "/v1/accounts/paginate",
            params=params,
            max_pages=max_pages,
        )

    async def create_or_recover(
        self,
        body: dict[str, Any],
        *,
        recover: Callable[[], Awaitable[dict[str, Any] | None]],
    ) -> dict[str, Any]:
        """Create a Due sub-account, recovering an existing one on externalId conflict."""
        return await self._http.post_or_recover(
            "/v1/accounts",
            json=body,
            conflict_codes=(DueErrorCode.ACCOUNT_EXTERNAL_ID_CONFLICT,),
            recover=recover,
        )


class KycApi(_Resource):
    """Due /v1/kyc and /v1/information_requests compliance operations."""

    async def create_session(self, account_id: str, *, force: bool = False) -> JsonValue:
        """Create a Sumsub KYC/KYB hosted session."""
        return await self._http.post(
            "/v1/kyc/session",
            account_id=account_id,
            json={"force": True} if force else {},
        )

    async def get_submission(self, account_id: str, submission_id: str) -> JsonValue:
        """Fetch a single compliance submission by ID."""
        return await self._http.get(
            f"/v1/kyc/submissions/{submission_id}",
            account_id=account_id,
        )

    async def list_submissions(self, account_id: str) -> list[dict[str, Any]]:
        """Paginate open compliance submissions for an account."""
        return await self._http.paginate("/v1/kyc/submissions", account_id=account_id)

    async def create_submission_session(self, account_id: str, submission_id: str) -> JsonValue:
        """Create a hosted submission session token."""
        return await self._http.post(
            "/v1/kyc/sessions",
            account_id=account_id,
            json={"submissionId": submission_id},
        )

    async def create_external_check_link(
        self, account_id: str, submission_id: str, check_id: str
    ) -> JsonValue:
        """Generate a hosted link for an external verification check (e.g. Sumsub video-ID)."""
        return await self._http.post(
            f"/v1/kyc/submissions/{submission_id}/external_checks/{check_id}/link",
            account_id=account_id,
            json={},
        )

    async def list_endorsements(self, account_id: str) -> list[dict[str, Any]]:
        """Paginate all channel endorsements for an account."""
        return await self._http.paginate("/v1/kyc/endorsements", account_id=account_id)

    async def request_endorsement(self, account_id: str, code: str) -> JsonValue:
        """Request a channel endorsement for an account."""
        return await self._http.post(
            f"/v1/kyc/endorsements/{code}",
            account_id=account_id,
            json={},
        )

    async def list_rfis(self, account_id: str) -> list[dict[str, Any]]:
        """Paginate all information requests (RFIs) for an account."""
        return await self._http.paginate("/v1/information_requests", account_id=account_id)

    async def create_rfi_session(self, account_id: str, rfi_id: str) -> dict[str, Any]:
        """Create a hosted session for an information request."""
        return await self._http.post_object(
            f"/v1/information_requests/{rfi_id}/session",
            account_id=account_id,
            json={},
        )


class WalletsApi(_Resource):
    """Due /v1/wallets operations."""

    async def list(self, account_id: str) -> list[dict[str, Any]]:
        """Paginate all wallets linked to an account."""
        return await self._http.paginate("/v1/wallets", account_id=account_id)

    async def link_or_recover(
        self,
        account_id: str,
        prefixed_address: str,
        *,
        recover: Callable[[], Awaitable[dict[str, Any] | None]],
    ) -> dict[str, Any]:
        """Link an external wallet, recovering an existing wallet on 409 conflict."""
        return await self._http.post_or_recover(
            "/v1/wallets",
            json={"address": prefixed_address},
            conflict_codes=(DueErrorCode.WALLET_ALREADY_EXISTS,),
            recover=recover,
            account_id=account_id,
        )

    async def get_balance(self, account_id: str, due_wallet_id: str) -> JsonValue:
        """Fetch token balances for a linked Due wallet."""
        return await self._http.get(
            f"/v1/wallets/{due_wallet_id}/balance",
            account_id=account_id,
        )


class VirtualAccountsApi(_Resource):
    """Due /v1/virtual_accounts operations."""

    async def list(self, account_id: str) -> list[dict[str, Any]]:
        """Paginate all virtual accounts for an account."""
        return await self._http.paginate("/v1/virtual_accounts/list", account_id=account_id)

    async def create_or_recover(
        self,
        account_id: str,
        body: dict[str, Any],
        *,
        recover: Callable[[], Awaitable[dict[str, Any] | None]],
    ) -> dict[str, Any]:
        """Create a virtual account, recovering an existing one on 409 conflict."""
        return await self._http.post_or_recover(
            "/v1/virtual_accounts",
            json=body,
            conflict_codes=(DueErrorCode.VIRTUAL_ACCOUNT_ALREADY_EXISTS,),
            recover=recover,
            account_id=account_id,
        )

    async def list_transactions(self, account_id: str, due_va_id: str) -> JsonValue:
        """List transactions (e.g. micro-deposits) associated with a virtual account."""
        return await self._http.get(
            "/v1/transactions",
            params={"virtualAccountId": due_va_id},
            account_id=account_id,
        )


class RecipientsApi(_Resource):
    """Due /v1/recipients operations."""

    async def list(self, account_id: str, *, with_deleted: bool = False) -> list[dict[str, Any]]:
        """Paginate payout recipients for an account."""
        params = {"withDeleted": "true"} if with_deleted else None
        return await self._http.paginate("/v1/recipients", params=params, account_id=account_id)

    async def create(self, account_id: str, body: dict[str, Any]) -> dict[str, Any]:
        """Create a payout recipient on Due."""
        return await self._http.post_object("/v1/recipients", account_id=account_id, json=body)

    async def delete(self, account_id: str, due_recipient_id: str) -> JsonValue:
        """Delete a payout recipient on Due."""
        return await self._http.delete(f"/v1/recipients/{due_recipient_id}", account_id=account_id)


class TransfersApi(_Resource):
    """Due /v1/transfers operations."""

    async def estimate(self, account_id: str, body: dict[str, Any]) -> JsonValue:
        """Request an indicative transfer estimate."""
        return await self._http.post("/v1/transfers/estimate", account_id=account_id, json=body)

    async def quote(self, account_id: str, body: dict[str, Any]) -> JsonValue:
        """Request a short-lived executable transfer quote."""
        return await self._http.post("/v1/transfers/quote", account_id=account_id, json=body)

    async def create_or_recover(
        self,
        account_id: str,
        body: dict[str, Any],
        *,
        recover: Callable[[], Awaitable[dict[str, Any] | None]],
    ) -> dict[str, Any]:
        """Create a transfer, recovering an existing transfer on externalId conflict."""
        return await self._http.post_or_recover(
            "/v1/transfers",
            json=body,
            conflict_codes=(DueErrorCode.TRANSFER_EXTERNAL_ID_EXISTS,),
            recover=recover,
            account_id=account_id,
        )

    async def get(self, account_id: str, due_transfer_id: str) -> dict[str, Any]:
        """Fetch a single transfer by Due ID."""
        return await self._http.get_object(
            f"/v1/transfers/{due_transfer_id}",
            account_id=account_id,
        )

    async def get_raw(self, account_id: str, due_transfer_id: str) -> JsonValue:
        """Fetch a single transfer without enforcing object shape."""
        return await self._http.get(
            f"/v1/transfers/{due_transfer_id}",
            account_id=account_id,
        )

    async def list(
        self, account_id: str, *, external_id: str | None = None
    ) -> list[dict[str, Any]]:
        """Paginate transfers for an account, optionally filtered by externalId."""
        params = {"externalId": external_id} if external_id else None
        return await self._http.paginate("/v1/transfers", params=params, account_id=account_id)

    async def create_funding_address(self, account_id: str, due_transfer_id: str) -> JsonValue:
        """Fetch a one-time crypto funding address for an outbound transfer."""
        return await self._http.post(
            f"/v1/transfers/{due_transfer_id}/funding_address",
            account_id=account_id,
            json={},
        )

    async def list_rfis(self, account_id: str, due_transfer_id: str) -> JsonValue:
        """List compliance information requests attached to a transfer."""
        return await self._http.get(
            f"/v1/transfers/{due_transfer_id}/information_requests",
            account_id=account_id,
        )


class WebhooksApi(_Resource):
    """Due /v1/webhook_endpoints delivery management operations."""

    async def list_events(self, endpoint_id: str, *, max_pages: int = 20) -> list[dict[str, Any]]:
        """Paginate delivery events for a registered webhook endpoint."""
        return await self._http.paginate(
            f"/v1/webhook_endpoints/{endpoint_id}/events",
            max_pages=max_pages,
        )

    async def retry_event(self, endpoint_id: str, event_id: str) -> JsonValue:
        """Trigger a manual retry for a failed webhook delivery."""
        return await self._http.post(
            f"/v1/webhook_endpoints/{endpoint_id}/events/{event_id}/retry",
            json={},
        )


class MetaApi(_Resource):
    """Due catalog, country, channel, schema, and institution metadata operations."""

    async def list_categories(
        self, account_type: str, *, next_cursor: str | None = None
    ) -> JsonValue:
        """List account categories for onboarding."""
        return await self._http.get(
            "/v1/account_categories",
            params={"accountType": account_type, "next": next_cursor},
        )

    async def list_countries(self) -> JsonValue:
        """List supported countries."""
        return await self._http.get("/v1/countries")

    async def list_subdivisions(self, country_code: str) -> JsonValue:
        """List states/provinces for a country code."""
        return await self._http.get(f"/v1/countries/subdivisions/{country_code}")

    async def list_channels(
        self, *, only_available: bool = False, account_id: str | None = None
    ) -> JsonValue:
        """List payment channels, optionally filtered to available channels for an account."""
        params = {"onlyAvailable": "true"} if (only_available and account_id) else None
        return await self._http.get("/v1/channels", params=params, account_id=account_id)

    async def list_schemas(self) -> JsonValue:
        """List recipient and virtual account schemas."""
        return await self._http.get("/v1/schemas")

    async def list_institutions(
        self, account_id: str, country_code: str, schema_name: str
    ) -> JsonValue:
        """List financial institutions for a country and bank schema."""
        return await self._http.get(
            f"/v1/financial_institutions/{country_code}/{schema_name}",
            account_id=account_id,
        )


class FxApi(_Resource):
    """Public Due /fx market and quote operations."""

    async def list_markets(self) -> JsonValue:
        """List public FX markets and ask rates."""
        return await self._http.get("/markets")

    async def create_quote(self, body: dict[str, str]) -> JsonValue:
        """Create a 30-second executable FX quote."""
        return await self._http.post("/quote", json=body)


class SandboxApi(_Resource):
    """Due /dev sandbox-only simulation endpoints."""

    async def approve_kyc(self, account_id: str) -> JsonValue:
        """Simulate Sumsub KYC approval in sandbox."""
        return await self._http.post(
            f"/dev/sumsub/applicants/{account_id}/approve",
            json={},
        )

    async def reject_kyc(self, account_id: str, reject_type: str) -> JsonValue:
        """Simulate Sumsub KYC rejection or resubmission request in sandbox."""
        return await self._http.post(
            f"/dev/sumsub/applicants/{account_id}/applicantReviewed/RED",
            json={
                "review": {
                    "reviewStatus": "completed",
                    "reviewResult": {
                        "reviewAnswer": "RED",
                        "reviewRejectType": reject_type,
                    },
                }
            },
        )

    async def simulate_payin(self, body: dict[str, Any]) -> JsonValue:
        """Simulate an incoming fiat pay-in in sandbox."""
        return await self._http.post("/dev/payin", json=body)
