from typing import Any

from app.banks.base import (
    BaseBankRail,
    DepositField,
    DisplayMeta,
    RecipientFieldSpec,
)


class BankUKRail(BaseBankRail):
    """GBP Faster Payments Rail."""

    schema = "bank_uk"
    currencies = ("GBP",)
    default_sandbox_rail = "fp"
    async_provisioning = False
    first_party_only = True
    known_endorsements = ("gbp_bank_v1",)
    compliance_notes = (
        "Requires gbp_bank_v1 endorsement (34-country allowlist).",
        "First-party pay-ins only (sender name must match account holder).",
    )
    display_meta = DisplayMeta(
        symbol="£",
        short_title="UK Account",
        title="UK Account (GBP)",
        rail_label="Faster Payments",
        subtitle="Faster Payments · settles to Base USDC",
        rails=("Faster Payments",),
    )

    def extract_va_details(self, virtual_account: dict[str, Any]) -> dict[str, Any]:
        raw_details = virtual_account.get("details")
        details = raw_details if isinstance(raw_details, dict) else {}
        return {
            "routing_number": details.get("sortCode"),
            "account_number": details.get("accountNumber"),
            "iban": None,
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
            ("sortCode", "Sort Code", True),
            ("accountNumber", "Account Number", True),
        ):
            val = details.get(key)
            if isinstance(val, str) and val.strip():
                fields.append(DepositField(key=key, label=label, value=val.strip(), mask=mask))
        return fields

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        return [
            RecipientFieldSpec(
                "sortCode", "Sort Code", required=True, placeholder="6-digit sort code"
            ),
            RecipientFieldSpec(
                "accountNumber",
                "Account Number",
                required=True,
                placeholder="8-digit account number",
            ),
        ]

    def validate_and_normalize_recipient(self, details: dict[str, Any]) -> dict[str, Any]:
        account = self._require_str(details, "accountNumber", "Account Number").replace(" ", "")
        normalized = dict(details)
        normalized["schema"] = self.schema
        normalized["accountNumber"] = account
        if details.get("sortCode") is not None:
            normalized["sortCode"] = (
                self._require_str(details, "sortCode", "Sort Code")
                .replace("-", "")
                .replace(" ", "")
            )
        return normalized
