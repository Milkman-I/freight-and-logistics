from typing import Any

from app.banks.base import (
    BankEligibility,
    BaseBankRail,
    DepositField,
    DisplayMeta,
    RecipientFieldSpec,
)


class BankMenaRail(BaseBankRail):
    """AED UAE Local Transfer Rail (mena_local)."""

    schema = "bank_mena"
    aliases = ("bank_ae",)
    currencies = ("AED",)
    default_sandbox_rail = None
    async_provisioning = True
    first_party_only = False
    needs_beneficiary_address = True
    known_endorsements = ("aed_bank_v1",)
    compliance_notes = (
        "Requires aed_bank_v1 endorsement.",
        "UAE-resident individuals & UAE mainland companies are ineligible.",
        "UAE free-zone entities (FZE, FZCO, FZ LLC, DIFC, ADGM) require LICENSE + aeBusinessTradeLicenseV1.",
        "Virtual accounts provision asynchronously.",
    )
    display_meta = DisplayMeta(
        symbol="د.إ",
        short_title="UAE Account",
        title="UAE Account (AED)",
        rail_label="UAE Local",
        subtitle="Local AED bank rail · settles to Base USDC",
        rails=("UAE Local",),
    )

    def extract_va_details(self, virtual_account: dict[str, Any]) -> dict[str, Any]:
        raw_details = virtual_account.get("details")
        details = raw_details if isinstance(raw_details, dict) else {}
        return {
            "routing_number": details.get("swiftCode"),
            "account_number": details.get("accountNumber"),
            "iban": details.get("IBAN") or details.get("iban"),
            "bank_name": details.get("bankName"),
        }

    def format_deposit_fields(self, details: dict[str, Any] | None) -> list[DepositField]:
        if not isinstance(details, dict):
            return []
        fields: list[DepositField] = []
        for key, label, mask in (
            ("bankName", "Bank Name", False),
            ("accountName", "Account Name", False),
            ("IBAN", "IBAN", True),
            ("iban", "IBAN", True),
            ("swiftCode", "SWIFT / BIC", False),
            ("accountNumber", "Account Number", True),
        ):
            val = details.get(key)
            if isinstance(val, str) and val.strip():
                fields.append(DepositField(key=key, label=label, value=val.strip(), mask=mask))
        return fields

    def recipient_fields(self) -> list[RecipientFieldSpec]:
        return [
            RecipientFieldSpec("IBAN", "IBAN", required=True, placeholder="AE07 ..."),
            RecipientFieldSpec(
                "beneficiaryAddress", "Beneficiary Address", required=True, kind="address"
            ),
        ]

    def validate_and_normalize_recipient(self, details: dict[str, Any]) -> dict[str, Any]:
        raw_iban = details.get("IBAN") or details.get("iban")
        raw_acct = details.get("accountNumber")
        if not str(raw_iban or raw_acct or "").strip():
            self._require_str(details, "IBAN", "IBAN")
        if "beneficiaryAddress" in details:
            self._require_beneficiary_address(details)
        normalized = dict(details)
        normalized["schema"] = str(details.get("schema") or self.schema)
        if raw_iban is not None:
            normalized["IBAN"] = str(raw_iban).replace(" ", "").upper()
            normalized.pop("iban", None)
        return normalized

    def check_eligibility(self, profile: dict[str, Any]) -> BankEligibility:
        country = str(profile.get("country") or "").upper()
        account_type = str(profile.get("account_type") or "").lower()
        if country == "AE" and account_type == "individual":
            return BankEligibility(
                eligible=False,
                reason="UAE-resident individuals are ineligible for AED virtual accounts.",
                requirements=self.compliance_notes,
            )
        return BankEligibility(eligible=True, requirements=self.compliance_notes)
