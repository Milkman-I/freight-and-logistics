from typing import Any

from app.banks.base import BaseBankRail, DisplayMeta, RecipientFieldSpec


class BankAURail(BaseBankRail):
    """AUD NPP / BSB Local Wire Rail."""

    schema = "bank_au"
    currencies = ("AUD",)
    default_sandbox_rail = None
    async_provisioning = False
    first_party_only = True
    needs_beneficiary_address = True
    known_endorsements = ("aud_bank_v1",)
    routing_keys = ("bsbCode", "bsb")
    account_keys = ("accountNumber",)
    iban_keys = ()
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

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        return [
            RecipientFieldSpec("bsbCode", "BSB Code", required=True, placeholder="6-digit BSB"),
            RecipientFieldSpec(
                "accountNumber", "Account Number", required=True, placeholder="Account number"
            ),
            RecipientFieldSpec(
                "beneficiaryAddress", "Beneficiary Address", required=True, kind="address"
            ),
        ]

    def validate_and_normalize_recipient(self, details: dict[str, Any]) -> dict[str, Any]:
        bsb = self._require_str(details, "bsbCode", "BSB Code").replace("-", "").replace(" ", "")
        account = self._require_str(details, "accountNumber", "Account Number").replace(" ", "")
        normalized = self._init_normalized_recipient(details)
        normalized["bsbCode"] = bsb
        normalized["accountNumber"] = account
        return normalized
