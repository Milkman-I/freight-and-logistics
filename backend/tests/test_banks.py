from decimal import Decimal
from uuid import uuid4

import httpx
import pytest
import respx
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.banks import GenericBankRail, get_bank_rail, list_bank_rails
from app.clients.due import DueClient
from app.config import Settings
from app.core.errors import DueAPIError
from app.routers import meta as meta_router
from app.schemas.transfers import QuoteSideInput, TransferQuoteRequest
from app.schemas.virtual_accounts import CreateVirtualAccountRequest
from app.services.fees import apply_application_fees, get_user_fee
from app.services.pricing import build_quote_body, compute_usd_amount
from app.utils.due_mappers import build_tos_url, extract_va_fields
from app.utils.money import format_decimal, get_transfer_fee, parse_amount, parse_optional_fee
from tests.conftest import TestEnv

VALID_ADDRESS: dict[str, str] = {
    "street_line_1": "123 Main St",
    "city": "New York",
    "state": "NY",
    "postal_code": "10001",
    "country": "US",
}


def test_registry_has_11_canonical_banks_and_normalizes_generic_fallback() -> None:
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
    for bank in banks:
        assert "settles to Base" not in bank.display_meta.subtitle
        for field_spec in bank.recipient_fields():
            assert set(field_spec.to_dict().keys()) == {
                "name",
                "label",
                "required",
                "placeholder",
                "kind",
            }

    for legacy_alias in ("bank_ae", "bank_brazil", "bank_ng", "bank_unknown_rail"):
        fallback = get_bank_rail(legacy_alias)
        assert isinstance(fallback, GenericBankRail)
        assert fallback.schema == legacy_alias

    spaced = get_bank_rail("  BANK_CUSTOM_RAIL  ")
    assert isinstance(spaced, GenericBankRail)
    assert spaced.schema == "bank_custom_rail"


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


def test_recipient_validation_and_normalization_happy_paths() -> None:
    us = get_bank_rail("bank_us")
    norm_us = us.validate_and_normalize_recipient(
        {
            "routingNumber": "021-000-021",
            "accountNumber": "9988 7766",
            "beneficiaryAddress": VALID_ADDRESS,
        }
    )
    assert norm_us["schema"] == "bank_us"
    assert norm_us["routingNumber"] == "021000021"
    assert norm_us["accountNumber"] == "99887766"

    sepa = get_bank_rail("bank_sepa")
    norm_sepa = sepa.validate_and_normalize_recipient({"IBAN": "de89 3704 0044 0532 0130 00"})
    assert norm_sepa["schema"] == "bank_sepa"
    assert norm_sepa["IBAN"] == "DE89370400440532013000"

    ch = get_bank_rail("bank_ch")
    norm_ch = ch.validate_and_normalize_recipient({"IBAN": "ch93 0076 2011 6238 5295 7"})
    assert norm_ch["IBAN"] == "CH9300762011623852957"

    mena = get_bank_rail("bank_mena")
    norm_mena = mena.validate_and_normalize_recipient(
        {"IBAN": "ae07 0331 2345 6789 0123 456", "beneficiaryAddress": VALID_ADDRESS}
    )
    assert norm_mena["IBAN"] == "AE070331234567890123456"

    uk = get_bank_rail("bank_uk")
    norm_uk = uk.validate_and_normalize_recipient(
        {"sortCode": "04-00-75", "accountNumber": "1234 5678"}
    )
    assert norm_uk["sortCode"] == "040075"
    assert norm_uk["accountNumber"] == "12345678"

    au = get_bank_rail("bank_au")
    norm_au = au.validate_and_normalize_recipient(
        {
            "bsbCode": "062-000",
            "accountNumber": "1234 5678",
            "beneficiaryAddress": VALID_ADDRESS,
        }
    )
    assert norm_au["bsbCode"] == "062000"
    assert norm_au["accountNumber"] == "12345678"

    mx = get_bank_rail("bank_mexico")
    norm_mx = mx.validate_and_normalize_recipient(
        {"clabe": "6461 8015 7000 0000 04", "beneficiaryName": "Juan Perez"}
    )
    assert norm_mx["clabe"] == "646180157000000004"
    assert norm_mx["beneficiaryName"] == "Juan Perez"

    pix = get_bank_rail("bank_br_pix")
    assert pix.validate_and_normalize_recipient({"pixKey": "pix@example.com"})["pixKey"] == (
        "pix@example.com"
    )

    breb = get_bank_rail("bank_co_breb")
    norm_br = breb.validate_and_normalize_recipient({"name": "Carlos", "key": "@carlos"})
    assert norm_br["name"] == "Carlos"
    assert norm_br["key"] == "@carlos"

    africa = get_bank_rail("bank_africa")
    norm_af = africa.validate_and_normalize_recipient(
        {"financialInstitutionId": "inst_1", "accountNumber": "0123 456789", "accountName": "Ada"}
    )
    assert norm_af["financialInstitutionId"] == "inst_1"
    assert norm_af["accountNumber"] == "0123456789"
    assert norm_af["accountName"] == "Ada"

    swift = get_bank_rail("bank_swift")
    norm_swift = swift.validate_and_normalize_recipient(
        {
            "swiftCode": "bofa us3n xxx",
            "swiftAccountNumber": "4455 6677",
            "beneficiaryAddress": VALID_ADDRESS,
        }
    )
    assert norm_swift["swiftCode"] == "BOFAUS3NXXX"
    assert norm_swift["swiftAccountNumber"] == "44556677"
    assert norm_swift["currency"] == "USD"


def test_recipient_validation_unconditional_address_required_fields_formats_and_types() -> None:
    # Unconditional beneficiaryAddress enforcement even when key is completely omitted
    for schema, base_details in (
        ("bank_us", {"routingNumber": "021000021", "accountNumber": "12345678"}),
        ("bank_mena", {"IBAN": "AE070331234567890123456"}),
        ("bank_au", {"bsbCode": "062000", "accountNumber": "12345678"}),
        ("bank_swift", {"swiftCode": "BOFAUS3N", "swiftAccountNumber": "12345678"}),
    ):
        with pytest.raises(DueAPIError) as exc_info:
            get_bank_rail(schema).validate_and_normalize_recipient(base_details)
        assert exc_info.value.status_code == 422
        assert exc_info.value.fields == {"beneficiaryAddress": "required"}

    # Previously missed required fields
    with pytest.raises(DueAPIError) as africa_err:
        get_bank_rail("bank_africa").validate_and_normalize_recipient(
            {"financialInstitutionId": "inst_1", "accountNumber": "0123456789"}
        )
    assert africa_err.value.status_code == 422
    assert africa_err.value.fields == {"accountName": "required"}

    with pytest.raises(DueAPIError) as breb_err:
        get_bank_rail("bank_co_breb").validate_and_normalize_recipient({"key": "@carlos"})
    assert breb_err.value.status_code == 422
    assert breb_err.value.fields == {"name": "required"}

    with pytest.raises(DueAPIError) as mx_err:
        get_bank_rail("bank_mexico").validate_and_normalize_recipient(
            {"clabe": "646180157000000004"}
        )
    assert mx_err.value.status_code == 422
    assert mx_err.value.fields == {"beneficiaryName": "required"}

    with pytest.raises(DueAPIError) as uk_err:
        get_bank_rail("bank_uk").validate_and_normalize_recipient({"accountNumber": "12345678"})
    assert uk_err.value.status_code == 422
    assert uk_err.value.fields == {"sortCode": "required"}

    # Format checks: CLABE, ABA, BSB, sortCode, UK accountNumber, IBAN (SEPA/CH/MENA), SWIFT
    invalid_cases = [
        (
            "bank_us",
            {
                "routingNumber": "12345",
                "accountNumber": "99887766",
                "beneficiaryAddress": VALID_ADDRESS,
            },
            "routingNumber",
        ),
        ("bank_sepa", {"IBAN": "INVALID_IBAN"}, "IBAN"),
        ("bank_ch", {"IBAN": "DE89370400440532013000"}, "IBAN"),
        (
            "bank_mena",
            {"IBAN": "AE12345", "beneficiaryAddress": VALID_ADDRESS},
            "IBAN",
        ),
        ("bank_uk", {"sortCode": "04007", "accountNumber": "12345678"}, "sortCode"),
        ("bank_uk", {"sortCode": "040075", "accountNumber": "1234567"}, "accountNumber"),
        (
            "bank_au",
            {
                "bsbCode": "0620",
                "accountNumber": "12345678",
                "beneficiaryAddress": VALID_ADDRESS,
            },
            "bsbCode",
        ),
        (
            "bank_mexico",
            {"clabe": "64618015700000000", "beneficiaryName": "Juan"},
            "clabe",
        ),
        (
            "bank_swift",
            {
                "swiftCode": "BAD",
                "swiftAccountNumber": "12345",
                "currency": "USD",
                "beneficiaryAddress": VALID_ADDRESS,
            },
            "swiftCode",
        ),
        (
            "bank_swift",
            {
                "swiftCode": "BOFAUS3N",
                "swiftAccountNumber": "12345",
                "currency": "US",
                "beneficiaryAddress": VALID_ADDRESS,
            },
            "currency",
        ),
    ]
    for schema, bad_details, field_name in invalid_cases:
        with pytest.raises(DueAPIError) as fmt_err:
            get_bank_rail(schema).validate_and_normalize_recipient(bad_details)
        assert fmt_err.value.status_code == 422, f"Expected 422 for {schema}.{field_name}"
        assert fmt_err.value.fields == {field_name: "invalid_format"}

    # Non-string values must be rejected with invalid_type
    with pytest.raises(DueAPIError) as type_err:
        get_bank_rail("bank_us").validate_and_normalize_recipient(
            {
                "routingNumber": 21000021,
                "accountNumber": "12345",
                "beneficiaryAddress": VALID_ADDRESS,
            }
        )
    assert type_err.value.status_code == 422
    assert type_err.value.fields == {"routingNumber": "invalid_type"}

    with pytest.raises(DueAPIError) as addr_type_err:
        get_bank_rail("bank_us").validate_and_normalize_recipient(
            {
                "routingNumber": "021000021",
                "accountNumber": "12345",
                "beneficiaryAddress": {**VALID_ADDRESS, "city": 12345},
            }
        )
    assert addr_type_err.value.status_code == 422
    assert addr_type_err.value.fields == {"beneficiaryAddress.city": "invalid_type"}


def test_build_va_payload_uses_decimal_application_fees() -> None:
    rail = get_bank_rail("bank_us")
    settings = Settings(_env_file=None, default_app_fee_bps=250, default_app_fee_amount="0")
    payload = CreateVirtualAccountRequest(wallet_id=uuid4(), schema_in="bank_us", currency_in="USD")
    body = rail.build_va_payload(
        uuid4(),
        "wlt_1234567890",
        payload,
        rail_out="base-sepolia",
        currency_in="USD",
        currency_out="USDC",
        settings=settings,
        fee_bps=150,
        fee_amount=Decimal("0.00001"),
    )
    assert body["applicationFeeBps"] == 150
    assert body["applicationFeeAmount"] == "0.00001"


def test_eligibility() -> None:
    us = get_bank_rail("bank_us")
    assert us.check_eligibility({"country": "PK"}).eligible is False
    assert us.check_eligibility({"country": "US"}).eligible is True

    mena = get_bank_rail("bank_mena")
    assert mena.check_eligibility({"country": "AE", "account_type": "individual"}).eligible is False
    assert mena.check_eligibility({"country": "AE", "account_type": "business"}).eligible is True


def test_due_mappers_hardening() -> None:
    settings = Settings(_env_file=None, due_app_url="https://app.sandbox.due.network")
    assert (
        build_tos_url("http-relative/tos", settings)
        == "https://app.sandbox.due.network/http-relative/tos"
    )
    assert build_tos_url("https://due.network/tos", settings) == "https://due.network/tos"

    wid = uuid4()
    va_failed = extract_va_fields(
        {
            "id": "va_1",
            "key": "k_1",
            "schemaIn": "  BANK_US ",
            "currencyIn": " usd ",
            "railOut": "base-sepolia",
            "currencyOut": " usdc ",
            "status": "failed",
            "isActive": False,
            "details": None,
        },
        wallet_id=wid,
    )
    assert va_failed["status"] == "failed"
    assert va_failed["schema_in"] == "bank_us"
    assert va_failed["currency_in"] == "USD"
    assert va_failed["currency_out"] == "USDC"
    assert va_failed["wallet_id"] == wid

    va_no_last = extract_va_fields(
        {
            "id": "va_2",
            "key": "k_2",
            "schemaIn": "bank_us",
            "currencyIn": "USD",
            "railOut": "base-sepolia",
            "currencyOut": "USDC",
            "details": {"firstName": "John", "lastName": None, "accountNumber": "123"},
        }
    )
    assert va_no_last["beneficiary_name"] == "John"

    for missing_key in ("key", "schemaIn", "currencyIn", "railOut", "currencyOut"):
        raw = {
            "key": "k_3",
            "schemaIn": "bank_us",
            "currencyIn": "USD",
            "railOut": "base-sepolia",
            "currencyOut": "USDC",
        }
        del raw[missing_key]
        with pytest.raises(DueAPIError) as malformed:
            extract_va_fields(raw)
        assert malformed.value.status_code == 502
        assert malformed.value.code == "due_malformed_response"


def test_money_utils_hardening() -> None:
    assert parse_amount(None) == Decimal(0)
    assert parse_amount(0) == Decimal(0)
    assert parse_amount(25) == Decimal(25)
    assert parse_amount("12.340") == Decimal("12.340")

    for bad in ("-5", -1, Decimal("-0.01"), "NaN", "Infinity", "abc"):
        with pytest.raises(DueAPIError) as exc_info:
            parse_amount(bad)
        assert exc_info.value.status_code == 400
        assert exc_info.value.code == "invalid_amount"

    assert parse_optional_fee(None) == Decimal(0)
    assert parse_optional_fee("") == Decimal(0)
    assert parse_optional_fee("   ") == Decimal(0)
    assert parse_optional_fee("1.50") == Decimal("1.50")
    with pytest.raises(DueAPIError) as neg_fee:
        parse_optional_fee("-0.5")
    assert neg_fee.value.status_code == 400
    assert neg_fee.value.code == "invalid_amount"

    assert format_decimal(Decimal("0.00001")) == "0.00001"
    assert format_decimal(Decimal("100.00")) == "100"
    with pytest.raises(ValueError):
        format_decimal(Decimal("NaN"))

    fee = get_transfer_fee({"fee": ""}, {"fee": "2.75"}, "fee")
    assert isinstance(fee, Decimal)
    assert fee == Decimal("2.75")
    assert get_transfer_fee({"fee": "0"}, {"fee": ""}, "fee") == Decimal(0)


@respx.mock
async def test_fees_and_pricing_services(env: TestEnv) -> None:
    profile = await env.seed_profile(app_fee_bps=125, app_fee_amount=Decimal("0.00001"))
    bps, amt = await get_user_fee(profile.id, env.settings)
    assert bps == 125
    assert isinstance(amt, Decimal)
    assert amt == Decimal("0.00001")

    default_bps, default_amt = await get_user_fee(uuid4(), env.settings)
    assert default_bps == env.settings.default_app_fee_bps
    assert default_amt == env.settings.default_app_fee_amount

    target: dict[str, object] = {}
    apply_application_fees(target, env.settings, fee_bps=200, fee_amount=Decimal("0.00001"))
    assert target == {"applicationFeeBps": 200, "applicationFeeAmount": "0.00001"}

    zero_target: dict[str, object] = {}
    apply_application_fees(zero_target, env.settings, fee_bps=0, fee_amount=Decimal("0"))
    assert zero_target == {}

    quote_req = TransferQuoteRequest(
        source=QuoteSideInput(rail="ach", currency="usd", amount="100"),
        destination=QuoteSideInput(rail="base-sepolia", currency="usdc", amount="0"),
    )
    quote_body = build_quote_body(
        quote_req, env.settings, fee_bps=100, fee_amount=Decimal("0.00001")
    )
    assert quote_body["source"]["amount"] == "100"
    assert quote_body["source"]["applicationFeeBps"] == 100
    assert quote_body["source"]["applicationFeeAmount"] == "0.00001"
    assert "amount" not in quote_body["destination"]

    fx_route = respx.post("https://api.due.network/fx/quote").mock(
        return_value=httpx.Response(200, json={"amountOut": "0.000011"})
    )
    due = DueClient(env.settings)
    try:
        assert await compute_usd_amount(0, "EUR", due) == Decimal(0)
        assert fx_route.call_count == 0

        assert await compute_usd_amount("50", "USDC", due) == Decimal("50")
        assert fx_route.call_count == 0

        converted = await compute_usd_amount(Decimal("0.00001"), "EUR", due)
        assert converted == Decimal("0.000011")
        assert fx_route.call_count == 1
        assert fx_route.calls.last.request.read() == (
            b'{"currencyIn":"EUR","currencyOut":"USD","amountIn":"0.00001"}'
        )
    finally:
        await due.aclose()


def test_meta_banks_endpoints() -> None:
    test_app = FastAPI()
    test_app.include_router(meta_router.router)
    with TestClient(test_app) as client:
        res = client.get("/api/meta/banks")
        assert res.status_code == 200
        banks = res.json()
        assert len(banks) == 11

        single = client.get("/api/meta/banks/bank_mena")
        assert single.status_code == 200
        assert single.json()["schema"] == "bank_mena"
