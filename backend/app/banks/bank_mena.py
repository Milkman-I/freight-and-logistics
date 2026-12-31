from typing import Any

from app.banks.base import BankEligibility, BaseBankRail, DisplayMeta, RecipientFieldSpec
from app.core.enums import AccountType


class BankMenaRail(BaseBankRail):
    """AED UAE Local Transfer Rail (mena_local)."""

    schema = "bank_mena"
    currencies = ("AED",)
    default_sandbox_rail = None
    async_provisioning = True
    first_party_only = False
    needs_beneficiary_address = True
    known_endorsements = ("aed_bank_v1",)
    routing_keys = ("swiftCode",)
    account_keys = ("accountNumber",)
    compliance_notes = (
        "Requires aed_bank_v1 endorsement.",
        "UAE-resident individuals & UAE mainland companies are ineligible.",
        (
            "UAE free-zone entities (FZE, FZCO, FZ LLC, DIFC, ADGM) "
            "require LICENSE + aeBusinessTradeLicenseV1."
        ),
        "Virtual accounts provision asynchronously.",
    )
    display_meta = DisplayMeta(
        symbol="د.إ",
        short_title="UAE Account",
        title="UAE Account (AED)",
        rail_label="UAE Local",
        subtitle="UAE local AED bank rail",
        rails=("UAE Local",),
    )

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        """Return recipient field specs for UAE / MENA (AED) bank transfers."""
        return [
            RecipientFieldSpec(
                "IBAN",
                "IBAN",
                required=True,
                placeholder="AE07 ...",
                strip_chars=" ",
                uppercase=True,
                pattern=r"^AE\d{21}$",
                pattern_error="UAE IBAN must start with AE followed by 21 digits.",
            ),
            RecipientFieldSpec(
                "beneficiaryAddress", "Beneficiary Address", required=True, kind="address"
            ),
        ]

    def check_eligibility(self, profile: dict[str, Any]) -> BankEligibility:
        """Check AED rail eligibility rules against the user's profile."""
        country = str(profile.get("country") or "").upper()
        account_type = str(profile.get("account_type") or "").lower()
        if country == "AE" and account_type == AccountType.INDIVIDUAL:
            return BankEligibility(
                eligible=False,
                reason="UAE-resident individuals are ineligible for AED virtual accounts.",
                requirements=self.compliance_notes,
            )
        return BankEligibility(eligible=True, requirements=self.compliance_notes)
