from __future__ import annotations

import base64
from decimal import Decimal
from typing import Any
from unittest.mock import patch

import httpx
import pytest
import respx

from app.banks import GenericBankRail, get_bank_rail, list_bank_rails
from app.clients.due import DueClient, extract_items, require_field
from app.clients.vault import VaultClient, generate_ec_p256_keypair, load_ec_private_key
from app.core.auth import map_due_kyc_status
from app.core.due_errors import DueErrorCode
from app.core.errors import DueUpstreamError, InvalidInputError, ServiceUnavailableError
from app.schemas.transfers import QuoteSideInput, TransferQuoteRequest
from app.services.onboarding import OnboardingService
from app.services.pricing import (
    apply_application_fees,
    build_quote_body,
    compute_usd_amount,
    decode_quote_claims,
)
from app.services.virtual_accounts import VirtualAccountService
from app.utils.money import format_decimal, get_transfer_fee, parse_amount
from tests.conftest import DUE_FX_URL, DUE_SANDBOX_URL, SAMPLE_ADDRESS, make_test_settings


@respx.mock
async def test_due_client_errors_429_retry_pagination_and_post_or_recover() -> None:
    settings = make_test_settings()
    async with DueClient(settings) as due:
        # 401 upstream -> 502 (never logs out user)
        respx.get(f"{DUE_SANDBOX_URL}/v1/unauth").mock(
            return_value=httpx.Response(401, json={"message": "Bad key"})
        )
        with pytest.raises(DueUpstreamError) as e401:
            await due.get("/v1/unauth")
        assert e401.value.status_code == 502
        assert e401.value.code == "due_upstream_unauthorized"

        # 429 float Retry-After retries cleanly
        retry_route = respx.get(f"{DUE_SANDBOX_URL}/v1/rate").mock(
            side_effect=[
                httpx.Response(429, headers={"Retry-After": "0.01"}),
                httpx.Response(200, json={"ok": True}),
            ]
        )
        assert await due.get("/v1/rate") == {"ok": True}
        assert retry_route.call_count == 2

        # paginate_items stops on repeated cursor
        page_route = respx.get(f"{DUE_SANDBOX_URL}/v1/loop").mock(
            return_value=httpx.Response(200, json={"items": [{"id": "1"}], "next": "same_cur"})
        )
        items = await due.paginate_items("/v1/loop")
        assert len(items) == 2
        assert page_route.call_count == 2

        # post_or_recover recovers existing item on 409
        respx.post(f"{DUE_SANDBOX_URL}/v1/wallets").mock(
            return_value=httpx.Response(409, json={"code": "err_wallet_already_exists"})
        )
        recovered = await due.post_or_recover(
            "/v1/wallets",
            json_body={"address": "evm:0x1"},
            conflict_codes=(DueErrorCode.WALLET_ALREADY_EXISTS,),
            recover=lambda: _async_val({"id": "wlt_existing"}),
        )
        assert recovered == {"id": "wlt_existing"}

    assert extract_items([{"id": "1"}, "bad"]) == [{"id": "1"}]
    with pytest.raises(DueUpstreamError) as missing:
        require_field({}, "id", context="test")
    assert missing.value.status_code == 502


async def _async_val(val: dict[str, Any]) -> dict[str, Any]:
    return val


@respx.mock
async def test_vault_client_pattern1_pattern2_caching_and_errors() -> None:
    priv, priv_pem, pub_pem = generate_ec_p256_keypair()
    settings = make_test_settings(
        due_vault_credential_id="passkey_1", due_vault_private_key_pem=priv_pem
    )
    async with DueClient(settings) as due:
        vault = VaultClient(due=due, settings=settings)

        # Pattern 1
        respx.post(f"{DUE_SANDBOX_URL}/v1/vaults/credentials/init").mock(
            return_value=httpx.Response(200, json={"challenge": "c1", "clientDataHash": "h1"})
        )
        respx.post(f"{DUE_SANDBOX_URL}/v1/vaults/credentials").mock(
            return_value=httpx.Response(200, json={"id": "passkey_1"})
        )
        reg = await vault.register_first_credential(
            name="F&L", private_key=priv, public_pem=pub_pem
        )
        assert reg["id"] == "passkey_1"

        # Pattern 2 with 403 ACTION_SIGNATURE_REQUIRED + key caching
        client_data = base64.urlsafe_b64encode(b'{"challenge":"sign"}').rstrip(b"=").decode("utf-8")
        respx.post(f"{DUE_SANDBOX_URL}/v1/vaults/sign").mock(
            side_effect=[
                httpx.Response(
                    403,
                    json={
                        "code": "ACTION_SIGNATURE_REQUIRED",
                        "data": {
                            "challengeIdentifier": "chid_1",
                            "factors": {"Key": {"clientData": client_data}},
                        },
                    },
                ),
                httpx.Response(200, json={"signature": "0xsig1"}),
                httpx.Response(200, json={"signature": "0xsig2"}),
            ]
        )
        with patch(
            "app.clients.vault.load_ec_private_key",
            wraps=load_ec_private_key,
        ) as spy_load:
            assert await vault.sign_hash(vault_key_id="k1", hash_hex="0xaa") == "0xsig1"
            assert await vault.sign_hash(vault_key_id="k1", hash_hex="0xbb") == "0xsig2"
            assert spy_load.call_count == 1

        # Malformed PEM raises 503 vault_signing_invalid
        bad_vault = VaultClient(
            due=due,
            settings=make_test_settings(
                due_vault_credential_id="p1", due_vault_private_key_pem="not-a-pem"
            ),
        )
        with pytest.raises(ServiceUnavailableError) as bad_pem:
            await bad_vault.create_vault()
        assert bad_pem.value.status_code == 503
        assert bad_pem.value.code == "vault_signing_invalid"


@respx.mock
async def test_money_fees_pricing_and_due_mappers() -> None:
    assert parse_amount("12.50") == Decimal("12.50")
    assert format_decimal(Decimal("0.00001000")) == "0.00001"
    with pytest.raises(InvalidInputError):
        parse_amount("-5")
    assert get_transfer_fee({"fee": ""}, {"fee": "1.25"}, "fee") == Decimal("1.25")
    assert decode_quote_claims("not-a-jwt") == {}

    settings = make_test_settings(
        default_app_fee_bps=150, default_app_fee_amount=Decimal("0.00001")
    )
    target: dict[str, Any] = {}
    apply_application_fees(target, settings)
    assert target == {"applicationFeeBps": 150, "applicationFeeAmount": "0.00001"}

    # Quote builder omits zero leg
    req = TransferQuoteRequest(
        source=QuoteSideInput(rail="base-sepolia", currency="USDC", amount="100"),
        destination=QuoteSideInput(rail="sepa", currency="EUR", amount="0"),
    )
    body = build_quote_body(req, settings)
    assert "amount" in body["source"]
    assert "amount" not in body["destination"]

    # compute_usd_amount short-circuits 0 without HTTP call
    fx_route = respx.post(f"{DUE_FX_URL}/quote").mock(
        return_value=httpx.Response(200, json={"amountOut": "108.50"})
    )
    async with DueClient(settings) as due:
        assert await compute_usd_amount(Decimal("0"), "EUR", due) == Decimal("0")
        assert fx_route.call_count == 0
        assert await compute_usd_amount("100", "EUR", due) == Decimal("108.50")
        assert fx_route.call_count == 1

    # Due mappers: failed VA status, lastName=None beneficiary, ToS URL scheme
    assert map_due_kyc_status("passed") == "approved"
    assert (
        OnboardingService._build_tos_url("tos/abc", settings)
        == "https://app.sandbox.due.network/tos/abc"
    )
    va_failed = VirtualAccountService.extract_va_fields(
        {
            "id": "va_1",
            "key": "k_1",
            "schemaIn": "BANK_US",
            "currencyIn": "usd",
            "railOut": "base-sepolia",
            "currencyOut": "usdc",
            "status": "failed",
            "details": {"firstName": "John", "lastName": None, "accountNumber": "123456"},
        }
    )
    assert va_failed["status"] == "failed"
    assert va_failed["beneficiary_name"] == "John"
    assert va_failed["schema_in"] == "bank_us"
    assert va_failed["currency_out"] == "USDC"


def test_bank_rails_registry_validation_and_eligibility() -> None:
    assert len(list_bank_rails()) == 11
    fallback = get_bank_rail(" BANK_CUSTOM ")
    assert isinstance(fallback, GenericBankRail)
    assert fallback.schema == "bank_custom"

    # Unconditional beneficiaryAddress enforcement on rails with needs_beneficiary_address=True
    for schema, base_details in (
        ("bank_us", {"routingNumber": "021000021", "accountNumber": "12345678"}),
        ("bank_au", {"bsbCode": "062-000", "accountNumber": "12345678"}),
        ("bank_mena", {"IBAN": "AE070331234567890123456"}),
        (
            "bank_swift",
            {"swiftCode": "BOFAUS3N", "swiftAccountNumber": "44556677", "currency": "USD"},
        ),
    ):
        rail = get_bank_rail(schema)
        with pytest.raises(InvalidInputError) as missing_addr:
            rail.validate_and_normalize_recipient(base_details)
        assert missing_addr.value.status_code == 422

        valid = rail.validate_and_normalize_recipient(
            {**base_details, "beneficiaryAddress": SAMPLE_ADDRESS}
        )
        assert valid["schema"] == schema

    # Previously missed required fields & format rules now strictly enforced
    for schema, invalid_details in (
        ("bank_africa", {"financialInstitutionId": "inst_1", "accountNumber": "0123456789"}),
        ("bank_co_breb", {"key": "@carlos"}),
        ("bank_mexico", {"clabe": "12345", "beneficiaryName": "Maria"}),
        ("bank_mexico", {"clabe": "646180157000000004"}),
        ("bank_uk", {"accountNumber": "12345678"}),
        (
            "bank_us",
            {
                "routingNumber": 21000021,
                "accountNumber": "123",
                "beneficiaryAddress": SAMPLE_ADDRESS,
            },
        ),
    ):
        with pytest.raises(InvalidInputError) as exc_info:
            get_bank_rail(schema).validate_and_normalize_recipient(invalid_details)
        assert exc_info.value.status_code == 422

    # Valid normalization & eligibility
    sepa = get_bank_rail("bank_sepa").validate_and_normalize_recipient(
        {"IBAN": "de89 3704 0044 0532 0130 00"}
    )
    assert sepa["IBAN"] == "DE89370400440532013000"
    assert get_bank_rail("bank_us").check_eligibility({"country": "PK"}).eligible is False
    assert (
        get_bank_rail("bank_mena")
        .check_eligibility({"country": "AE", "account_type": "individual"})
        .eligible
        is False
    )
    assert (
        get_bank_rail("bank_mena")
        .check_eligibility({"country": "AE", "account_type": "business"})
        .eligible
        is True
    )
