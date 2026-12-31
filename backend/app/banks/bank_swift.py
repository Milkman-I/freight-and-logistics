from app.banks.base import BaseBankRail, DisplayMeta, RecipientFieldSpec


class BankSwiftRail(BaseBankRail):
    """USD International SWIFT Wire Rail."""

    schema = "bank_swift"
    currencies = ("USD",)
    default_sandbox_rail = None
    async_provisioning = True
    first_party_only = False
    needs_beneficiary_address = True
    known_endorsements = ("usd_pr_bank_v1",)
    routing_keys = ("swiftCode",)
    account_keys = ("swiftAccountNumber", "accountNumber")
    compliance_notes = (
        "Requires usd_pr_bank_v1 endorsement.",
        "Supports 1st-party and 3rd-party international SWIFT wires.",
    )
    display_meta = DisplayMeta(
        symbol="$",
        short_title="International SWIFT",
        title="International SWIFT (USD)",
        rail_label="SWIFT",
        subtitle="Global SWIFT wire",
        rails=("SWIFT",),
    )

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        """Return recipient field specs for international SWIFT (USD) transfers."""
        return [
            RecipientFieldSpec(
                "swiftCode",
                "SWIFT / BIC Code",
                required=True,
                placeholder="BOFAUS3N",
                strip_chars=" ",
                uppercase=True,
                pattern=r"^[A-Z]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?$",
                pattern_error="SWIFT / BIC Code must be 8 or 11 characters.",
            ),
            RecipientFieldSpec(
                "swiftAccountNumber",
                "Account Number / IBAN",
                required=True,
                strip_chars=" ",
            ),
            RecipientFieldSpec(
                "currency",
                "Currency",
                required=True,
                placeholder="USD",
                uppercase=True,
                pattern=r"^[A-Z]{3}$",
                pattern_error="Currency must be a 3-letter ISO code.",
                default="USD",
            ),
            RecipientFieldSpec(
                "beneficiaryAddress", "Beneficiary Address", required=True, kind="address"
            ),
        ]
