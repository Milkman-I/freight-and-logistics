from typing import Any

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
        subtitle="SPEI CLABE · settles to Base USDC",
        rails=("SPEI",),
    )

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        return [
            RecipientFieldSpec(
                "clabe", "SPEI CLABE (18 digits)", required=True, placeholder="18-digit CLABE"
            ),
            RecipientFieldSpec(
                "beneficiaryName", "Beneficiary Name", required=True, placeholder="Full legal name"
            ),
        ]

    def validate_and_normalize_recipient(self, details: dict[str, Any]) -> dict[str, Any]:
        clabe = self._require_str(details, "clabe", "SPEI CLABE").replace(" ", "")
        normalized = self._init_normalized_recipient(details)
        normalized["clabe"] = clabe
        return normalized
