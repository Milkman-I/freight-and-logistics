from dataclasses import dataclass
from typing import Any

from app.config import Settings
from app.core.errors import DueAPIError
from app.schemas.virtual_accounts import CreateVirtualAccountRequest


@dataclass(frozen=True)
class DisplayMeta:
    """UI-facing display metadata for a bank rail."""

    symbol: str
    short_title: str
    title: str
    rail_label: str
    subtitle: str
    rails: tuple[str, ...]


@dataclass(frozen=True)
class DepositField:
    """Normalized deposit instruction field for virtual account display."""

    key: str
    label: str
    value: str
    copyable: bool = True
    mask: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "value": self.value,
            "copyable": self.copyable,
            "mask": self.mask,
        }


@dataclass(frozen=True)
class RecipientFieldSpec:
    """Declarative input field specification for creating a payout recipient."""

    name: str
    label: str
    required: bool = True
    placeholder: str = ""
    kind: str = "text"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "label": self.label,
            "required": self.required,
            "placeholder": self.placeholder,
            "kind": self.kind,
        }


@dataclass(frozen=True)
class BankEligibility:
    """Pre-check result for whether an account can use a bank rail."""

    eligible: bool
    reason: str | None = None
    requirements: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "eligible": self.eligible,
            "reason": self.reason,
            "requirements": list(self.requirements),
        }


@dataclass(frozen=True)
class BankReadiness:
    """Resolved endorsement, RFI, and readiness state for a bank rail."""

    schema: str
    status: str  # "ready" | "endorsement_required" | "rfi_action_required" | "pending_review" | "rejected"
    required_endorsements: tuple[str, ...]
    missing_endorsements: tuple[str, ...]
    pending_endorsements: tuple[str, ...]
    rejected_endorsements: tuple[str, ...]
    open_rfi_ids: tuple[str, ...] = ()
    open_submission_ids: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "status": self.status,
            "required_endorsements": list(self.required_endorsements),
            "missing_endorsements": list(self.missing_endorsements),
            "pending_endorsements": list(self.pending_endorsements),
            "rejected_endorsements": list(self.rejected_endorsements),
            "open_rfi_ids": list(self.open_rfi_ids),
            "open_submission_ids": list(self.open_submission_ids),
            "notes": list(self.notes),
        }


_PENDING_STATUSES = {"requested", "processing", "awaiting_approval", "on_review", "under_review"}
_FAILED_STATUSES = {"rejected", "processing_error", "failed", "unavailable"}


class BaseBankRail:
    """Base contract for a Due Network bank/payment rail schema."""

    schema: str = ""
    aliases: tuple[str, ...] = ()
    currencies: tuple[str, ...] = ()
    default_sandbox_rail: str | None = None
    async_provisioning: bool = False
    first_party_only: bool = False
    requires_institution_lookup: bool = False
    needs_beneficiary_address: bool = False
    known_endorsements: tuple[str, ...] = ()
    compliance_notes: tuple[str, ...] = ()
    display_meta: DisplayMeta = DisplayMeta(
        symbol="$",
        short_title="Bank Account",
        title="Bank Account",
        rail_label="BANK",
        subtitle="Local bank rail",
        rails=("BANK",),
    )

    def extract_va_details(self, virtual_account: dict[str, Any]) -> dict[str, Any]:
        """Extract normalized virtual_accounts columns from Due's virtual account payload."""
        raw_details = virtual_account.get("details")
        details = raw_details if isinstance(raw_details, dict) else {}
        return {
            "routing_number": details.get("routingNumber")
            or details.get("sortCode")
            or details.get("bsb"),
            "account_number": details.get("accountNumber") or details.get("clabe"),
            "iban": details.get("IBAN") or details.get("iban"),
            "bank_name": details.get("bankName"),
        }

    def format_deposit_fields(self, details: dict[str, Any] | None) -> list[DepositField]:
        """Return structured deposit instructions for rendering to the end user."""
        if not isinstance(details, dict):
            return []
        fields: list[DepositField] = []
        for key, label, mask in (
            ("bankName", "Bank Name", False),
            ("accountName", "Account Name", False),
            ("companyName", "Company Name", False),
            ("beneficiaryName", "Beneficiary Name", False),
            ("IBAN", "IBAN", True),
            ("iban", "IBAN", True),
            ("swiftCode", "SWIFT / BIC", False),
            ("routingNumber", "Routing Number", True),
            ("accountNumber", "Account Number", True),
        ):
            val = details.get(key)
            if isinstance(val, str) and val.strip():
                fields.append(DepositField(key=key, label=label, value=val.strip(), mask=mask))
        return fields

    def build_va_payload(
        self,
        user_id: str,
        due_wallet_id: str,
        payload: CreateVirtualAccountRequest,
        *,
        rail_out: str,
        currency_in: str,
        currency_out: str,
        settings: Settings,
        fee_bps: int | None = None,
        fee_amount: float | None = None,
    ) -> dict[str, Any]:
        """Build the Due POST /v1/virtual_accounts request payload."""
        reference = (
            payload.reference
            or f"fl-{user_id[:8]}-{due_wallet_id[-6:]}-{payload.schema_in}-{currency_in.lower()}-{rail_out}"
        )
        eff_bps = settings.default_app_fee_bps if fee_bps is None else fee_bps
        eff_amt = settings.default_app_fee_amount if fee_amount is None else fee_amount
        body: dict[str, Any] = {
            "destination": due_wallet_id,
            "schemaIn": payload.schema_in,
            "currencyIn": currency_in,
            "railOut": rail_out,
            "currencyOut": currency_out,
            "reference": reference,
        }
        if eff_bps != 0:
            body["applicationFeeBps"] = eff_bps
        if eff_amt != 0:
            body["applicationFeeAmount"] = str(eff_amt)
        if payload.destination_purpose_code:
            body["destinationPurposeCode"] = payload.destination_purpose_code
        if payload.destination_memo:
            body["destinationMemo"] = payload.destination_memo
        return body

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        """Return declarative form fields required for outbound recipients."""
        return [
            RecipientFieldSpec("accountNumber", "Account Number", required=True),
        ]

    def validate_and_normalize_recipient(self, details: dict[str, Any]) -> dict[str, Any]:
        """Validate and normalize recipient details before sending to Due."""
        normalized = dict(details)
        normalized.setdefault("schema", self.schema)
        return normalized

    @staticmethod
    def _require_str(details: dict[str, Any], key: str, label: str) -> str:
        val = str(details.get(key) or "").strip()
        if not val:
            raise DueAPIError(
                422,
                "validation_error",
                f"{label} is required for this bank rail.",
                fields={key: "required"},
            )
        return val

    @staticmethod
    def _require_beneficiary_address(details: dict[str, Any]) -> None:
        addr = details.get("beneficiaryAddress")
        if not isinstance(addr, dict):
            raise DueAPIError(
                422,
                "validation_error",
                "Beneficiary address is required for this bank rail.",
                fields={"beneficiaryAddress": "required"},
            )
        for field_name in ("street_line_1", "city", "state", "postal_code", "country"):
            if not str(addr.get(field_name) or "").strip():
                raise DueAPIError(
                    422,
                    "validation_error",
                    f"Beneficiary address '{field_name}' is required.",
                    fields={f"beneficiaryAddress.{field_name}": "required"},
                )

    def check_eligibility(self, profile: dict[str, Any]) -> BankEligibility:
        """Check rail-specific eligibility rules against the user's profile."""
        return BankEligibility(eligible=True, requirements=self.compliance_notes)

    def resolve_rfi_and_readiness(
        self,
        endorsements: list[dict[str, Any]],
        tasks: list[dict[str, Any]] | None = None,
        *,
        required_codes: set[str] | None = None,
    ) -> BankReadiness:
        """Compute readiness, missing endorsements, and open RFI/submission IDs for this rail."""
        codes = (
            tuple(sorted(required_codes)) if required_codes is not None else self.known_endorsements
        )
        by_code = {
            str(e.get("code") or ""): str(e.get("status") or "").lower()
            for e in endorsements
            if e.get("code")
        }

        missing: list[str] = []
        pending: list[str] = []
        rejected: list[str] = []
        for code in codes:
            st = by_code.get(code)
            if not st:
                missing.append(code)
            elif st == "approved":
                continue
            elif st in _PENDING_STATUSES:
                pending.append(code)
            elif st in _FAILED_STATUSES:
                rejected.append(code)
            else:
                pending.append(code)

        open_rfis: list[str] = []
        open_subs: list[str] = []
        for task in tasks or []:
            preset = str(task.get("preset_code") or "")
            if codes and preset and preset not in codes:
                continue
            rfi_id = task.get("information_request_id")
            sub_id = task.get("submission_id")
            if rfi_id:
                open_rfis.append(str(rfi_id))
            if sub_id:
                open_subs.append(str(sub_id))

        if rejected:
            status = "rejected"
        elif open_rfis or open_subs:
            status = "rfi_action_required"
        elif missing:
            status = "endorsement_required"
        elif pending:
            status = "pending_review"
        else:
            status = "ready"

        return BankReadiness(
            schema=self.schema,
            status=status,
            required_endorsements=codes,
            missing_endorsements=tuple(missing),
            pending_endorsements=tuple(pending),
            rejected_endorsements=tuple(rejected),
            open_rfi_ids=tuple(open_rfis),
            open_submission_ids=tuple(open_subs),
            notes=self.compliance_notes,
        )

    def to_metadata_dict(self) -> dict[str, Any]:
        """Serialize rail metadata and recipient field specs for API consumers."""
        return {
            "schema": self.schema,
            "aliases": list(self.aliases),
            "currencies": list(self.currencies),
            "async_provisioning": self.async_provisioning,
            "first_party_only": self.first_party_only,
            "requires_institution_lookup": self.requires_institution_lookup,
            "needs_beneficiary_address": self.needs_beneficiary_address,
            "known_endorsements": list(self.known_endorsements),
            "compliance_notes": list(self.compliance_notes),
            "display": {
                "symbol": self.display_meta.symbol,
                "short_title": self.display_meta.short_title,
                "title": self.display_meta.title,
                "rail_label": self.display_meta.rail_label,
                "subtitle": self.display_meta.subtitle,
                "rails": list(self.display_meta.rails),
            },
            "recipient_fields": [f.to_dict() for f in self.recipient_fields()],
        }


class GenericBankRail(BaseBankRail):
    """Fallback rail handler for any Due schema not yet explicitly specialized."""

    def __init__(self, schema: str) -> None:
        self.schema = schema
        label = schema.removeprefix("bank_").replace("_", " ").upper() or "BANK"
        self.display_meta = DisplayMeta(
            symbol="$",
            short_title=f"{label} Account",
            title=f"{label} Bank Account",
            rail_label=label,
            subtitle=f"{label} local bank rail",
            rails=(label,),
        )
