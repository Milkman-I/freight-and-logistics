from typing import Any

from app.banks.base import (
    BaseBankRail,
    DepositField,
    DisplayMeta,
    RecipientFieldSpec,
)


class BankAURail(BaseBankRail):
    """AUD NPP / BSB Local Wire Rail."""

    schema = "bank_au"
    currencies = ("AUD",)
    default_sandbox_rail = None
    async_provisioning = False
    first_party_only = True
    known_endorsements = ("aud_bank_v1",)
    compliance_notes = (
        "Requires aud_bank_v1 endorsement (34-country allowlist).",
        "First-party pay-ins only (Due-named virtual accounts).",
    )
    display_meta = DisplayMeta(
        symbol="A$",
        short_title="Australia",
        title="Australian Account (AUD)",
        rail_label="BSB · NPP",
        subtitle="BSB & NPP · settles to Base USDC",
        rails=("AUD Local",),
    )

    def extract_va_details(self, virtual_account: dict[str, Any]) -> dict[str, Any]:
        raw_details = virtual_account.get("details")
        details = raw_details if isinstance(raw_details, dict) else {}
        return {
            "routing_number": details.get("bsb"),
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
            ("bsb", "BSB", True),
            ("accountNumber", "Account Number", True),
        ):
            val = details.get(key)
            if isinstance(val, str) and val.strip():
                fields.append(DepositField(key=key, label=label, value=val.strip(), mask=mask))
        return fields

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        return [
            RecipientFieldSpec("bsb", "BSB", required=True, placeholder="6-digit BSB"),
            RecipientFieldSpec(
                "accountNumber", "Account Number", required=True, placeholder="Account number"
            ),
        ]

    def validate_and_normalize_recipient(self, details: dict[str, Any]) -> dict[str, Any]:
        account = self._require_str(details, "accountNumber", "Account Number").replace(" ", "")
        normalized = dict(details)
        normalized["schema"] = self.schema
        normalized["accountNumber"] = account
        if details.get("bsb") is not None:
            normalized["bsb"] = (
                self._require_str(details, "bsb", "BSB").replace("-", "").replace(" ", "")
            )
        return normalized
