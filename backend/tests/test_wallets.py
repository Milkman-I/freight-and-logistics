import contextlib

import httpx
import respx
from fastapi.testclient import TestClient
from postgrest.exceptions import APIError

from app.main import app


@respx.mock
def test_wallets_vault_external_promotion_balance_and_recovery(env) -> None:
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
            httpx.Response(409, json={"message": "wallet already linked"}),
        ]
    )
    respx.get("https://api.sandbox.due.network/v1/wallets").mock(
        return_value=httpx.Response(
            200,
            json=[{"id": "wlt_rec_evm", "address": "0x3333333333333333333333333333333333333333"}],
        )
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
            json={"address": sn_addr, "network_family": "starknet", "set_primary": True},
        )
        assert ext_sn.status_code == 200
        assert ext_sn.json()["is_primary"] is True

        # Re-linking existing EVM vault address with set_primary=True promotes it back!
        relink_vault = client.post(
            "/api/wallets/external",
            json={
                "address": "0x1111111111111111111111111111111111111111",
                "network_family": "evm",
                "set_primary": True,
            },
        )
        assert relink_vault.status_code == 200
        assert relink_vault.json()["is_primary"] is True
        assert wallet_route.call_count == 2

        # 409 Due wallet recovery
        rec_evm = client.post(
            "/api/wallets/external",
            json={
                "address": "0x3333333333333333333333333333333333333333",
                "network_family": "evm",
            },
        )
        assert rec_evm.status_code == 200
        assert rec_evm.json()["due_wallet_id"] == "wlt_rec_evm"

        # Balance & unlinked wallet -> 409
        assert client.get(f"/api/wallets/{v1.json()['id']}/balance").status_code == 200
        env.store["wallets"].append(
            {
                "id": "w_unlinked",
                "user_id": "user-1",
                "kind": "external",
                "due_wallet_id": None,
                "address": "0x9999999999999999999999999999999999999999",
                "network_family": "evm",
            }
        )
        assert client.get("/api/wallets/w_unlinked/balance").status_code == 409

        # Sync wallets from Due reconciles missing wallets without overwriting due_vault
        respx.get("https://api.sandbox.due.network/v1/wallets").mock(
            return_value=httpx.Response(
                200,
                json=[
                    {"id": "wlt_v1", "address": "evm:0x1111111111111111111111111111111111111111"},
                    {
                        "id": "wlt_synced_new",
                        "address": "evm:0x5555555555555555555555555555555555555555",
                    },
                ],
            )
        )
        synced = client.get("/api/wallets?sync=true").json()["wallets"]
        assert any(w.get("due_wallet_id") == "wlt_synced_new" for w in synced)
        vault_row = next(w for w in synced if w["kind"] == "due_vault")
        assert vault_row["due_vault_key_id"] == "key_v1"


@respx.mock
async def test_vault_23505_race_and_primary_rollback(env) -> None:
    from app.core.auth import CurrentUser
    from app.schemas.wallets import LinkExternalWalletRequest
    from app.services.wallets import create_vault_wallet, link_external_wallet

    env.seed_profile(due_account_id="acct_race", kyc_status="approved", tos_status="accepted")
    user = CurrentUser(id="user-1", email="jane@example.com")

    # Simulate 23505 race on vault upsert
    respx.post("https://api.sandbox.due.network/v1/vaults").mock(
        return_value=httpx.Response(
            200,
            json={"id": "key_race", "address": "0x1111111111111111111111111111111111111111"},
        )
    )
    respx.post("https://api.sandbox.due.network/v1/wallets").mock(
        return_value=httpx.Response(200, json={"id": "wlt_race"})
    )

    orig_upsert = env.sb_client.upsert_one

    async def race_upsert(table: str, row: dict, *, on_conflict: str):
        if table == "wallets" and row.get("kind") == "due_vault":
            env.store["wallets"].append({"id": "w_winner", **row})
            raise APIError({"message": "duplicate key", "code": "23505"})
        return await orig_upsert(table, row, on_conflict=on_conflict)

    env._monkeypatch.setattr(env.sb_client, "upsert_one", race_upsert)
    won = await create_vault_wallet(user)
    assert won["id"] == "w_winner"

    # Simulate upsert failure during set_primary=True -> previous primary restored
    async def fail_external_upsert(table: str, row: dict, *, on_conflict: str):
        raise RuntimeError("db write failed")

    env._monkeypatch.setattr(env.sb_client, "upsert_one", fail_external_upsert)
    respx.post("https://api.sandbox.due.network/v1/wallets").mock(
        return_value=httpx.Response(200, json={"id": "wlt_fail"})
    )
    with contextlib.suppress(RuntimeError):
        await link_external_wallet(
            user,
            LinkExternalWalletRequest(
                address="0x4444444444444444444444444444444444444444",
                network_family="evm",
                set_primary=True,
            ),
        )
    assert env.store["wallets"][0]["is_primary"] is True
