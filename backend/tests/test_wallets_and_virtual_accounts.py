from __future__ import annotations

import httpx
import respx
from fastapi.testclient import TestClient

from tests.conftest import DUE_SANDBOX_URL, TestEnv


@respx.mock
async def test_wallets_external_promotion_sync_and_balance(
    env: TestEnv, client: TestClient
) -> None:
    user = await env.seed_profile(
        email="wallets@example.com",
        due_account_id="acct_w1",
        kyc_status="approved",
        tos_status="accepted",
    )
    env.set_user(user.id, user.email)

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

    # Removed /api/wallets/vault endpoint returns 404
    assert client.post("/api/wallets/vault").status_code == 404

    # Link first external EVM wallet -> automatically primary
    v1 = client.post(
        "/api/wallets/external",
        json={"address": "0x1111111111111111111111111111111111111111", "network_family": "evm"},
    )
    assert v1.status_code == 200
    assert v1.json()["is_primary"] is True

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

    # List wallets reads local DB only (no upstream Due sync call)
    listed = client.get("/api/wallets").json()["wallets"]
    assert {w["due_wallet_id"] for w in listed} == {"wlt_v1", "wlt_sn1", "wlt_rec"}
    assert all(w["kind"] == "external" for w in listed)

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

    # Pending VA returns empty micro-deposits until webhook populates due_va_id
    md_pending = client.get(f"/api/virtual-accounts/{created.json()['id']}/micro-deposits")
    assert md_pending.status_code == 200
    assert md_pending.json() == {"items": []}

    # Once active VA has due_va_id (e.g. via webhook), micro-deposits queries Due /v1/transactions
    active_va = await env.seed_virtual_account(
        user.id,
        wallet_id=wallet.id,
        due_va_id="va_usd_live",
        due_va_key="wlt_v1/bank_us/USD/base-sepolia/USDC/ref_live",
        status="active",
    )
    respx.get(f"{DUE_SANDBOX_URL}/v1/transactions").mock(
        return_value=httpx.Response(200, json={"items": [{"id": "txn_md_1", "amount": "0.11"}]})
    )
    md = client.get(f"/api/virtual-accounts/{active_va.id}/micro-deposits")
    assert md.status_code == 200
    assert md.json() == {"items": [{"id": "txn_md_1", "amount": "0.11"}]}

    # Invalid UUID -> 422
    assert client.get("/api/virtual-accounts/not-a-uuid").status_code == 422


async def test_wallet_promote_primary_and_delete_auto_promotes(
    env: TestEnv, client: TestClient
) -> None:
    user = await env.seed_profile(email="wmgmt@example.com")
    w1 = await env.seed_wallet(
        user.id, due_wallet_id="wlt_m1", address="0x" + "a" * 40, is_primary=True
    )
    w2 = await env.seed_wallet(
        user.id, due_wallet_id="wlt_m2", address="0x" + "b" * 40, is_primary=False
    )
    env.set_user(user.id, user.email)

    promoted = client.patch(f"/api/wallets/{w2.id}/primary")
    assert promoted.status_code == 200
    assert promoted.json()["is_primary"] is True

    deleted = client.delete(f"/api/wallets/{w2.id}")
    assert deleted.status_code == 200
    remaining = client.get("/api/wallets").json()["wallets"]
    assert len(remaining) == 1
    assert remaining[0]["id"] == str(w1.id)
    assert remaining[0]["is_primary"] is True
