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
        subtitle="UK Faster Payments rail",
        rails=("Faster Payments",),
    )

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        """Return recipient field specs for UK Faster Payments (GBP) transfers."""
        return [
            RecipientFieldSpec(
                "sortCode",
                "Sort Code",
                required=True,
                placeholder="6-digit sort code",
                strip_chars=" -",
                pattern=r"^\d{6}$",
                pattern_error="Sort Code must be 6 digits.",
            ),
            RecipientFieldSpec(
                "accountNumber",
                "Account Number",
                required=True,
                placeholder="8-digit account number",
                strip_chars=" ",
                pattern=r"^\d{8}$",
                pattern_error="UK Account Number must be 8 digits.",
            ),
        ]
