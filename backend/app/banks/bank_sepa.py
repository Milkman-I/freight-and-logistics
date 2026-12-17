from typing import Any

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
        subtitle="SEPA & SEPA Instant · settles to Base EURC",
        rails=("SEPA",),
    )

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        return [
            RecipientFieldSpec("IBAN", "IBAN", required=True, placeholder="DE89 3704 ..."),
        ]

    def validate_and_normalize_recipient(self, details: dict[str, Any]) -> dict[str, Any]:
        iban = self._require_str(details, "IBAN", "IBAN").replace(" ", "").upper()
        normalized = self._init_normalized_recipient(details)
        normalized["IBAN"] = iban
        return normalized
