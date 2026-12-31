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
        subtitle="Australian BSB & NPP rail",
        rails=("AUD Local",),
    )

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        """Return recipient field specs for Australian (AUD) bank transfers."""
        return [
            RecipientFieldSpec(
                "bsbCode",
                "BSB Code",
                required=True,
                placeholder="6-digit BSB",
                strip_chars=" -",
                pattern=r"^\d{6}$",
                pattern_error="BSB Code must be 6 digits.",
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
