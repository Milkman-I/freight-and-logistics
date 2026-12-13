from typing import Any

from app.banks.base import (
    BaseBankRail,
    DepositField,
    DisplayMeta,
    RecipientFieldSpec,
)


class BankSwiftRail(BaseBankRail):
    """USD International SWIFT Wire Rail."""

    schema = "bank_swift"
    currencies = ("USD",)
    default_sandbox_rail = None
    async_provisioning = True
    first_party_only = False
    needs_beneficiary_address = True
    known_endorsements = ("usd_pr_bank_v1",)
    compliance_notes = (
        "Requires usd_pr_bank_v1 endorsement.",
        "Supports 1st-party and 3rd-party international SWIFT wires.",
    )
    display_meta = DisplayMeta(
        symbol="$",
        short_title="International SWIFT",
        title="International SWIFT (USD)",
        rail_label="SWIFT",
        subtitle="Global SWIFT wire",
        rails=("SWIFT",),
    )

    def extract_va_details(self, virtual_account: dict[str, Any]) -> dict[str, Any]:
        raw_details = virtual_account.get("details")
        details = raw_details if isinstance(raw_details, dict) else {}
        return {
            "routing_number": details.get("swiftCode"),
            "account_number": details.get("swiftAccountNumber") or details.get("accountNumber"),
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
            ("swiftCode", "SWIFT / BIC", False),
            ("swiftAccountNumber", "SWIFT Account Number", True),
            ("accountNumber", "Account Number", True),
            ("IBAN", "IBAN", True),
        ):
            val = details.get(key)
            if isinstance(val, str) and val.strip():
                fields.append(DepositField(key=key, label=label, value=val.strip(), mask=mask))
        return fields

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        return [
            RecipientFieldSpec(
                "swiftCode", "SWIFT / BIC Code", required=True, placeholder="BOFAUS3N"
            ),
            RecipientFieldSpec("swiftAccountNumber", "Account Number / IBAN", required=True),
            RecipientFieldSpec("currency", "Currency", required=True, placeholder="USD"),
            RecipientFieldSpec(
                "beneficiaryAddress", "Beneficiary Address", required=True, kind="address"
            ),
        ]

    def validate_and_normalize_recipient(self, details: dict[str, Any]) -> dict[str, Any]:
        swift_code = self._require_str(details, "swiftCode", "SWIFT / BIC Code").upper()
        acct = details.get("swiftAccountNumber") or details.get("accountNumber")
        if not str(acct or "").strip():
            self._require_str(details, "swiftAccountNumber", "SWIFT Account Number")
        currency = str(details.get("currency") or "USD").strip().upper()
        if "beneficiaryAddress" in details:
            self._require_beneficiary_address(details)
        normalized = dict(details)
        normalized["schema"] = self.schema
        normalized["swiftCode"] = swift_code
        normalized["swiftAccountNumber"] = str(acct).strip()
        normalized["currency"] = currency
        return normalized
