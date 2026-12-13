from typing import Any

from app.banks.base import (
    BaseBankRail,
    DepositField,
    DisplayMeta,
    RecipientFieldSpec,
)


class BankCHRail(BaseBankRail):
    """CHF Swiss SIC ACH / RTGS Rail."""

    schema = "bank_ch"
    currencies = ("CHF",)
    default_sandbox_rail = None
    async_provisioning = False
    first_party_only = True
    known_endorsements = ("chf_bank_v1",)
    compliance_notes = (
        "Requires chf_bank_v1 endorsement.",
        "First-party pay-ins only (Due-named virtual accounts).",
    )
    display_meta = DisplayMeta(
        symbol="CHF",
        short_title="Switzerland",
        title="Swiss Account (CHF)",
        rail_label="SIC · ACH",
        subtitle="Swiss SIC · settles to Base USDC",
        rails=("SIC",),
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
            RecipientFieldSpec("IBAN", "Swiss IBAN", required=True, placeholder="CH93 ..."),
        ]

    def validate_and_normalize_recipient(self, details: dict[str, Any]) -> dict[str, Any]:
        raw_iban = details.get("IBAN") or details.get("iban")
        raw_acct = details.get("accountNumber")
        if not str(raw_iban or raw_acct or "").strip():
            self._require_str(details, "IBAN", "Swiss IBAN")
        normalized = dict(details)
        normalized["schema"] = self.schema
        if raw_iban is not None:
            normalized["IBAN"] = str(raw_iban).replace(" ", "").upper()
            normalized.pop("iban", None)
        return normalized
