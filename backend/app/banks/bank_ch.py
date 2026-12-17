from typing import Any

from app.banks.base import BaseBankRail, DisplayMeta, RecipientFieldSpec


class BankCHRail(BaseBankRail):
    """CHF Swiss SIC ACH / RTGS Rail."""

    schema = "bank_ch"
    currencies = ("CHF",)
    default_sandbox_rail = None
    async_provisioning = False
    first_party_only = True
    known_endorsements = ("chf_bank_v1",)
    routing_keys = ("swiftCode",)
    account_keys = ("accountNumber",)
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

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        return [
            RecipientFieldSpec("IBAN", "Swiss IBAN", required=True, placeholder="CH93 ..."),
        ]

    def validate_and_normalize_recipient(self, details: dict[str, Any]) -> dict[str, Any]:
        iban = self._require_str(details, "IBAN", "Swiss IBAN").replace(" ", "").upper()
        normalized = self._init_normalized_recipient(details)
        normalized["IBAN"] = iban
        return normalized
