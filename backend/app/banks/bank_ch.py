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
        subtitle="Swiss SIC domestic rail",
        rails=("SIC",),
    )

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        """Return recipient field specs for Swiss (CHF) bank transfers."""
        return [
            RecipientFieldSpec(
                "IBAN",
                "Swiss IBAN",
                required=True,
                placeholder="CH93 ...",
                strip_chars=" ",
                uppercase=True,
                pattern=r"^CH\d{2}[A-Z0-9]{17}$",
                pattern_error="Swiss IBAN must start with CH and be 21 characters.",
            ),
        ]
