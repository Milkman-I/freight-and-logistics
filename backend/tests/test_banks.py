import pytest
from fastapi.testclient import TestClient

from app.banks import GenericBankRail, get_bank_rail, list_bank_rails
from app.core.errors import DueAPIError
from app.main import app


def test_registry_has_11_canonical_banks_and_aliases() -> None:
    banks = list_bank_rails()
    assert len(banks) == 11
    schemas = {b.schema for b in banks}
    assert schemas == {
        "bank_us",
        "bank_sepa",
        "bank_uk",
        "bank_mena",
        "bank_au",
        "bank_mexico",
        "bank_br_pix",
        "bank_co_breb",
        "bank_africa",
        "bank_swift",
        "bank_ch",
    }
    assert get_bank_rail("bank_ae").schema == "bank_mena"
    assert get_bank_rail("bank_brazil").schema == "bank_br_pix"
    assert get_bank_rail("bank_ng").schema == "bank_africa"
    fallback = get_bank_rail("bank_unknown_rail")
    assert isinstance(fallback, GenericBankRail)
    assert fallback.schema == "bank_unknown_rail"


def test_va_details_extraction_and_deposit_fields() -> None:
    us = get_bank_rail("bank_us")
    va_us = {
        "schemaIn": "bank_us",
        "details": {
            "bankName": "Zenus Bank",
            "accountName": "Jane Doe",
            "routingNumberACH": "021000021",
            "accountNumber": "99887766",
        },
    }
    extracted = us.extract_va_details(va_us)
    assert extracted["routing_number"] == "021000021"
    assert extracted["account_number"] == "99887766"
    assert extracted["bank_name"] == "Zenus Bank"
    fields = us.format_deposit_fields(va_us["details"])
    assert any(f.key == "routingNumberACH" and f.value == "021000021" for f in fields)

    mx = get_bank_rail("bank_mexico")
    va_mx = {
        "schemaIn": "bank_mexico",
        "details": {"clabe": "646180157000000004", "bankName": "STP", "beneficiaryName": "Jane"},
    }
    assert mx.extract_va_details(va_mx)["account_number"] == "646180157000000004"

    uk = get_bank_rail("bank_uk")
    va_uk = {
        "schemaIn": "bank_uk",
        "details": {"sortCode": "040075", "accountNumber": "12345678", "bankName": "ClearBank"},
    }
    assert uk.extract_va_details(va_uk)["routing_number"] == "040075"


def test_recipient_validation_and_normalization() -> None:
    sepa = get_bank_rail("bank_sepa")
    norm_sepa = sepa.validate_and_normalize_recipient({"IBAN": "de89 3704 0044 0532 0130 00"})
    assert norm_sepa["schema"] == "bank_sepa"
    assert norm_sepa["IBAN"] == "DE89370400440532013000"

    us = get_bank_rail("bank_us")
    with pytest.raises(DueAPIError) as exc_info:
        us.validate_and_normalize_recipient({"routingNumber": "", "accountNumber": "123"})
    assert exc_info.value.status_code == 422

    with pytest.raises(DueAPIError) as addr_exc:
        us.validate_and_normalize_recipient(
            {
                "routingNumber": "021000021",
                "accountNumber": "123",
                "beneficiaryAddress": {"street_line_1": "1 Main St"},
            }
        )
    assert addr_exc.value.status_code == 422

    uk = get_bank_rail("bank_uk")
    norm_uk = uk.validate_and_normalize_recipient(
        {"sortCode": "04-00-75", "accountNumber": "1234 5678"}
    )
    assert norm_uk["sortCode"] == "040075"
    assert norm_uk["accountNumber"] == "12345678"

    au = get_bank_rail("bank_au")
    norm_au = au.validate_and_normalize_recipient({"bsb": "062-000", "accountNumber": "1234 5678"})
    assert norm_au["bsbCode"] == "062000"
    assert "bsb" not in norm_au

    africa = get_bank_rail("bank_africa")
    norm_af = africa.validate_and_normalize_recipient(
        {"bankCode": "inst_1", "accountNumber": "0123456789", "accountName": "Ada"}
    )
    assert norm_af["financialInstitutionId"] == "inst_1"
    assert "bankCode" not in norm_af

    breb = get_bank_rail("bank_co_breb")
    norm_br = breb.validate_and_normalize_recipient({"name": "Carlos", "key": "@carlos"})
    assert norm_br["key"] == "@carlos"


def test_eligibility_and_rfi_readiness() -> None:
    us = get_bank_rail("bank_us")
    assert us.check_eligibility({"country": "PK"}).eligible is False
    assert us.check_eligibility({"country": "US"}).eligible is True

    mena = get_bank_rail("bank_mena")
    assert mena.check_eligibility({"country": "AE", "account_type": "individual"}).eligible is False
    assert mena.check_eligibility({"country": "AE", "account_type": "business"}).eligible is True

    r_missing = us.resolve_rfi_and_readiness(endorsements=[], tasks=[])
    assert r_missing.status == "endorsement_required"
    assert r_missing.missing_endorsements == ("usd_pr_bank_v1",)

    r_rfi = us.resolve_rfi_and_readiness(
        endorsements=[{"code": "usd_pr_bank_v1", "status": "requested"}],
        tasks=[
            {
                "preset_code": "usd_pr_bank_v1",
                "information_request_id": "ir_1",
                "submission_id": "ksub_1",
            }
        ],
    )
    assert r_rfi.status == "rfi_action_required"
    assert r_rfi.open_rfi_ids == ("ir_1",)

    r_ready = us.resolve_rfi_and_readiness(
        endorsements=[{"code": "usd_pr_bank_v1", "status": "approved"}],
        tasks=[],
    )
    assert r_ready.status == "ready"


@pytest.mark.usefixtures("env")
def test_meta_banks_endpoints() -> None:
    with TestClient(app) as client:
        res = client.get("/api/meta/banks")
        assert res.status_code == 200
        banks = res.json()
        assert len(banks) == 11

        single = client.get("/api/meta/banks/bank_ae")
        assert single.status_code == 200
        assert single.json()["schema"] == "bank_mena"
