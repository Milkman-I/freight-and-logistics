from typing import Any

from app.banks.base import (
    BaseBankRail,
    DepositField,
    DisplayMeta,
    RecipientFieldSpec,
)


class BankBrPixRail(BaseBankRail):
    """BRL PIX Rail."""

    schema = "bank_br_pix"
    aliases = ("bank_brazil",)
    currencies = ("BRL",)
    default_sandbox_rail = "brl_pix"
    async_provisioning = False
    first_party_only = False
    known_endorsements = ("brl_bank_v1",)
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

    def extract_va_details(self, virtual_account: dict[str, Any]) -> dict[str, Any]:
        raw_details = virtual_account.get("details")
        details = raw_details if isinstance(raw_details, dict) else {}
        return {
            "routing_number": None,
            "account_number": details.get("pixKey") or details.get("accountNumber"),
            "iban": None,
            "bank_name": details.get("bankName"),
        }

    def format_deposit_fields(self, details: dict[str, Any] | None) -> list[DepositField]:
        if not isinstance(details, dict):
            return []
        fields: list[DepositField] = []
        for key, label, mask in (
            ("bankName", "Bank Name", False),
            ("beneficiaryName", "Beneficiary Name", False),
            ("pixKey", "PIX Key", True),
            ("qrCode", "PIX QR Code", False),
        ):
            val = details.get(key)
            if isinstance(val, str) and val.strip():
                fields.append(DepositField(key=key, label=label, value=val.strip(), mask=mask))
        return fields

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
        raw_pix = details.get("pixKey") or details.get("accountNumber")
        if not str(raw_pix or "").strip():
            self._require_str(details, "pixKey", "PIX Key")
        normalized = dict(details)
        normalized["schema"] = str(details.get("schema") or self.schema)
        if details.get("pixKey") is not None:
            normalized["pixKey"] = str(details["pixKey"]).strip()
        return normalized
