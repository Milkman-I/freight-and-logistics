from app.banks.base import BaseBankRail, DisplayMeta, RecipientFieldSpec


class BankAfricaRail(BaseBankRail):
    """NGN / Africa Local Bank Rail (NIP / Nuban)."""

    schema = "bank_africa"
    currencies = ("NGN",)
    default_sandbox_rail = None
    async_provisioning = False
    first_party_only = False
    requires_institution_lookup = True
    known_endorsements = ()
    routing_keys = ("bankCode",)
    account_keys = ("accountNumber",)
    iban_keys = ()
    compliance_notes = (
        "No additional endorsement required beyond base KYC.",
        "Requires bank/institution lookup via /api/meta/institutions/{country}/bank_africa.",
    )
    display_meta = DisplayMeta(
        symbol="₦",
        short_title="Nigeria",
        title="Nigeria Account (NGN)",
        rail_label="NGN Local",
        subtitle="Nigerian local NGN rail",
        rails=("NGN Local",),
    )

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        """Return recipient field specs for Nigerian (NGN) bank transfers."""
        return [
            RecipientFieldSpec("financialInstitutionId", "Bank / Institution", required=True),
            RecipientFieldSpec("accountNumber", "Account Number", required=True, strip_chars=" "),
            RecipientFieldSpec("accountName", "Account Holder Name", required=True),
        ]
