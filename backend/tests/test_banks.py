import pytest
from fastapi.testclient import TestClient

from app.banks import GenericBankRail, get_bank_rail, list_bank_rails
from app.core.errors import DueAPIError
from app.main import app


def test_registry_has_11_canonical_banks() -> None:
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
    for legacy_alias in ("bank_ae", "bank_brazil", "bank_ng", "bank_unknown_rail"):
        fallback = get_bank_rail(legacy_alias)
        assert isinstance(fallback, GenericBankRail)
        assert fallback.schema == legacy_alias


@pytest.mark.parametrize(
    ("schema", "details", "expected"),
    [
        (
            "bank_us",
            {
                "bankName": "Zenus Bank",
                "routingNumberACH": "021000021",
                "accountNumber": "99887766",
            },
            {
                "routing_number": "021000021",
                "account_number": "99887766",
                "iban": None,
                "bank_name": "Zenus Bank",
            },
        ),
        (
            "bank_mexico",
            {"clabe": "646180157000000004", "bankName": "STP"},
            {
                "routing_number": None,
                "account_number": "646180157000000004",
                "iban": None,
                "bank_name": "STP",
            },
        ),
        (
            "bank_uk",
            {"sortCode": "040075", "accountNumber": "12345678", "bankName": "ClearBank"},
            {
                "routing_number": "040075",
                "account_number": "12345678",
                "iban": None,
                "bank_name": "ClearBank",
            },
        ),
        (
            "bank_au",
            {"bsbCode": "062000", "accountNumber": "12345678", "bankName": "ANZ"},
            {
                "routing_number": "062000",
                "account_number": "12345678",
                "iban": None,
                "bank_name": "ANZ",
            },
        ),
        (
            "bank_sepa",
            {"swiftCode": "DEUTDEFF", "IBAN": "DE89370400440532013000", "bankName": "Deutsche"},
            {
                "routing_number": "DEUTDEFF",
                "account_number": None,
                "iban": "DE89370400440532013000",
                "bank_name": "Deutsche",
            },
        ),
        (
            "bank_ch",
            {"swiftCode": "UBSWCHZH", "iban": "CH9300762011623852957", "bankName": "UBS"},
            {
                "routing_number": "UBSWCHZH",
                "account_number": None,
                "iban": "CH9300762011623852957",
                "bank_name": "UBS",
            },
        ),
        (
            "bank_mena",
            {"swiftCode": "ZANBAEAA", "IBAN": "AE070331234567890123456", "bankName": "Zand"},
            {
                "routing_number": "ZANBAEAA",
                "account_number": None,
                "iban": "AE070331234567890123456",
                "bank_name": "Zand",
            },
        ),
        (
            "bank_swift",
            {"swiftCode": "BOFAUS3N", "swiftAccountNumber": "44556677", "bankName": "BofA"},
            {
                "routing_number": "BOFAUS3N",
                "account_number": "44556677",
                "iban": None,
                "bank_name": "BofA",
            },
        ),
        (
            "bank_br_pix",
            {"pixKey": "pix@example.com", "bankName": "Dock"},
            {
                "routing_number": None,
                "account_number": "pix@example.com",
                "iban": None,
                "bank_name": "Dock",
            },
        ),
        (
            "bank_africa",
            {"bankCode": "058", "accountNumber": "0123456789", "bankName": "GTBank"},
            {
                "routing_number": "058",
                "account_number": "0123456789",
                "iban": None,
                "bank_name": "GTBank",
            },
        ),
        (
            "bank_custom_fallback",
            {"routingNumber": "111", "clabe": "222", "iban": "XX00", "bankName": "Custom"},
            {
                "routing_number": "111",
                "account_number": "222",
                "iban": "XX00",
                "bank_name": "Custom",
            },
        ),
        (
            "bank_custom_empty",
            {"routingNumber": "", "accountNumber": "", "IBAN": "", "bankName": "EmptyFields"},
            {
                "routing_number": None,
                "account_number": None,
                "iban": None,
                "bank_name": "EmptyFields",
            },
        ),
    ],
)
def test_va_details_extraction(schema: str, details: dict, expected: dict) -> None:
    rail = get_bank_rail(schema)
    assert rail.extract_va_details({"schemaIn": schema, "details": details}) == expected


def test_va_details_extraction_none_details() -> None:
    assert get_bank_rail("bank_us").extract_va_details(
        {"schemaIn": "bank_us", "details": None}
    ) == {
        "routing_number": None,
        "account_number": None,
        "iban": None,
        "bank_name": None,
    }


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
    norm_au = au.validate_and_normalize_recipient(
        {"bsbCode": "062-000", "accountNumber": "1234 5678"}
    )
    assert norm_au["bsbCode"] == "062000"

    africa = get_bank_rail("bank_africa")
    norm_af = africa.validate_and_normalize_recipient(
        {"financialInstitutionId": "inst_1", "accountNumber": "0123456789", "accountName": "Ada"}
    )
    assert norm_af["financialInstitutionId"] == "inst_1"

    breb = get_bank_rail("bank_co_breb")
    norm_br = breb.validate_and_normalize_recipient({"name": "Carlos", "key": "@carlos"})
    assert norm_br["key"] == "@carlos"


def test_eligibility() -> None:
    us = get_bank_rail("bank_us")
    assert us.check_eligibility({"country": "PK"}).eligible is False
    assert us.check_eligibility({"country": "US"}).eligible is True

    mena = get_bank_rail("bank_mena")
    assert mena.check_eligibility({"country": "AE", "account_type": "individual"}).eligible is False
    assert mena.check_eligibility({"country": "AE", "account_type": "business"}).eligible is True


@pytest.mark.usefixtures("env")
def test_meta_banks_endpoints() -> None:
    with TestClient(app) as client:
        res = client.get("/api/meta/banks")
        assert res.status_code == 200
        banks = res.json()
        assert len(banks) == 11

        single = client.get("/api/meta/banks/bank_mena")
        assert single.status_code == 200
        assert single.json()["schema"] == "bank_mena"
