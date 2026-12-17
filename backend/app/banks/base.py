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


class BaseBankRail:
    """Base contract for a Due Network bank/payment rail schema."""

    schema: str = ""
    currencies: tuple[str, ...] = ()
    default_sandbox_rail: str | None = None
    async_provisioning: bool = False
    first_party_only: bool = False
    requires_institution_lookup: bool = False
    needs_beneficiary_address: bool = False
    known_endorsements: tuple[str, ...] = ()
    compliance_notes: tuple[str, ...] = ()
    routing_keys: tuple[str, ...] = ("routingNumber", "sortCode", "bsb")
    account_keys: tuple[str, ...] = ("accountNumber", "clabe")
    iban_keys: tuple[str, ...] = ("IBAN", "iban")
    display_meta: DisplayMeta = DisplayMeta(
        symbol="$",
        short_title="Bank Account",
        title="Bank Account",
        rail_label="BANK",
        subtitle="Local bank rail",
        rails=("BANK",),
    )

    @staticmethod
    def _first_detail(details: dict[str, Any], keys: tuple[str, ...]) -> Any:
        for key in keys:
            val = details.get(key)
            if val:
                return val
        return None

    def extract_va_details(self, virtual_account: dict[str, Any]) -> dict[str, Any]:
        """Extract normalized virtual_accounts columns from Due's virtual account payload."""
        raw_details = virtual_account.get("details")
        details = raw_details if isinstance(raw_details, dict) else {}
        return {
            "routing_number": self._first_detail(details, self.routing_keys),
            "account_number": self._first_detail(details, self.account_keys),
            "iban": self._first_detail(details, self.iban_keys),
            "bank_name": details.get("bankName"),
        }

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

    def _init_normalized_recipient(self, details: dict[str, Any]) -> dict[str, Any]:
        if self.needs_beneficiary_address and "beneficiaryAddress" in details:
            self._require_beneficiary_address(details)
        normalized = dict(details)
        normalized["schema"] = self.schema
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

    def to_metadata_dict(self) -> dict[str, Any]:
        """Serialize rail metadata and recipient field specs for API consumers."""
        return {
            "schema": self.schema,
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
