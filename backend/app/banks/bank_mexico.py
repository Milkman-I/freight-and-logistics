from typing import Any

from app.banks.base import (
    BaseBankRail,
    DepositField,
    DisplayMeta,
    RecipientFieldSpec,
)


class BankMexicoRail(BaseBankRail):
    """MXN SPEI CLABE Rail."""

    schema = "bank_mexico"
    currencies = ("MXN",)
    default_sandbox_rail = "spei"
    async_provisioning = False
    first_party_only = False
    known_endorsements = ()
    compliance_notes = (
        "No additional endorsement required beyond base KYC.",
        "Supports 1st-party and 3rd-party SPEI CLABE transfers.",
    )
    display_meta = DisplayMeta(
        symbol="MX$",
        short_title="Mexico",
        title="Mexico Account (MXN)",
        rail_label="SPEI",
        subtitle="SPEI CLABE · settles to Base USDC",
        rails=("SPEI",),
    )

    def extract_va_details(self, virtual_account: dict[str, Any]) -> dict[str, Any]:
        raw_details = virtual_account.get("details")
        details = raw_details if isinstance(raw_details, dict) else {}
        return {
            "routing_number": None,
            "account_number": details.get("clabe"),
            "iban": None,
            "bank_name": details.get("bankName"),
        }

    def format_deposit_fields(self, details: dict[str, Any] | None) -> list[DepositField]:
        if not isinstance(details, dict):
            return []
        fields: list[DepositField] = []
        for key, label, mask in (
            ("bankName", "Bank Name", False),
            ("beneficiaryName", "Beneficiary Name", False),
            ("clabe", "SPEI CLABE", True),
        ):
            val = details.get(key)
            if isinstance(val, str) and val.strip():
                fields.append(DepositField(key=key, label=label, value=val.strip(), mask=mask))
        return fields

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        return [
            RecipientFieldSpec(
                "clabe", "SPEI CLABE (18 digits)", required=True, placeholder="18-digit CLABE"
            ),
            RecipientFieldSpec(
                "beneficiaryName", "Beneficiary Name", required=True, placeholder="Full legal name"
            ),
        ]

    def validate_and_normalize_recipient(self, details: dict[str, Any]) -> dict[str, Any]:
        raw_clabe = details.get("clabe") or details.get("accountNumber")
        if not str(raw_clabe or "").strip():
            self._require_str(details, "clabe", "SPEI CLABE")
        normalized = dict(details)
        normalized["schema"] = self.schema
        if details.get("clabe") is not None:
            normalized["clabe"] = str(details["clabe"]).replace(" ", "")
        return normalized
