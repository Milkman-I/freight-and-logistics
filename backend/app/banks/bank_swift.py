from typing import Any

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
        return [
            RecipientFieldSpec(
                "swiftCode", "SWIFT / BIC Code", required=True, placeholder="BOFAUS3N"
            ),
            RecipientFieldSpec("swiftAccountNumber", "Account Number / IBAN", required=True),
            RecipientFieldSpec("currency", "Currency", required=True, placeholder="USD"),
            RecipientFieldSpec(
                "beneficiaryAddress", "Beneficiary Address", required=True, kind="address"
            ),
        ]

    def validate_and_normalize_recipient(self, details: dict[str, Any]) -> dict[str, Any]:
        swift_code = self._require_str(details, "swiftCode", "SWIFT / BIC Code").upper()
        acct = self._require_str(details, "swiftAccountNumber", "SWIFT Account Number")
        currency = str(details.get("currency") or "USD").strip().upper()
        normalized = self._init_normalized_recipient(details)
        normalized["swiftCode"] = swift_code
        normalized["swiftAccountNumber"] = acct
        normalized["currency"] = currency
        return normalized
