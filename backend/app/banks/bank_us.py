from typing import Any

from app.banks.base import BankEligibility, BaseBankRail, DisplayMeta, RecipientFieldSpec


class BankUSRail(BaseBankRail):
    """USD Virtual Account & Payout Rail (ACH, FedWire, RTP)."""

    schema = "bank_us"
    currencies = ("USD",)
    default_sandbox_rail = "ach"
    async_provisioning = True
    first_party_only = False
    needs_beneficiary_address = True
    known_endorsements = ("usd_pr_bank_v1",)
    routing_keys = (
        "routingNumber",
        "routingNumberACH",
        "routingNumberWire",
        "routingNumberRTP",
    )
    account_keys = ("accountNumber",)
    iban_keys = ()
    compliance_notes = (
        "Requires usd_pr_bank_v1 endorsement (up to 5,000,000 USD).",
        "Virtual accounts provision asynchronously and may start pending.",
        "Unavailable to accounts in Pakistan (PK).",
    )
    display_meta = DisplayMeta(
        symbol="$",
        short_title="US Checking",
        title="US Checking (USD)",
        rail_label="ACH · Wire",
        subtitle="ACH & FedWire domestic rail",
        rails=("ACH", "Wire"),
    )

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        """Return recipient field specs for US ACH / Wire (USD) transfers."""
        return [
            RecipientFieldSpec(
                "routingNumber",
                "ABA Routing Number",
                required=True,
                placeholder="9-digit routing",
                strip_chars=" -",
                pattern=r"^\d{9}$",
                pattern_error="ABA Routing Number must be 9 digits.",
            ),
            RecipientFieldSpec(
                "accountNumber",
                "Account Number",
                required=True,
                placeholder="Account number",
                strip_chars=" ",
            ),
            RecipientFieldSpec(
                "beneficiaryAddress", "Beneficiary Address", required=True, kind="address"
            ),
        ]

    def check_eligibility(self, profile: dict[str, Any]) -> BankEligibility:
        """Check US rail eligibility rules against the user's profile."""
        country = str(profile.get("country") or "").upper()
        if country == "PK":
            return BankEligibility(
                eligible=False,
                reason="USD virtual accounts are unavailable for accounts in Pakistan (PK).",
                requirements=self.compliance_notes,
            )
        return BankEligibility(eligible=True, requirements=self.compliance_notes)
