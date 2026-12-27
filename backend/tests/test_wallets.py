from uuid import UUID, uuid4

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.core.errors import DueAPIError
from app.db.wallets import list_user_wallets, save_wallet
from app.main import app
from app.schemas.auth import CurrentUser
from app.schemas.wallets import LinkExternalWalletRequest
from app.services.wallets import create_vault_wallet, link_external_wallet
from tests.conftest import TestEnv


@respx.mock
async def test_wallets_vault_external_promotion_balance_and_recovery(env: TestEnv) -> None:
    profile = await env.seed_profile(
        email="jane@example.com",
        due_account_id="acct_w1",
        kyc_status="approved",
        tos_status="accepted",
    )
    env.set_user(profile.id, profile.email)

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
    # Paginated 409 recovery: target wallet lives on page 2
    respx.get("https://api.sandbox.due.network/v1/wallets").mock(
        side_effect=[
            httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "wlt_other",
                            "address": "0x2222222222222222222222222222222222222222",
                        }
                    ],
                    "next": "cursor_2",
                },
            ),
            httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "wlt_rec_evm",
                            "address": "0x3333333333333333333333333333333333333333",
                        }
                    ]
                },
            ),
        ]
    )
    respx.get("https://api.sandbox.due.network/v1/wallets/wlt_v1/balance").mock(
        return_value=httpx.Response(200, json={"balances": [{"currency": "USDC", "amount": "250"}]})
    )

    unlinked_wallet = await env.seed_wallet(
        profile.id,
        kind="external",
        due_wallet_id=None,
        address="0x9999999999999999999999999999999999999999",
        network_family="evm",
        is_primary=False,
    )

    with TestClient(app) as client:
        # Vault provisioned once, idempotent on second call (not primary since unlinked exists)
        v1 = client.post("/api/wallets/vault")
        assert v1.status_code == 200
        assert UUID(v1.json()["id"])
        assert v1.json()["kind"] == "due_vault"
        assert v1.json()["due_vault_key_id"] == "key_v1"

        v1_again = client.post("/api/wallets/vault")
        assert v1_again.status_code == 200
        assert v1_again.json()["id"] == v1.json()["id"]
        assert vault_route.call_count == 1

        # External Starknet wallet with set_primary=True becomes primary
        sn_addr = "starknet:0x049D36570D4E46F48E99674BD3FCC84644DDD6B96F7C741B1562B82F9E004DC7"
        ext_sn = client.post(
            "/api/wallets/external",
            json={"address": sn_addr, "network_family": "starknet", "set_primary": True},
        )
        assert ext_sn.status_code == 200
        assert ext_sn.json()["is_primary"] is True

        # Re-linking existing EVM vault address with set_primary=True promotes it atomically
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

        # 409 Due wallet recovery finds wallet across paginated pages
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
        assert client.get(f"/api/wallets/{unlinked_wallet.id}/balance").status_code == 409

        # Sync wallets from Due reconciles missing wallets, ignores malformed addresses,
        # and does not overwrite existing due_vault records
        respx.get("https://api.sandbox.due.network/v1/wallets").mock(
            return_value=httpx.Response(
                200,
                json=[
                    {"id": "wlt_v1", "address": "evm:0x1111111111111111111111111111111111111111"},
                    {"id": "wlt_bad_addr", "address": "not-a-valid-address"},
                    {
                        "id": "wlt_synced_new",
                        "address": "evm:0x5555555555555555555555555555555555555555",
                    },
                ],
            )
        )
        synced = client.get("/api/wallets?sync=true").json()["wallets"]
        assert any(w.get("due_wallet_id") == "wlt_synced_new" for w in synced)
        assert not any(w.get("due_wallet_id") == "wlt_bad_addr" for w in synced)
        vault_row = next(w for w in synced if w["kind"] == "due_vault")
        assert vault_row["due_vault_key_id"] == "key_v1"


@respx.mock
async def test_vault_db_conflict_race_and_atomic_primary_rollback(env: TestEnv) -> None:
    profile = await env.seed_profile(
        email="race@example.com",
        due_account_id="acct_race",
        kyc_status="approved",
        tos_status="accepted",
    )
    user = CurrentUser(id=profile.id, email=profile.email)

    respx.post("https://api.sandbox.due.network/v1/vaults").mock(
        return_value=httpx.Response(
            200,
            json={"id": "key_race", "address": "0x1111111111111111111111111111111111111111"},
        )
    )
    respx.post("https://api.sandbox.due.network/v1/wallets").mock(
        return_value=httpx.Response(200, json={"id": "wlt_race"})
    )

    winner_id = uuid4()

    async def race_save_wallet(**kwargs: object):
        if kwargs.get("kind") == "due_vault":
            await env.seed_wallet(
                profile.id,
                wallet_id=winner_id,
                kind="due_vault",
                due_wallet_id="wlt_race_winner",
                due_vault_key_id="key_race_winner",
                address="0x1111111111111111111111111111111111111111",
                network_family="evm",
                is_primary=True,
            )
            raise DueAPIError(409, "db_conflict", "Unique constraint violation.")
        return await save_wallet(**kwargs)  # type: ignore[arg-type]

    env._monkeypatch.setattr("app.services.wallets.save_wallet", race_save_wallet)
    won = await create_vault_wallet(user, due=env.due_client, settings=env.settings)
    assert won.id == winner_id
    assert won.is_primary is True

    # Simulate save_wallet failure during set_primary=True -> previous primary stays intact
    async def fail_external_save(**_kwargs: object):
        raise DueAPIError(500, "db_error", "Simulated database failure.")

    env._monkeypatch.setattr("app.services.wallets.save_wallet", fail_external_save)
    respx.post("https://api.sandbox.due.network/v1/wallets").mock(
        return_value=httpx.Response(200, json={"id": "wlt_fail"})
    )
    with pytest.raises(DueAPIError):
        await link_external_wallet(
            user,
            LinkExternalWalletRequest(
                address="0x4444444444444444444444444444444444444444",
                network_family="evm",
                set_primary=True,
            ),
            due=env.due_client,
        )

    wallets_after = await list_user_wallets(profile.id)
    assert len(wallets_after) == 1
    assert wallets_after[0].id == winner_id
    assert wallets_after[0].is_primary is True


@respx.mock
async def test_vault_primary_conflict_retries_non_primary(env: TestEnv) -> None:
    profile = await env.seed_profile(
        email="race2@example.com",
        due_account_id="acct_race2",
        kyc_status="approved",
        tos_status="accepted",
    )
    user = CurrentUser(id=profile.id, email=profile.email)

    respx.post("https://api.sandbox.due.network/v1/vaults").mock(
        return_value=httpx.Response(
            200,
            json={"id": "key_race2", "address": "0x7777777777777777777777777777777777777777"},
        )
    )
    respx.post("https://api.sandbox.due.network/v1/wallets").mock(
        return_value=httpx.Response(200, json={"id": "wlt_race2"})
    )

    calls: list[bool] = []

    async def primary_race_save(**kwargs: object):
        make_primary = bool(kwargs.get("make_primary"))
        calls.append(make_primary)
        if make_primary:
            await env.seed_wallet(
                profile.id,
                kind="external",
                due_wallet_id="wlt_concurrent_ext",
                address="0x8888888888888888888888888888888888888888",
                is_primary=True,
            )
            raise DueAPIError(409, "db_conflict", "Primary wallet already exists.")
        return await save_wallet(**kwargs)  # type: ignore[arg-type]

    env._monkeypatch.setattr("app.services.wallets.save_wallet", primary_race_save)
    vault = await create_vault_wallet(user, due=env.due_client, settings=env.settings)
    assert calls == [True, False]
    assert vault.kind == "due_vault"
    assert vault.is_primary is False
