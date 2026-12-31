from app.banks.base import BaseBankRail, DisplayMeta, RecipientFieldSpec


class BankMexicoRail(BaseBankRail):
    """MXN SPEI CLABE Rail."""

    schema = "bank_mexico"
    currencies = ("MXN",)
    default_sandbox_rail = "spei"
    async_provisioning = False
    first_party_only = False
    known_endorsements = ()
    routing_keys = ()
    account_keys = ("clabe",)
    iban_keys = ()
    compliance_notes = (
        "No additional endorsement required beyond base KYC.",
        "Supports 1st-party and 3rd-party SPEI CLABE transfers.",
    )
    display_meta = DisplayMeta(
        symbol="MX$",
        short_title="Mexico",
        title="Mexico Account (MXN)",
        rail_label="SPEI",
        subtitle="Mexican SPEI CLABE rail",
        rails=("SPEI",),
    )

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        """Return recipient field specs for Mexican SPEI (MXN) transfers."""
        return [
            RecipientFieldSpec(
                "clabe",
                "SPEI CLABE (18 digits)",
                required=True,
                placeholder="18-digit CLABE",
                strip_chars=" ",
                pattern=r"^\d{18}$",
                pattern_error="SPEI CLABE must be 18 digits.",
            ),
            RecipientFieldSpec(
                "beneficiaryName", "Beneficiary Name", required=True, placeholder="Full legal name"
            ),
        ]
