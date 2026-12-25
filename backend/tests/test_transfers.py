import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.config import Settings
from app.core.errors import DueAPIError
from app.main import app
from app.services.transfers import upsert_transfer
from app.utils.jwt import decode_jwt_payload
from app.utils.money import format_decimal, parse_amount
from tests.conftest import make_quote_jwt


@respx.mock
def test_transfers_fees_limits_vault_external_fiat_and_replay(env) -> None:
    env.set_user("user-1", "jane@example.com")
    env.seed_profile(due_account_id="acct_tf1", kyc_status="approved", tos_status="accepted")
    env.store["recipients"].extend(
        [
            {
                "id": "rcp_1",
                "user_id": "user-1",
                "due_recipient_id": "rcp_due_1",
                "is_active": True,
            },
            {
                "id": "rcp_inactive",
                "user_id": "user-1",
                "due_recipient_id": "rcp_due_inact",
                "is_active": False,
            },
        ]
    )
    env.store["wallets"].extend(
        [
            {
                "id": "w_vault",
                "user_id": "user-1",
                "kind": "due_vault",
                "due_wallet_id": "wlt_v1",
                "due_vault_key_id": "key_v1",
                "address": "0x1111111111111111111111111111111111111111",
            },
            {
                "id": "w_ext",
                "user_id": "user-1",
                "kind": "external",
                "due_wallet_id": "wlt_ext1",
                "address": "0x2222222222222222222222222222222222222222",
            },
            {
                "id": "w_no_key",
                "user_id": "user-1",
                "kind": "due_vault",
                "due_wallet_id": "wlt_nk",
                "due_vault_key_id": None,
                "address": "0x3333333333333333333333333333333333333333",
            },
        ]
    )

    fee_settings = Settings(
        _env_file=None,
        **{
            **env.settings.model_dump(),
            "default_app_fee_bps": 25,
            "default_app_fee_amount": 1.5,
        },
    )
    env._monkeypatch.setattr("app.services.transfers.get_settings", lambda: fee_settings)

    est_route = respx.post("https://api.sandbox.due.network/v1/transfers/estimate").mock(
        return_value=httpx.Response(200, json={"fee": "1.50"})
    )
    respx.post("https://api.sandbox.due.network/v1/transfers/quote").mock(
        return_value=httpx.Response(200, json={"token": "q_tok_1"})
    )
    respx.post("https://api.due.network/fx/quote").mock(
        return_value=httpx.Response(200, json={"amountOut": "1100.00"})
    )

    with TestClient(app) as client:
        quote_payload = {
            "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "500.00"},
            "destination": {"rail": "sepa", "currency": "EUR"},
        }
        assert client.post("/api/transfers/estimate", json=quote_payload).status_code == 200
        est_body = json.loads(est_route.calls.last.request.content.decode("utf-8"))
        assert est_body["source"]["applicationFeeBps"] == 25
        assert est_body["source"]["applicationFeeAmount"] == "1.5"
        assert client.post("/api/transfers/quote", json=quote_payload).status_code == 200

        # Inactive recipient & missing vault key
        assert (
            client.post(
                "/api/transfers",
                json={
                    "quote_token": make_quote_jwt("100.00"),
                    "recipient_id": "rcp_inactive",
                    "external_id": "ext-bad-rcp",
                },
            ).status_code
            == 404
        )
        assert (
            client.post(
                "/api/transfers",
                json={
                    "quote_token": make_quote_jwt("100.00"),
                    "recipient_id": "rcp_1",
                    "source_wallet_id": "w_no_key",
                    "external_id": "ext-nk",
                },
            ).status_code
            == 409
        )

        # Per-tx USD limit via FX quote -> 400
        over_eur = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("1000.00", currency="EUR", rail="sepa"),
                "recipient_id": "rcp_1",
                "external_id": "ext-eur-over",
            },
        )
        assert over_eur.status_code == 400
        assert over_eur.json()["detail"]["code"] == "transfer_exceeds_per_tx_limit"

        # Seed a failed transfer (excluded) and a >24h settled transfer (expired window)
        env.store["transfers"].extend(
            [
                {
                    "id": "tx_failed_1",
                    "user_id": "user-1",
                    "due_transfer_id": "tf_failed",
                    "direction": "out",
                    "status": "failed",
                    "usd_equivalent": "1400",
                    "created_at": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
                },
                {
                    "id": "tx_ancient",
                    "user_id": "user-1",
                    "due_transfer_id": "tf_ancient",
                    "direction": "out",
                    "status": "settled",
                    "usd_equivalent": "1400",
                    "created_at": (datetime.now(UTC) - timedelta(hours=25)).isoformat(),
                },
            ]
        )

        # Vault transfer (2 signables), external funding-address transfer, fiat transfer
        respx.post("https://api.sandbox.due.network/v1/transfers").mock(
            side_effect=[
                httpx.Response(
                    200,
                    json={
                        "id": "tf_vault_1",
                        "status": "awaiting_funds",
                        "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "400.00"},
                        "destination": {
                            "rail": "ach",
                            "currency": "USD",
                            "amount": "399.00",
                            "applicationFee": "1.00",
                        },
                    },
                ),
                httpx.Response(
                    200,
                    json={
                        "id": "tf_ext_1",
                        "status": "awaiting_funds",
                        "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "200.00"},
                        "destination": {"rail": "sepa", "currency": "EUR", "amount": "185.00"},
                    },
                ),
                httpx.Response(
                    200,
                    json={
                        "id": "tf_fiat_1",
                        "status": "awaiting_funds",
                        "source": {"rail": "sepa", "currency": "EUR", "amount": "200.00"},
                        "destination": {
                            "rail": "base-sepolia",
                            "currency": "USDC",
                            "amount": "215.00",
                        },
                        "transferInstructions": {"iban": "DE89DUE", "reference": "PAY123"},
                    },
                ),
            ]
        )
        respx.post("https://api.sandbox.due.network/v1/transfers/tf_vault_1/transfer_intent").mock(
            return_value=httpx.Response(
                200,
                json={"id": "ti_m1", "signables": [{"hash": "0xh1"}, {"hash": "0xh2"}]},
            )
        )
        respx.post("https://api.sandbox.due.network/v1/vaults/sign").mock(
            side_effect=[
                httpx.Response(200, json={"signature": "0xsig1"}),
                httpx.Response(200, json={"signature": "0xsig2"}),
            ]
        )
        respx.post("https://api.sandbox.due.network/v1/transfer_intents/submit").mock(
            return_value=httpx.Response(200, json={"id": "ti_m1", "status": "payment_submitted"})
        )
        respx.post("https://api.sandbox.due.network/v1/transfers/tf_ext_1/funding_address").mock(
            return_value=httpx.Response(200, json={"address": "0xfund_ext"})
        )

        r_vault = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("400.00"),
                "recipient_id": "rcp_1",
                "source_wallet_id": "w_vault",
                "external_id": "ext-vault-1",
            },
        )
        assert r_vault.status_code == 201
        assert r_vault.json()["execution_mode"] == "vault_submitted"
        assert r_vault.json()["transfer"]["app_fee"] == "1"

        # Idempotent replay on already-submitted transfer returns consistent 4 keys
        replay = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("400.00"),
                "recipient_id": "rcp_1",
                "source_wallet_id": "w_vault",
                "external_id": "ext-vault-1",
            },
        )
        assert replay.status_code == 201
        assert replay.json()["execution_mode"] == "idempotent_replay"
        assert set(replay.json().keys()) == {
            "transfer",
            "execution_mode",
            "funding_address",
            "transfer_instructions",
        }

        r_ext = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("200.00"),
                "recipient_id": "rcp_1",
                "source_wallet_id": "w_ext",
                "external_id": "ext-ext-1",
            },
        )
        assert r_ext.status_code == 201
        assert r_ext.json()["execution_mode"] == "funding_address"
        assert r_ext.json()["funding_address"]["address"] == "0xfund_ext"

        respx.post("https://api.due.network/fx/quote").mock(
            return_value=httpx.Response(200, json={"amountOut": "215.00"})
        )
        r_fiat = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("200.00", currency="EUR", rail="sepa"),
                "recipient_id": "rcp_1",
                "external_id": "ext-fiat-1",
            },
        )
        assert r_fiat.status_code == 201
        assert r_fiat.json()["execution_mode"] == "fiat_instructions"

        # 24h daily limit exceeded (400 + 200 + 215 + 700 > 1500) -> 429
        r_daily = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("700.00"),
                "recipient_id": "rcp_1",
                "external_id": "ext-daily-cap",
            },
        )
        assert r_daily.status_code == 429
        assert r_daily.json()["detail"]["code"] == "daily_transfer_limit_exceeded"

        # list_transfers(sync=True) resolves inbound external_sweep
        env.store["virtual_accounts"].append(
            {
                "id": "va_ext_sync",
                "user_id": "user-1",
                "wallet_id": "w_ext",
                "due_va_id": "va_due_sync",
                "due_va_key": "k_sync",
                "status": "active",
            }
        )
        respx.get("https://api.sandbox.due.network/v1/transfers").mock(
            return_value=httpx.Response(
                200,
                json=[
                    {
                        "id": "tf_in_sync",
                        "status": "settled",
                        "source": {
                            "virtualAccountId": "va_due_sync",
                            "rail": "ach",
                            "currency": "USD",
                            "amount": "75.00",
                        },
                        "destination": {
                            "rail": "base-sepolia",
                            "currency": "USDC",
                            "amount": "75.00",
                        },
                    },
                    {
                        "id": "tf_in_dst_va",
                        "status": "approved",
                        "source": {
                            "rail": "wire",
                            "currency": "USD",
                            "amount": "5500",
                        },
                        "destination": {
                            "virtualAccountId": "va_due_sync",
                            "rail": "bnb",
                            "currency": "USDT",
                            "amount": "5472.85",
                        },
                    },
                ],
            )
        )
        synced_tfs = client.get("/api/transfers?sync=true").json()["transfers"]
        in_row = next(t for t in synced_tfs if t["due_transfer_id"] == "tf_in_sync")
        assert in_row["direction"] == "in"
        assert in_row["wallet_id"] == "w_ext"
        assert in_row["category"] == "external_sweep"

        dst_va_row = next(t for t in synced_tfs if t["due_transfer_id"] == "tf_in_dst_va")
        assert dst_va_row["direction"] == "in"
        assert dst_va_row["wallet_id"] == "w_ext"
        assert dst_va_row["category"] == "external_sweep"


@respx.mock
def test_transfer_replay_resumes_vault_and_409_uses_external_id_param(env) -> None:
    env.set_user("user-1", "jane@example.com")
    env.seed_profile(due_account_id="acct_tr_res", kyc_status="approved", tos_status="accepted")
    env.store["recipients"].append(
        {"id": "rcp_1", "user_id": "user-1", "due_recipient_id": "rcp_due_1", "is_active": True}
    )
    env.store["wallets"].append(
        {
            "id": "w_v1",
            "user_id": "user-1",
            "kind": "due_vault",
            "due_wallet_id": "wlt_v1",
            "due_vault_key_id": "key_v1",
            "address": "0x1111111111111111111111111111111111111111",
        }
    )
    respx.post("https://api.sandbox.due.network/v1/transfers").mock(
        side_effect=[
            httpx.Response(
                200,
                json={
                    "id": "tf_resume_1",
                    "status": "awaiting_funds",
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "25.00"},
                    "destination": {"rail": "ach", "currency": "USD", "amount": "24.50"},
                },
            ),
            httpx.Response(409, json={"code": "err_transfer_external_id_exists", "message": "dup"}),
        ]
    )
    respx.post("https://api.sandbox.due.network/v1/transfers/tf_resume_1/transfer_intent").mock(
        side_effect=[
            httpx.Response(500, json={"message": "transient error"}),
            httpx.Response(200, json={"id": "ti_1", "signables": [{"hash": "0xh1"}]}),
        ]
    )
    respx.get("https://api.sandbox.due.network/v1/transfers/tf_resume_1").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "tf_resume_1",
                "status": "awaiting_funds",
                "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "25.00"},
                "destination": {"rail": "ach", "currency": "USD", "amount": "24.50"},
            },
        )
    )
    respx.post("https://api.sandbox.due.network/v1/vaults/sign").mock(
        return_value=httpx.Response(200, json={"signature": "0xsig"})
    )
    respx.post("https://api.sandbox.due.network/v1/transfer_intents/submit").mock(
        return_value=httpx.Response(200, json={"id": "ti_1", "status": "payment_submitted"})
    )
    list_tf_route = respx.get("https://api.sandbox.due.network/v1/transfers").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": "tf_409_ok",
                    "externalId": "ext-409",
                    "status": "awaiting_funds",
                    "source": {"rail": "sepa", "currency": "EUR", "amount": "50.00"},
                    "destination": {"rail": "base-sepolia", "currency": "USDC", "amount": "54.00"},
                }
            ],
        )
    )
    respx.post("https://api.due.network/fx/quote").mock(
        return_value=httpx.Response(200, json={"amountOut": "54.00"})
    )

    with TestClient(app) as client:
        assert (
            client.post(
                "/api/transfers",
                json={
                    "quote_token": make_quote_jwt("25.00"),
                    "recipient_id": "rcp_1",
                    "source_wallet_id": "w_v1",
                    "external_id": "ext-resume",
                },
            ).status_code
            == 500
        )
        replayed = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("25.00"),
                "recipient_id": "rcp_1",
                "source_wallet_id": "w_v1",
                "external_id": "ext-resume",
            },
        )
        assert replayed.status_code == 201
        assert replayed.json()["execution_mode"] == "vault_submitted"

        rec_409 = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("50.00", currency="EUR", rail="sepa"),
                "recipient_id": "rcp_1",
                "external_id": "ext-409",
            },
        )
        assert rec_409.status_code == 201
        assert dict(list_tf_route.calls.last.request.url.params) == {"externalId": "ext-409"}


async def test_parse_amount_decode_jwt_and_upsert_transfer_unit(env) -> None:
    assert format_decimal(parse_amount("10.555")) == "10.555"
    assert format_decimal(parse_amount("1000")) == "1000"
    assert format_decimal(parse_amount("1.5")) == "1.5"
    assert format_decimal(parse_amount("0.000001")) == "0.000001"
    assert format_decimal(parse_amount("0")) == "0"
    assert format_decimal(parse_amount("-5")) == "0"
    assert format_decimal(parse_amount(None)) == "0"
    with pytest.raises(DueAPIError) as bad_amt:
        parse_amount("NaN")
    assert bad_amt.value.status_code == 400

    assert decode_jwt_payload("not-a-jwt") == {}
    assert decode_jwt_payload("a.!!!.c") == {}
    assert decode_jwt_payload("a.bm90LWpzb24.c") == {}

    await upsert_transfer(
        "user-1",
        {
            "id": "tf_cat_1",
            "status": "awaiting_funds",
            "source": {"currency": "USD", "amount": "100.00"},
            "destination": {"currency": "USDC", "amount": "100.00"},
        },
        direction="in",
        category="external_sweep",
    )
    updated = await upsert_transfer(
        "user-1",
        {
            "id": "tf_cat_1",
            "status": "settled",
            "source": {"currency": "USD"},
            "destination": {"currency": "JPY", "amount": "15000"},
        },
        direction="in",
    )
    assert updated["category"] == "external_sweep"
    assert updated["currency"] == "JPY"
    assert updated["amount"] == "15000"


@respx.mock
def test_get_funding_address_and_list_transfers_preloaded_sweep_map(env) -> None:
    env.set_user("user-1", "jane@example.com")
    env.seed_profile(due_account_id="acct_tf_mix", kyc_status="approved", tos_status="accepted")
    env.store["wallets"].extend(
        [
            {"id": "w_ext_1", "user_id": "user-1", "kind": "external", "address": "0xext1"},
            {"id": "w_vault_1", "user_id": "user-1", "kind": "due_vault", "address": "0xvlt1"},
            {"id": "w_other", "user_id": "user-2", "kind": "external", "address": "0xother"},
        ]
    )
    env.store["virtual_accounts"].extend(
        [
            {
                "id": "va_ext_1",
                "user_id": "user-1",
                "wallet_id": "w_ext_1",
                "due_va_id": "va_due_ext_1",
                "due_va_key": "k_ext_1",
            },
            {
                "id": "va_vault_1",
                "user_id": "user-1",
                "wallet_id": "w_vault_1",
                "due_va_id": "va_due_vault_1",
                "due_va_key": "k_vault_1",
            },
            {
                "id": "va_other_1",
                "user_id": "user-2",
                "wallet_id": "w_other",
                "due_va_id": "va_due_other_1",
                "due_va_key": "k_other_1",
            },
        ]
    )
    env.store["transfers"].extend(
        [
            {
                "id": "tx_owned_1",
                "user_id": "user-1",
                "due_transfer_id": "tf_due_fund_1",
                "direction": "out",
                "status": "awaiting_funds",
            },
            {
                "id": "tx_no_due_id",
                "user_id": "user-1",
                "due_transfer_id": None,
                "direction": "out",
                "status": "awaiting_funds",
            },
            {
                "id": "tx_other_user",
                "user_id": "user-2",
                "due_transfer_id": "tf_due_other",
                "direction": "out",
                "status": "awaiting_funds",
            },
        ]
    )

    profile_reads = 0
    fetch_many_tables: list[str] = []
    orig_fetch_one = env.sb_client.fetch_one
    orig_fetch_many = env.sb_client.fetch_many

    async def spy_fetch_one(table: str, filters: dict, *, columns: str = "*"):
        nonlocal profile_reads
        if table == "profiles":
            profile_reads += 1
        return await orig_fetch_one(table, filters, columns=columns)

    async def spy_fetch_many(table: str, *args, **kwargs):
        fetch_many_tables.append(table)
        return await orig_fetch_many(table, *args, **kwargs)

    env._monkeypatch.setattr(env.sb_client, "fetch_one", spy_fetch_one)
    env._monkeypatch.setattr(env.sb_client, "fetch_many", spy_fetch_many)

    respx.post("https://api.sandbox.due.network/v1/transfers/tf_due_fund_1/funding_address").mock(
        return_value=httpx.Response(200, json={"address": "0xfund_direct", "chain": "base"})
    )
    respx.get("https://api.sandbox.due.network/v1/transfers/tf_due_fund_1").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "tf_due_fund_1",
                "source": {"amount": "100"},
                "destination": {"amount": "77.04"},
            },
        )
    )
    respx.get("https://api.sandbox.due.network/v1/transfers").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": "tf_in_ext",
                    "status": "settled",
                    "source": {
                        "virtualAccountId": "va_due_ext_1",
                        "currency": "USD",
                        "amount": "50",
                    },
                    "destination": {"rail": "base-sepolia", "currency": "USDC", "amount": "50"},
                },
                {
                    "id": "tf_in_vault",
                    "status": "settled",
                    "source": {
                        "virtualAccountId": "va_due_vault_1",
                        "currency": "USD",
                        "amount": "80",
                    },
                    "destination": {"rail": "base-sepolia", "currency": "USDC", "amount": "80"},
                },
                {
                    "id": "tf_in_other_tenant",
                    "status": "settled",
                    "source": {
                        "virtualAccountId": "va_due_other_1",
                        "currency": "USD",
                        "amount": "90",
                    },
                    "destination": {"rail": "base-sepolia", "currency": "USDC", "amount": "90"},
                },
                {
                    "id": "tf_out_sync",
                    "status": "processing",
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "20"},
                    "destination": {"rail": "ach", "currency": "USD", "amount": "20"},
                },
            ],
        )
    )

    with TestClient(app) as client:
        ok_fund = client.post("/api/transfers/tx_owned_1/funding-address")
        assert ok_fund.status_code == 200
        assert ok_fund.json() == {
            "address": "0xfund_direct",
            "chain": "base",
            "source_amount": "100",
            "destination_amount": "77.04",
        }
        assert profile_reads == 1

        unowned_fund = client.post("/api/transfers/tx_other_user/funding-address")
        assert unowned_fund.status_code == 404
        assert unowned_fund.json()["detail"]["code"] == "transfer_not_found"

        missing_due_fund = client.post("/api/transfers/tx_no_due_id/funding-address")
        assert missing_due_fund.status_code == 409
        assert missing_due_fund.json()["detail"]["code"] == "missing_due_transfer_id"

        synced = client.get("/api/transfers?sync=true").json()["transfers"]
        by_due_id = {t["due_transfer_id"]: t for t in synced}
        assert by_due_id["tf_in_ext"]["direction"] == "in"
        assert by_due_id["tf_in_ext"]["wallet_id"] == "w_ext_1"
        assert by_due_id["tf_in_ext"]["category"] == "external_sweep"

        assert by_due_id["tf_in_vault"]["direction"] == "in"
        assert by_due_id["tf_in_vault"]["wallet_id"] == "w_vault_1"
        assert by_due_id["tf_in_vault"].get("category") != "external_sweep"

        # Another user's VA must not match user-1's preloaded sweep map
        assert by_due_id["tf_in_other_tenant"]["direction"] == "in"
        assert by_due_id["tf_in_other_tenant"].get("wallet_id") is None
        assert by_due_id["tf_in_other_tenant"].get("category") != "external_sweep"

        assert by_due_id["tf_out_sync"]["direction"] == "out"
        assert by_due_id["tf_out_sync"].get("wallet_id") is None

        # Preload executes at most 1 virtual_accounts and 1 wallets query across all transfers
        assert fetch_many_tables.count("virtual_accounts") == 1
        assert fetch_many_tables.count("wallets") == 1


@respx.mock
def test_transfer_information_requests(env) -> None:
    env.set_user("user-1", "jane@example.com")
    env.seed_profile(due_account_id="acct_rfi_1", kyc_status="approved", tos_status="accepted")
    env.store["transfers"].extend(
        [
            {
                "id": "tx_held_1",
                "user_id": "user-1",
                "due_transfer_id": "tf_held_1",
                "direction": "out",
                "status": "manual_review",
            },
            {
                "id": "tx_onchain_1",
                "user_id": "user-1",
                "due_transfer_id": "txn_chain_1",
                "direction": "in",
                "status": "payment_processed",
            },
        ]
    )

    respx.get("https://api.sandbox.due.network/v1/transfers/tf_held_1/information_requests").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": "ir_tf_1",
                    "kind": "due_diligence",
                    "status": "requested",
                    "reason": "Provide invoice for shipment",
                    "submissionId": "ksub_tf_1",
                    "submission": {"id": "ksub_tf_1", "status": "open"},
                    "createdAt": "2026-12-17T22:00:00Z",
                }
            ],
        )
    )

    with TestClient(app) as client:
        r_ok = client.get("/api/transfers/tx_held_1/information-requests")
        assert r_ok.status_code == 200
        assert r_ok.json() == {
            "information_requests": [
                {
                    "id": "ir_tf_1",
                    "kind": "due_diligence",
                    "status": "requested",
                    "reason": "Provide invoice for shipment",
                    "preset_code": None,
                    "submission_id": "ksub_tf_1",
                    "submission_status": "open",
                    "created_at": "2026-12-17T22:00:00Z",
                }
            ]
        }
        assert len(env.store["information_requests"]) == 1
        assert env.store["information_requests"][0]["due_rfi_id"] == "ir_tf_1"

        r_txn = client.get("/api/transfers/tx_onchain_1/information-requests")
        assert r_txn.status_code == 200
        assert r_txn.json() == {"information_requests": []}

        r_missing = client.get("/api/transfers/tx_unknown/information-requests")
        assert r_missing.status_code == 404
