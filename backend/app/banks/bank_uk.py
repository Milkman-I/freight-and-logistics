from typing import Any

from app.banks.base import BaseBankRail, DisplayMeta, RecipientFieldSpec


class BankUKRail(BaseBankRail):
    """GBP Faster Payments Rail."""

    schema = "bank_uk"
    currencies = ("GBP",)
    default_sandbox_rail = "fp"
    async_provisioning = False
    first_party_only = True
    known_endorsements = ("gbp_bank_v1",)
    routing_keys = ("sortCode",)
    account_keys = ("accountNumber",)
    iban_keys = ()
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
        normalized = self._init_normalized_recipient(details)
        normalized["accountNumber"] = account
        if details.get("sortCode") is not None:
            normalized["sortCode"] = (
                self._require_str(details, "sortCode", "Sort Code")
                .replace("-", "")
                .replace(" ", "")
            )
        return normalized
