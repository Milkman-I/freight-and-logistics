from typing import Any

from app.banks.base import (
    BaseBankRail,
    DepositField,
    DisplayMeta,
    RecipientFieldSpec,
)


class BankCoBrebRail(BaseBankRail):
    """COP Bre-B Local Rail."""

    schema = "bank_co_breb"
    currencies = ("COP",)
    default_sandbox_rail = None
    async_provisioning = True
    first_party_only = False
    requires_institution_lookup = True
    known_endorsements = ()
    compliance_notes = (
        "Virtual accounts provision asynchronously; check GET /v1/channels for COP availability.",
        "Institution IDs can be discovered via /api/meta/institutions/CO/bank_co_breb.",
    )
    display_meta = DisplayMeta(
        symbol="COL$",
        short_title="Colombia",
        title="Colombia Account (COP)",
        rail_label="Bre-B",
        subtitle="Bre-B local rail · settles to Base USDC",
        rails=("Bre-B",),
    )

    def format_deposit_fields(self, details: dict[str, Any] | None) -> list[DepositField]:
        if not isinstance(details, dict):
            return []
        fields: list[DepositField] = []
        for key, label, mask in (
            ("bankName", "Bank Name", False),
            ("beneficiaryName", "Beneficiary Name", False),
            ("brebKey", "Bre-B Key", True),
            ("accountNumber", "Account Number", True),
        ):
            val = details.get(key)
            if isinstance(val, str) and val.strip():
                fields.append(DepositField(key=key, label=label, value=val.strip(), mask=mask))
        return fields

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        return [
            RecipientFieldSpec("accountNumber", "Account Number / Bre-B Key", required=True),
            RecipientFieldSpec("bankCode", "Bank / Institution Code", required=False),
        ]

    def validate_and_normalize_recipient(self, details: dict[str, Any]) -> dict[str, Any]:
        account = self._require_str(details, "accountNumber", "Account Number")
        normalized = dict(details)
        normalized["schema"] = self.schema
        normalized["accountNumber"] = account
        return normalized
