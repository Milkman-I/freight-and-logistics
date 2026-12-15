from typing import Any

from app.banks.base import (
    BaseBankRail,
    DepositField,
    DisplayMeta,
    RecipientFieldSpec,
)


class BankAfricaRail(BaseBankRail):
    """NGN / Africa Local Bank Rail (NIP / Nuban)."""

    schema = "bank_africa"
    aliases = ("bank_ng",)
    currencies = ("NGN",)
    default_sandbox_rail = None
    async_provisioning = False
    first_party_only = False
    requires_institution_lookup = True
    known_endorsements = ()
    compliance_notes = (
        "No additional endorsement required beyond base KYC.",
        "Requires bank/institution lookup via /api/meta/institutions/{country}/bank_africa.",
    )
    display_meta = DisplayMeta(
        symbol="₦",
        short_title="Nigeria",
        title="Nigeria Account (NGN)",
        rail_label="NGN Local",
        subtitle="Local NGN rail · settles to Base USDC",
        rails=("NGN Local",),
    )

    def extract_va_details(self, virtual_account: dict[str, Any]) -> dict[str, Any]:
        raw_details = virtual_account.get("details")
        details = raw_details if isinstance(raw_details, dict) else {}
        return {
            "routing_number": details.get("bankCode"),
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
            ("bankCode", "Bank Code", False),
            ("accountNumber", "Account Number (Nuban)", True),
        ):
            val = details.get(key)
            if isinstance(val, str) and val.strip():
                fields.append(DepositField(key=key, label=label, value=val.strip(), mask=mask))
        return fields

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        return [
            RecipientFieldSpec("financialInstitutionId", "Bank / Institution", required=True),
            RecipientFieldSpec("accountNumber", "Account Number", required=True),
            RecipientFieldSpec("accountName", "Account Holder Name", required=True),
        ]

    def validate_and_normalize_recipient(self, details: dict[str, Any]) -> dict[str, Any]:
        account = self._require_str(details, "accountNumber", "Account Number").replace(" ", "")
        normalized = dict(details)
        normalized["schema"] = str(details.get("schema") or self.schema)
        normalized["accountNumber"] = account
        raw_inst = (
            details.get("financialInstitutionId")
            if details.get("financialInstitutionId") is not None
            else details.get("bankCode")
        )
        if raw_inst is not None:
            inst = str(raw_inst).strip()
            if inst:
                normalized["financialInstitutionId"] = inst
            normalized.pop("bankCode", None)
        return normalized
