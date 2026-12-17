from typing import Any

from app.banks.base import BaseBankRail, DisplayMeta, RecipientFieldSpec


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

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        return [
            RecipientFieldSpec("name", "Beneficiary Name", required=True),
            RecipientFieldSpec("key", "Bre-B Key", required=True),
        ]

    def validate_and_normalize_recipient(self, details: dict[str, Any]) -> dict[str, Any]:
        key = self._require_str(details, "key", "Bre-B Key")
        normalized = self._init_normalized_recipient(details)
        normalized["key"] = key
        return normalized
