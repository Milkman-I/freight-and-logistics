from app.banks.base import BaseBankRail, DisplayMeta, RecipientFieldSpec


class BankSEPARail(BaseBankRail):
    """EUR SEPA & SEPA Instant Rail."""

    schema = "bank_sepa"
    currencies = ("EUR",)
    default_sandbox_rail = "sepa"
    async_provisioning = False
    first_party_only = False
    known_endorsements = ("eur_va_named_v1",)
    routing_keys = ("swiftCode",)
    account_keys = ("accountNumber",)
    compliance_notes = (
        "Optional eur_va_named_v1 endorsement unlocks named EUR IBANs (otherwise Due-named).",
        "Supports 1st-party and 3rd-party SEPA & SEPA Instant pay-ins.",
    )
    display_meta = DisplayMeta(
        symbol="€",
        short_title="European IBAN",
        title="European IBAN (EUR)",
        rail_label="SEPA Instant",
        subtitle="SEPA & SEPA Instant euro rail",
        rails=("SEPA",),
    )

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        """Return recipient field specs for European SEPA (EUR) bank transfers."""
        return [
            RecipientFieldSpec(
                "IBAN",
                "IBAN",
                required=True,
                placeholder="DE89 3704 ...",
                strip_chars=" ",
                uppercase=True,
                pattern=r"^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$",
                pattern_error="IBAN format is invalid.",
            ),
        ]
