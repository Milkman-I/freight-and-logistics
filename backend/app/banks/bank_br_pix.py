from typing import Any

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
        "Brazil residents require CPF (named VAs, 1st-party only); non-BR residents get Due-named details (1st/3rd party).",
        "Businesses require INCORPORATION_CERT, TAX_ID_NUMBER (CNPJ/NIPC), kybQuestionnaireBrV1, and UBO checks.",
    )
    display_meta = DisplayMeta(
        symbol="R$",
        short_title="Brazil PIX",
        title="Brazil PIX (BRL)",
        rail_label="PIX",
        subtitle="Instant PIX key · settles to Base USDC",
        rails=("PIX",),
    )

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        return [
            RecipientFieldSpec(
                "pixKey",
                "PIX Key (CPF / email / phone / EVP)",
                required=True,
                placeholder="PIX key",
            ),
        ]

    def validate_and_normalize_recipient(self, details: dict[str, Any]) -> dict[str, Any]:
        pix_key = self._require_str(details, "pixKey", "PIX Key")
        normalized = self._init_normalized_recipient(details)
        normalized["pixKey"] = pix_key
        return normalized
