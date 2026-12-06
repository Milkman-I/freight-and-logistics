import json

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.schemas.wallets import LinkExternalWalletRequest


def test_link_external_wallet_schema_validation() -> None:
    evm = LinkExternalWalletRequest(
        address="evm:0xAABBCCDD11223344556677889900AABBCCDD1122",
        network_family="evm",
    )
    assert evm.address == "0xaabbccdd11223344556677889900aabbccdd1122"

    # Starknet validation must work even when address comes before network_family
    sn = LinkExternalWalletRequest(
        address="starknet:0x049D36570D4E46F48E99674BD3FCC84644DDD6B96F7C741B1562B82F9E004DC7",
        network_family="starknet",
    )
    assert sn.address == "0x049d36570d4e46f48e99674bd3fcc84644ddd6b96f7c741b1562b82f9e004dc7"

    sn_short = LinkExternalWalletRequest(address="0x123ABC", network_family="starknet")
    assert sn_short.address == "0x123abc"

    with pytest.raises(ValidationError):
        LinkExternalWalletRequest(address="0x123", network_family="evm")
    with pytest.raises(ValidationError):
        LinkExternalWalletRequest(address="not-hex", network_family="starknet")


@respx.mock
def test_wallets_vault_external_balance_and_isolation(env) -> None:
    env.set_user("user-1", "jane@example.com")
    env.seed_profile(due_account_id="acct_w1", kyc_status="approved", tos_status="accepted")

    vault_route = respx.post("https://api.sandbox.due.network/v1/vaults").mock(
        return_value=httpx.Response(
            200,
            json={"id": "key_v1", "address": "0x1111111111111111111111111111111111111111"},
        )
    )
    wallet_route = respx.post("https://api.sandbox.due.network/v1/wallets").mock(
        side_effect=[
            httpx.Response(200, json={"id": "wlt_v1"}),
            httpx.Response(200, json={"id": "wlt_sn1"}),
        ]
    )
    respx.get("https://api.sandbox.due.network/v1/wallets/wlt_v1/balance").mock(
        return_value=httpx.Response(200, json={"balances": [{"currency": "USDC", "amount": "250"}]})
    )

    with TestClient(app) as client:
        # Vault provisioned once, idempotent on second call
        v1 = client.post("/api/wallets/vault")
        assert v1.status_code == 200
        assert v1.json()["is_primary"] is True
        v1_again = client.post("/api/wallets/vault")
        assert v1_again.status_code == 200
        assert v1_again.json()["id"] == v1.json()["id"]
        assert vault_route.call_count == 1

        # External Starknet wallet with set_primary=True demotes vault primary flag
        sn_addr = "starknet:0x049D36570D4E46F48E99674BD3FCC84644DDD6B96F7C741B1562B82F9E004DC7"
        ext_sn = client.post(
            "/api/wallets/external",
            json={
                "address": sn_addr,
                "network_family": "starknet",
                "set_primary": True,
            },
        )
        assert ext_sn.status_code == 200
        assert ext_sn.json()["network_family"] == "starknet"
        assert ext_sn.json()["is_primary"] is True
        assert wallet_route.call_count == 2

        # Duplicate external address returns existing without calling Due
        ext_dup = client.post(
            "/api/wallets/external",
            json={
                "address": "0x049d36570d4e46f48e99674bd3fcc84644ddd6b96f7c741b1562b82f9e004dc7",
                "network_family": "starknet",
            },
        )
        assert ext_dup.status_code == 200
        assert ext_dup.json()["id"] == ext_sn.json()["id"]
        assert wallet_route.call_count == 2

        # Invalid address -> 422
        assert (
            client.post(
                "/api/wallets/external", json={"address": "bad", "network_family": "evm"}
            ).status_code
            == 422
        )

        listed = client.get("/api/wallets").json()["wallets"]
        assert len(listed) == 2
        vault_row = next(w for w in listed if w["kind"] == "due_vault")
        assert vault_row["is_primary"] is False

        # Balance check
        bal = client.get(f"/api/wallets/{v1.json()['id']}/balance")
        assert bal.status_code == 200
        assert bal.json()["balances"][0]["amount"] == "250"

        # Unlinked wallet -> 409 wallet_not_linked
        env.store["wallets"].append(
            {
                "id": "w_unlinked",
                "user_id": "user-1",
                "kind": "external",
                "due_wallet_id": None,
                "address": "0x9999999999999999999999999999999999999999",
                "network_family": "evm",
                "is_primary": False,
            }
        )
        assert (
            client.get("/api/wallets/w_unlinked/balance").json()["detail"]["code"]
            == "wallet_not_linked"
        )

        # Cross-user wallet access -> 404
        env.store["wallets"].append(
            {
                "id": "w_other",
                "user_id": "user-2",
                "kind": "external",
                "due_wallet_id": "wlt_other",
                "address": "0x8888888888888888888888888888888888888888",
            }
        )
        assert client.get("/api/wallets/w_other/balance").status_code == 404


@respx.mock
def test_virtual_accounts_endorsement_named_eur_sync_refresh_and_delete(env) -> None:
    env.set_user("user-1", "jane@example.com")
    env.seed_profile(due_account_id="acct_va1", kyc_status="approved", tos_status="accepted")
    env.store["wallets"].append(
        {
            "id": "w_1",
            "user_id": "user-1",
            "kind": "due_vault",
            "due_wallet_id": "wlt_v1",
            "address": "0x1111111111111111111111111111111111111111",
            "network_family": "evm",
            "is_primary": True,
        }
    )

    respx.get("https://api.sandbox.due.network/v1/channels").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "type": "static_deposit",
                    "currencyCode": "EUR",
                    "railSettings": {"schemas": ["bank_sepa"]},
                    "endorsementsRequired": ["eur_va_named_v1"],
                }
            ],
        )
    )

    with TestClient(app) as client:
        # 0. Unavailable channel for account country -> 400 channel_not_available
        unavail = client.post(
            "/api/virtual-accounts",
            json={
                "wallet_id": "w_1",
                "schema_in": "bank_us",
                "currency_in": "usd",
                "currency_out": "usdc",
            },
        )
        assert unavail.status_code == 400
        assert unavail.json()["detail"]["code"] == "channel_not_available"

        # 1. Missing required endorsement -> 400 endorsement_required
        missing_end = client.post(
            "/api/virtual-accounts",
            json={
                "wallet_id": "w_1",
                "schema_in": "bank_sepa",
                "currency_in": "eur",
                "currency_out": "eurc",
            },
        )
        assert missing_end.status_code == 400
        assert missing_end.json()["detail"]["code"] == "endorsement_required"
        assert missing_end.json()["detail"]["fields"]["missing_endorsements"] == ["eur_va_named_v1"]

        # 2. Approve endorsement and create Named EUR VA (initially pending details=None)
        env.store["endorsements"].append(
            {"user_id": "user-1", "code": "eur_va_named_v1", "status": "approved"}
        )
        va_create_route = respx.post("https://api.sandbox.due.network/v1/virtual_accounts").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": "va_eur_1",
                    "key": "wlt_v1/bank_sepa/EUR/base-sepolia/EURC/ref1",
                    "destination": "wlt_v1",
                    "schemaIn": "bank_sepa",
                    "currencyIn": "EUR",
                    "railOut": "base-sepolia",
                    "currencyOut": "EURC",
                    "reference": "ref1",
                    "details": None,
                    "isActive": True,
                },
            )
        )
        created = client.post(
            "/api/virtual-accounts",
            json={
                "wallet_id": "w_1",
                "schema_in": "bank_sepa",
                "currency_in": "eur",
                "currency_out": "eurc",
            },
        )
        assert created.status_code == 200
        va_row = created.json()
        assert va_row["status"] == "pending"
        assert (
            json.loads(va_create_route.calls.last.request.content.decode("utf-8"))["railOut"]
            == "base-sepolia"
        )

        # 3. Idempotent re-creation does NOT call POST /v1/virtual_accounts again
        dup = client.post(
            "/api/virtual-accounts",
            json={
                "wallet_id": "w_1",
                "schema_in": "bank_sepa",
                "currency_in": "eur",
                "currency_out": "eurc",
            },
        )
        assert dup.status_code == 200 and dup.json()["id"] == va_row["id"]
        assert va_create_route.call_count == 1

        # 4. GET /{id} auto-refreshes when details is None -> named IBAN active
        respx.get(
            "https://api.sandbox.due.network/v1/virtual_accounts/wlt_v1/bank_sepa/EUR/base-sepolia/EURC/ref1"
        ).mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": "va_eur_1",
                    "key": "wlt_v1/bank_sepa/EUR/base-sepolia/EURC/ref1",
                    "destination": "wlt_v1",
                    "schemaIn": "bank_sepa",
                    "currencyIn": "EUR",
                    "railOut": "base-sepolia",
                    "currencyOut": "EURC",
                    "reference": "ref1",
                    "details": {
                        "IBAN": "DE89370400440532013000",
                        "bankName": "Banking Circle",
                        "firstName": "Jane",
                        "lastName": "Doe",
                    },
                    "isActive": True,
                },
            )
        )
        refreshed = client.get(f"/api/virtual-accounts/{va_row['id']}")
        assert refreshed.status_code == 200
        r_data = refreshed.json()
        assert r_data["status"] == "active"
        assert r_data["iban"] == "DE89370400440532013000"
        assert r_data["beneficiary_name"] == "Jane Doe"
        assert r_data["is_named"] is True

        # 5. List with ?sync=true brings Due Network S.L. unnamed VA -> is_named=False
        respx.get("https://api.sandbox.due.network/v1/virtual_accounts/list").mock(
            return_value=httpx.Response(
                200,
                json=[
                    {
                        "id": "va_pooled_1",
                        "key": "wlt_v1/bank_sepa/EUR/base-sepolia/EURC/pooled",
                        "destination": "wlt_v1",
                        "schemaIn": "bank_sepa",
                        "currencyIn": "EUR",
                        "railOut": "base-sepolia",
                        "currencyOut": "EURC",
                        "details": {"accountName": "Due Network S.L.", "iban": "LU123"},
                        "isActive": True,
                    }
                ],
            )
        )
        synced = client.get("/api/virtual-accounts?sync=true").json()["accounts"]
        pooled = next(a for a in synced if a["due_va_id"] == "va_pooled_1")
        assert pooled["is_named"] is False

        # 6. Micro-deposits lookup & DELETE virtual account
        respx.get("https://api.sandbox.due.network/v1/transactions").mock(
            return_value=httpx.Response(200, json={"items": [{"id": "txn_md_1", "amount": "0.01"}]})
        )
        md = client.get(f"/api/virtual-accounts/{va_row['id']}/micro-deposits")
        assert md.status_code == 200
        assert md.json()["items"][0]["id"] == "txn_md_1"

        respx.delete(
            "https://api.sandbox.due.network/v1/virtual_accounts/wlt_v1/bank_sepa/EUR/base-sepolia/EURC/ref1"
        ).mock(return_value=httpx.Response(204))
        deleted = client.delete(f"/api/virtual-accounts/{va_row['id']}")
        assert deleted.status_code == 200
        assert deleted.json()["status"] == "failed"

        # 7. Cross-user VA 404
        env.store["virtual_accounts"].append(
            {
                "id": "va_other",
                "user_id": "user-2",
                "due_va_key": "other_key",
                "status": "active",
            }
        )
        assert client.get("/api/virtual-accounts/va_other").status_code == 404
