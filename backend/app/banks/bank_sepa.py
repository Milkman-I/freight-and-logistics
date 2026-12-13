from typing import Any

from app.banks.base import (
    BaseBankRail,
    DepositField,
    DisplayMeta,
    RecipientFieldSpec,
)


class BankSEPARail(BaseBankRail):
    """EUR SEPA & SEPA Instant Rail."""

    schema = "bank_sepa"
    currencies = ("EUR",)
    default_sandbox_rail = "sepa"
    async_provisioning = False
    first_party_only = False
    known_endorsements = ("eur_va_named_v1",)
    compliance_notes = (
        "Optional eur_va_named_v1 endorsement unlocks named EUR IBANs (otherwise Due-named).",
        "Supports 1st-party and 3rd-party SEPA & SEPA Instant pay-ins.",
    )
    display_meta = DisplayMeta(
        symbol="€",
        short_title="European IBAN",
        title="European IBAN (EUR)",
        rail_label="SEPA Instant",
        subtitle="SEPA & SEPA Instant · settles to Base EURC",
        rails=("SEPA",),
    )

    def extract_va_details(self, virtual_account: dict[str, Any]) -> dict[str, Any]:
        raw_details = virtual_account.get("details")
        details = raw_details if isinstance(raw_details, dict) else {}
        return {
            "routing_number": details.get("swiftCode"),
            "account_number": details.get("accountNumber"),
            "iban": details.get("IBAN") or details.get("iban"),
            "bank_name": details.get("bankName"),
        }

    def format_deposit_fields(self, details: dict[str, Any] | None) -> list[DepositField]:
        if not isinstance(details, dict):
            return []
        fields: list[DepositField] = []
        for key, label, mask in (
            ("bankName", "Bank Name", False),
            ("accountName", "Account Name", False),
            ("companyName", "Company Name", False),
            ("IBAN", "IBAN", True),
            ("iban", "IBAN", True),
            ("swiftCode", "SWIFT / BIC", False),
        ):
            val = details.get(key)
            if isinstance(val, str) and val.strip():
                fields.append(DepositField(key=key, label=label, value=val.strip(), mask=mask))
        return fields

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        return [
            RecipientFieldSpec("IBAN", "IBAN", required=True, placeholder="DE89 3704 ..."),
        ]

    def validate_and_normalize_recipient(self, details: dict[str, Any]) -> dict[str, Any]:
        raw_iban = details.get("IBAN") or details.get("iban")
        if not str(raw_iban or "").strip():
            self._require_str(details, "IBAN", "IBAN")
        normalized = dict(details)
        normalized["schema"] = self.schema
        normalized["IBAN"] = str(raw_iban).replace(" ", "").upper()
        normalized.pop("iban", None)
        return normalized
