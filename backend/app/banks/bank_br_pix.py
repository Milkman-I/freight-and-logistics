from app.banks.base import BaseBankRail, DisplayMeta, RecipientFieldSpec


class BankBrPixRail(BaseBankRail):
    """BRL PIX Rail."""

    schema = "bank_br_pix"
    currencies = ("BRL",)
    default_sandbox_rail = "brl_pix"
    async_provisioning = False
    first_party_only = False
    known_endorsements = ("brl_bank_v1",)
    routing_keys = ()
    account_keys = ("pixKey", "accountNumber")
    iban_keys = ()
    compliance_notes = (
        "Requires brl_bank_v1 endorsement (limit 1,200,000 BRL).",
        (
            "Brazil residents require CPF (named VAs, 1st-party only); "
            "non-BR residents get Due-named details (1st/3rd party)."
        ),
        (
            "Businesses require INCORPORATION_CERT, TAX_ID_NUMBER (CNPJ/NIPC), "
            "kybQuestionnaireBrV1, and UBO checks."
        ),
    )
    display_meta = DisplayMeta(
        symbol="R$",
        short_title="Brazil PIX",
        title="Brazil PIX (BRL)",
        rail_label="PIX",
        subtitle="Brazilian instant PIX rail",
        rails=("PIX",),
    )

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        """Return recipient field specs for Brazilian PIX (BRL) transfers."""
        return [
            RecipientFieldSpec(
                "pixKey",
                "PIX Key (CPF / email / phone / EVP)",
                required=True,
                placeholder="PIX key",
            ),
        ]
