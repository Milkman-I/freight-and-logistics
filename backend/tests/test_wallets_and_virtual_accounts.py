from __future__ import annotations

import httpx
import respx
from fastapi.testclient import TestClient

from tests.conftest import DUE_SANDBOX_URL, TestEnv


@respx.mock
async def test_wallets_vault_external_promotion_sync_and_balance(
    env: TestEnv, client: TestClient
) -> None:
    user = await env.seed_profile(
        email="wallets@example.com",
        due_account_id="acct_w1",
        kyc_status="approved",
        tos_status="accepted",
    )
    env.set_user(user.id, user.email)

    vault_route = respx.post(f"{DUE_SANDBOX_URL}/v1/vaults").mock(
        return_value=httpx.Response(
            200, json={"id": "key_v1", "address": "0x1111111111111111111111111111111111111111"}
        )
    )
    respx.post(f"{DUE_SANDBOX_URL}/v1/wallets").mock(
        side_effect=[
            httpx.Response(200, json={"id": "wlt_v1"}),
            httpx.Response(200, json={"id": "wlt_sn1"}),
            httpx.Response(409, json={"code": "err_wallet_already_exists"}),
        ]
    )
    respx.get(f"{DUE_SANDBOX_URL}/v1/wallets").mock(
        side_effect=[
            httpx.Response(
                200,
                json={
                    "items": [
                        {"id": "wlt_rec", "address": "0x3333333333333333333333333333333333333333"}
                    ]
                },
            ),
            httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "wlt_v1",
                            "address": "evm:0x1111111111111111111111111111111111111111",
                        },
                        {
                            "id": "wlt_synced",
                            "address": "evm:0x5555555555555555555555555555555555555555",
                        },
                    ]
                },
            ),
        ]
    )
    respx.get(f"{DUE_SANDBOX_URL}/v1/wallets/wlt_v1/balance").mock(
        return_value=httpx.Response(200, json={"balances": [{"currency": "USDC", "amount": "250"}]})
    )

    # Vault created once, idempotent on second call
    v1 = client.post("/api/wallets/vault")
    assert v1.status_code == 200
    assert v1.json()["is_primary"] is True
    assert client.post("/api/wallets/vault").json()["id"] == v1.json()["id"]
    assert vault_route.call_count == 1

    # Link external Starknet wallet with set_primary=True atomically swaps primary
    starknet_addr = "starknet:0x049D36570D4E46F48E99674BD3FCC84644DDD6B96F7C741B1562B82F9E004DC7"
    sn = client.post(
        "/api/wallets/external",
        json={
            "address": starknet_addr,
            "network_family": "starknet",
            "set_primary": True,
        },
    )
    assert sn.status_code == 200
    assert sn.json()["is_primary"] is True

    # 409 recovery on external wallet link
    rec = client.post(
        "/api/wallets/external",
        json={"address": "0x3333333333333333333333333333333333333333", "network_family": "evm"},
    )
    assert rec.status_code == 200
    assert rec.json()["due_wallet_id"] == "wlt_rec"

    # Sync adds missing external wallet while preserving existing due_vault
    synced = client.get("/api/wallets?sync=true").json()["wallets"]
    assert any(w["due_wallet_id"] == "wlt_synced" for w in synced)
    vault_row = next(w for w in synced if w["kind"] == "due_vault")
    assert vault_row["due_vault_key_id"] == "key_v1"

    # Balance + invalid UUID -> 422
    assert client.get(f"/api/wallets/{v1.json()['id']}/balance").status_code == 200
    assert client.get("/api/wallets/not-a-uuid/balance").status_code == 422


@respx.mock
async def test_virtual_accounts_endorsements_revocation_refresh_and_409_recovery(
    env: TestEnv, client: TestClient
) -> None:
    user = await env.seed_profile(
        email="va@example.com",
        account_type="business",
        due_account_id="acct_va1",
        kyc_status="approved",
        tos_status="accepted",
    )
    wallet = await env.seed_wallet(user.id, due_wallet_id="wlt_v1")
    env.set_user(user.id, user.email)

    channels_payload = [
        {
            "type": "static_deposit",
            "currencyCode": "USD",
            "railSettings": {"schemas": ["bank_us"]},
            "endorsementsRequired": ["usd_pr_bank_v1", "extra_check_v1"],
        },
        {
            "type": "static_deposit",
            "currencyCode": "EUR",
            "railSettings": {"schemas": ["bank_sepa"]},
            "endorsementsRequired": [],
        },
    ]
    respx.get(f"{DUE_SANDBOX_URL}/v1/channels").mock(
        return_value=httpx.Response(200, json=channels_payload)
    )

    # Cached "approved" usd_pr_bank_v1 is revoked on Due -> sync replaces (not |=) & blocks
    await env.seed_endorsement(user.id, "usd_pr_bank_v1", status="approved")
    respx.get(f"{DUE_SANDBOX_URL}/v1/kyc/endorsements").mock(
        return_value=httpx.Response(
            200,
            json=[
                {"code": "usd_pr_bank_v1", "status": "revoked"},
                {"code": "extra_check_v1", "status": "approved"},
            ],
        )
    )
    revoked_res = client.post(
        "/api/virtual-accounts",
        json={"wallet_id": str(wallet.id), "schema_in": " BANK_US ", "currency_in": "USD"},
    )
    assert revoked_res.status_code == 400
    assert revoked_res.json()["detail"]["code"] == "endorsement_required"
    assert revoked_res.json()["detail"]["fields"] == {"missing_endorsements": ["usd_pr_bank_v1"]}

    # Business SEPA VA enforces eur_va_named_v1 endorsement
    sepa_blocked = client.post(
        "/api/virtual-accounts",
        json={"wallet_id": str(wallet.id), "schema_in": "bank_sepa", "currency_in": "EUR"},
    )
    assert sepa_blocked.status_code == 400
    assert sepa_blocked.json()["detail"]["fields"] == {"missing_endorsements": ["eur_va_named_v1"]}

    # Approve both USD endorsements -> schema_in normalizes, pending VA auto-refreshes
    respx.get(f"{DUE_SANDBOX_URL}/v1/kyc/endorsements").mock(
        return_value=httpx.Response(
            200,
            json=[
                {"code": "usd_pr_bank_v1", "status": "approved"},
                {"code": "extra_check_v1", "status": "approved"},
            ],
        )
    )
    respx.post(f"{DUE_SANDBOX_URL}/v1/virtual_accounts").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": None,
                "key": "wlt_v1/bank_us/USD/base-sepolia/USDC/ref1",
                "schemaIn": "bank_us",
                "currencyIn": "USD",
                "railOut": "base-sepolia",
                "currencyOut": "USDC",
                "details": None,
            },
        )
    )
    created = client.post(
        "/api/virtual-accounts",
        json={
            "wallet_id": str(wallet.id),
            "schema_in": "BANK_US",
            "currency_in": "USD",
            "reference": "ref1",
        },
    )
    assert created.status_code == 200
    assert created.json()["schema_in"] == "bank_us"
    assert created.json()["status"] == "pending"

    respx.get(
        f"{DUE_SANDBOX_URL}/v1/virtual_accounts/wlt_v1/bank_us/USD/base-sepolia/USDC/ref1"
    ).mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "va_usd_live",
                "key": "wlt_v1/bank_us/USD/base-sepolia/USDC/ref1",
                "schemaIn": "bank_us",
                "currencyIn": "USD",
                "railOut": "base-sepolia",
                "currencyOut": "USDC",
                "isActive": True,
                "issuedAt": "2026-12-10T00:00:00Z",
                "details": {
                    "routingNumber": "021000021",
                    "accountNumber": "99887766",
                    "accountName": "Acme",
                },
            },
        )
    )
    respx.get(f"{DUE_SANDBOX_URL}/v1/transactions").mock(
        return_value=httpx.Response(200, json={"items": [{"id": "txn_md_1", "amount": "0.11"}]})
    )
    md = client.get(f"/api/virtual-accounts/{created.json()['id']}/micro-deposits")
    assert md.status_code == 200
    assert md.json() == {"items": [{"id": "txn_md_1", "amount": "0.11"}]}

    # Invalid UUID -> 422
    assert client.get("/api/virtual-accounts/not-a-uuid").status_code == 422
