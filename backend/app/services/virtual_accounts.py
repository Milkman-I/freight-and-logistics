from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from app.banks import BaseBankRail, get_bank_rail
from app.clients.due import DueClient, extract_items, get_due_client, require_field
from app.config import Settings, get_settings
from app.core.auth import require_due_account, require_verified_user
from app.core.due_errors import DueErrorCode
from app.core.enums import AccountType, ChannelType, EndorsementStatus, VirtualAccountStatus
from app.core.errors import (
    ConflictError,
    DueUpstreamError,
    InvalidInputError,
    NotFoundError,
    PermissionDeniedError,
)
from app.db.compliance import list_user_endorsements
from app.db.models import Profile, VirtualAccount
from app.db.virtual_accounts import (
    get_active_virtual_account,
    get_user_virtual_account,
    list_user_virtual_accounts,
    save_virtual_account,
)
from app.db.wallets import get_user_wallet_by_due_id
from app.schemas.auth import CurrentUser
from app.schemas.meta import JsonValue
from app.schemas.virtual_accounts import CreateVirtualAccountRequest, VirtualAccountResponse
from app.services.compliance import ComplianceService
from app.services.pricing import get_user_fee
from app.services.wallets import WalletService
from app.utils.datetime import parse_iso_datetime


class VirtualAccountService:
    """Static fiat virtual account provisioning, sync, and micro-deposit lookup."""

    def __init__(
        self,
        due: DueClient | None = None,
        settings: Settings | None = None,
        compliance: ComplianceService | None = None,
        wallets: WalletService | None = None,
    ) -> None:
        self._due = due or get_due_client()
        self._settings = settings or get_settings()
        self._compliance = compliance or ComplianceService(due=self._due, settings=self._settings)
        self._wallets = wallets or WalletService(due=self._due)

    # --- Static Field Extraction Helpers ---

    @staticmethod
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

    @staticmethod
    def _resolve_va_status(
        virtual_account: dict[str, Any],
        details: dict[str, Any],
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

    @staticmethod
    def _require_non_blank(virtual_account: dict[str, Any], key: str) -> str:
        val = str(require_field(virtual_account, key, context="virtual account")).strip()
        if not val:
            raise DueUpstreamError(
                502,
                "due_malformed_response",
                f"Due API response missing '{key}' (virtual account).",
            )
        return val

    @staticmethod
    def _extract_matching_channels(
        channels_raw: Any,
        schema_in: str,
        currency_in: str,
        account_type: str | None,
    ) -> list[dict[str, Any]]:
        channels = extract_items(channels_raw, key="channels")
        return [
            channel
            for channel in channels
            if channel.get("type") == ChannelType.STATIC_DEPOSIT
            and str(channel.get("currencyCode", "")).upper() == currency_in
            and schema_in
            in [
                str(s).strip().lower()
                for s in (channel.get("railSettings") or {}).get("schemas", [])
            ]
            and (not account_type or channel.get("accountType") in (None, "any", account_type))
        ]

    @classmethod
    def extract_va_fields(
        cls,
        virtual_account: dict[str, Any],
        *,
        wallet_id: UUID | None = None,
    ) -> dict[str, Any]:
        """Normalize a Due virtual account payload into virtual_accounts columns."""
        due_va_key = cls._require_non_blank(virtual_account, "key")
        schema_in = cls._require_non_blank(virtual_account, "schemaIn").lower()
        currency_in = cls._require_non_blank(virtual_account, "currencyIn").upper()
        rail_out = cls._require_non_blank(virtual_account, "railOut")
        currency_out = cls._require_non_blank(virtual_account, "currencyOut").upper()

        raw_details = virtual_account.get("details")
        details = raw_details if isinstance(raw_details, dict) else {}

        beneficiary = cls._extract_beneficiary(details)
        status = cls._resolve_va_status(virtual_account, details)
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

    # --- Channel, Endorsement & Persistence Helpers ---

    async def _resolve_channel_endorsements(
        self,
        due_account_id: str,
        schema_in: str,
        currency_in: str,
        *,
        account_type: str | None = None,
    ) -> set[str]:
        """Ensure the requested static_deposit channel exists and return minimal endorsements."""
        avail_raw = await self._due.get(
            "/v1/channels",
            params={"onlyAvailable": "true"},
            account_id=due_account_id,
        )
        matching = self._extract_matching_channels(avail_raw, schema_in, currency_in, account_type)
        if not matching:
            # Fallback to full channel catalog so endorsement-gated rails trigger
            # endorsement_required instead of failing as unavailable before endorsement approval.
            all_raw = await self._due.get("/v1/channels", account_id=due_account_id)
            matching = self._extract_matching_channels(
                all_raw, schema_in, currency_in, account_type
            )

        if not matching:
            raise InvalidInputError(
                "channel_not_available",
                f"{currency_in} bank accounts ({schema_in}) are not available "
                "for your account country.",
                status_code=400,
            )

        endorsement_sets = [
            {str(code) for code in (channel.get("endorsementsRequired") or [])}
            for channel in matching
        ]
        return set(min(endorsement_sets, key=lambda codes: len(codes)))

    async def _check_endorsements_approved(
        self,
        user: CurrentUser,
        due_account_id: str,
        required_codes: set[str],
    ) -> None:
        """Verify all required endorsements are approved, syncing from Due if missing locally."""
        if not required_codes:
            return
        endorsement_rows = await list_user_endorsements(user.id, codes=list(required_codes))
        approved = {
            row.code for row in endorsement_rows if row.status == EndorsementStatus.APPROVED
        }
        missing = sorted(required_codes - approved)
        if missing:
            synced = await self._compliance.sync_endorsements(user, due_account_id=due_account_id)
            # Replace (never union) approved set so revoked endorsements on Due are rejected.
            approved = {e.code for e in synced if e.status == EndorsementStatus.APPROVED}
            missing = sorted(required_codes - approved)
        if missing:
            raise InvalidInputError(
                "endorsement_required",
                f"Required endorsements not approved yet: {', '.join(missing)}",
                status_code=400,
                fields={"missing_endorsements": missing},
            )

    async def _ensure_va_prerequisites(
        self,
        user: CurrentUser,
        profile: Profile,
        due_account_id: str,
        bank_rail: BaseBankRail,
        schema_in: str,
        currency_in: str,
    ) -> None:
        """Verify rail eligibility, channel availability, and required endorsements."""
        eligibility = bank_rail.check_eligibility(
            {"country": profile.country, "account_type": profile.account_type}
        )
        if not eligibility.eligible:
            raise PermissionDeniedError(
                "rail_ineligible",
                eligibility.reason or "Your account is not eligible for this bank rail.",
                fields={"requirements": list(eligibility.requirements)},
            )

        required_codes = await self._resolve_channel_endorsements(
            due_account_id,
            schema_in,
            currency_in,
            account_type=profile.account_type,
        )
        # Enforce named EUR IBANs for business accounts before opening a SEPA VA.
        if (
            schema_in == "bank_sepa"
            and currency_in == "EUR"
            and profile.account_type == AccountType.BUSINESS
        ):
            required_codes.add("eur_va_named_v1")
        await self._check_endorsements_approved(user, due_account_id, required_codes)

    async def _recover_existing_va(
        self,
        due_account_id: str,
        *,
        due_wallet_id: str,
        schema_in: str,
        currency_in: str,
        rail_out: str,
        currency_out: str,
    ) -> dict[str, Any] | None:
        """Recover an existing matching virtual account on Due after a 409 conflict."""
        items = await self._due.paginate_items(
            "/v1/virtual_accounts/list", account_id=due_account_id
        )
        return next(
            (
                va
                for va in items
                if va.get("destination") == due_wallet_id
                and str(va.get("schemaIn") or "").strip().lower() == schema_in
                and str(va.get("currencyIn") or "").strip().upper() == currency_in
                and va.get("railOut") == rail_out
                and str(va.get("currencyOut") or "").strip().upper() == currency_out
            ),
            None,
        )

    async def upsert_virtual_account(
        self,
        user_id: UUID,
        virtual_account: dict[str, Any],
        *,
        wallet_id: UUID | None = None,
        source_updated_at: datetime | None = None,
    ) -> VirtualAccount:
        """Normalize and upsert a Due virtual account row into PostgreSQL."""
        fields = self.extract_va_fields(virtual_account, wallet_id=wallet_id)
        resolved_wallet_id: UUID | None = fields.pop("wallet_id", None)
        if resolved_wallet_id is None and virtual_account.get("destination"):
            wallet = await get_user_wallet_by_due_id(user_id, str(virtual_account["destination"]))
            if wallet is not None:
                resolved_wallet_id = wallet.id

        return await save_virtual_account(
            user_id=user_id,
            wallet_id=resolved_wallet_id,
            source_updated_at=source_updated_at
            or parse_iso_datetime(virtual_account.get("updatedAt")),
            **fields,
        )

    async def _upsert_virtual_account(
        self,
        user_id: UUID,
        virtual_account: dict[str, Any],
        *,
        wallet_id: UUID | None = None,
        source_updated_at: datetime | None = None,
    ) -> VirtualAccount:
        return await self.upsert_virtual_account(
            user_id,
            virtual_account,
            wallet_id=wallet_id,
            source_updated_at=source_updated_at,
        )

    async def _load_and_refresh_virtual_account(
        self,
        user: CurrentUser,
        virtual_account_id: UUID,
        *,
        refresh: bool = False,
    ) -> tuple[VirtualAccount, str]:
        """Fetch a virtual account (auto-refreshing pending ones) along with the user's Due ID."""
        _, due_account_id = await require_due_account(user)
        row = await get_user_virtual_account(user.id, virtual_account_id)
        if row is None:
            raise NotFoundError("virtual_account_not_found", "Virtual account not found.")

        if (
            refresh or row.status == VirtualAccountStatus.PENDING or not row.details
        ) and row.due_va_key:
            sync_started_at = datetime.now(UTC)
            virtual_account = await self._due.get_object(
                f"/v1/virtual_accounts/{row.due_va_key}",
                account_id=due_account_id,
            )
            va_ts = parse_iso_datetime(virtual_account.get("updatedAt")) or sync_started_at
            row = await self.upsert_virtual_account(
                user.id, virtual_account, source_updated_at=va_ts
            )
        return row, due_account_id

    # --- Public Virtual Accounts API ---

    async def list_virtual_accounts(
        self,
        user: CurrentUser,
        *,
        sync: bool = False,
    ) -> list[VirtualAccountResponse]:
        """List the user's virtual accounts, optionally syncing from Due."""
        _, due_account_id = await require_due_account(user)

        if sync:
            sync_started_at = datetime.now(UTC)
            for virtual_account in await self._due.paginate_items(
                "/v1/virtual_accounts/list", account_id=due_account_id
            ):
                if virtual_account.get("key"):
                    va_ts = parse_iso_datetime(virtual_account.get("updatedAt")) or sync_started_at
                    await self.upsert_virtual_account(
                        user.id, virtual_account, source_updated_at=va_ts
                    )

        rows = await list_user_virtual_accounts(user.id)
        return [VirtualAccountResponse.model_validate(r) for r in rows]

    async def create_virtual_account(
        self,
        user: CurrentUser,
        payload: CreateVirtualAccountRequest,
    ) -> VirtualAccountResponse:
        """Create (or return existing) static virtual account linked to a wallet."""
        profile, due_account_id = await require_verified_user(user, due=self._due)
        wallet = await self._wallets.get_owned_wallet(user.id, payload.wallet_id)
        if not wallet.due_wallet_id:
            raise ConflictError("wallet_not_linked", "Wallet is not linked to Due.")

        due_wallet_id = wallet.due_wallet_id
        schema_in = payload.schema_in.strip().lower()
        rail_out = payload.rail_out or self._settings.default_settlement_rail
        currency_in = payload.currency_in.strip().upper()
        currency_out = (
            (payload.currency_out or self._settings.default_settlement_currency).strip().upper()
        )
        bank_rail = get_bank_rail(schema_in)

        existing_va = await get_active_virtual_account(
            user.id,
            wallet_id=wallet.id,
            schema_in=schema_in,
            currency_in=currency_in,
            rail_out=rail_out,
            currency_out=currency_out,
        )
        if existing_va is not None:
            return VirtualAccountResponse.model_validate(existing_va)

        await self._ensure_va_prerequisites(
            user,
            profile,
            due_account_id,
            bank_rail,
            schema_in,
            currency_in,
        )

        fee_bps = await get_user_fee(user.id, self._settings)
        body = bank_rail.build_va_payload(
            user.id,
            due_wallet_id,
            payload,
            rail_out=rail_out,
            currency_in=currency_in,
            currency_out=currency_out,
            settings=self._settings,
            fee_bps=fee_bps,
        )
        virtual_account = await self._due.post_or_recover(
            "/v1/virtual_accounts",
            json_body=body,
            conflict_codes=(DueErrorCode.VIRTUAL_ACCOUNT_ALREADY_EXISTS,),
            recover=lambda: self._recover_existing_va(
                due_account_id,
                due_wallet_id=due_wallet_id,
                schema_in=schema_in,
                currency_in=currency_in,
                rail_out=rail_out,
                currency_out=currency_out,
            ),
            account_id=due_account_id,
        )
        saved = await self._upsert_virtual_account(user.id, virtual_account, wallet_id=wallet.id)
        return VirtualAccountResponse.model_validate(saved)

    async def get_virtual_account(
        self,
        user: CurrentUser,
        virtual_account_id: UUID,
        *,
        refresh: bool = False,
    ) -> VirtualAccountResponse:
        """Fetch a virtual account by ID, refreshing from Due when pending or requested."""
        row, _ = await self._load_and_refresh_virtual_account(
            user, virtual_account_id, refresh=refresh
        )
        return VirtualAccountResponse.model_validate(row)

    async def list_micro_deposits(
        self,
        user: CurrentUser,
        virtual_account_id: UUID,
    ) -> JsonValue:
        """Fetch micro-deposit verification transactions for a virtual account."""
        row, due_account_id = await self._load_and_refresh_virtual_account(
            user, virtual_account_id, refresh=False
        )
        if not row.due_va_id:
            return {"items": []}
        return await self._due.get(
            "/v1/transactions",
            params={"virtualAccountId": row.due_va_id},
            account_id=due_account_id,
        )


def get_virtual_account_service() -> VirtualAccountService:
    """FastAPI dependency provider for VirtualAccountService."""
    return VirtualAccountService()
