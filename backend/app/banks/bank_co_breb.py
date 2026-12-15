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
    requires_institution_lookup = False
    known_endorsements = ()
    compliance_notes = (
        "Virtual accounts provision asynchronously; check GET /v1/channels for COP availability.",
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
            RecipientFieldSpec("name", "Beneficiary Name", required=True),
            RecipientFieldSpec("key", "Bre-B Key", required=True),
        ]

    def validate_and_normalize_recipient(self, details: dict[str, Any]) -> dict[str, Any]:
        raw_key = details.get("key") or details.get("accountNumber")
        if not str(raw_key or "").strip():
            self._require_str(details, "key", "Bre-B Key")
        normalized = dict(details)
        normalized["schema"] = self.schema
        normalized["key"] = str(raw_key).strip()
        normalized.pop("accountNumber", None)
        return normalized
