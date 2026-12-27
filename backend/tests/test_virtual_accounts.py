from uuid import UUID

import httpx
import respx
from fastapi.testclient import TestClient

from app.db.compliance import list_user_endorsements, save_endorsement
from app.db.profiles import get_profile
from app.db.virtual_accounts import get_user_virtual_account, list_user_virtual_accounts
from app.main import app
from tests.conftest import TestEnv


@respx.mock
async def test_virtual_accounts_endorsements_named_async_sync_and_recovery(env: TestEnv) -> None:
    profile = await env.seed_profile(
        email="jane@example.com",
        due_account_id="acct_va1",
        kyc_status="approved",
        tos_status="accepted",
    )
    env.set_user(profile.id, profile.email)
    w_v1 = await env.seed_wallet(
        profile.id,
        kind="due_vault",
        due_wallet_id="wlt_v1",
        due_vault_key_id="key_v1",
        address="0x1111111111111111111111111111111111111111",
        is_primary=True,
    )
    w_unlinked = await env.seed_wallet(
        profile.id,
        kind="external",
        due_wallet_id=None,
        address="0x9999999999999999999999999999999999999999",
    )

    channels_payload = [
        {
            "type": "static_deposit",
            "currencyCode": "USD",
            "railSettings": {"schemas": ["bank_us"]},
            "endorsementsRequired": ["usd_pr_bank_v1"],
        },
        {
            "type": "static_deposit",
            "currencyCode": "EUR",
            "railSettings": {"schemas": ["bank_sepa"]},
            "endorsementsRequired": [],
        },
    ]
    respx.get("https://api.sandbox.due.network/v1/channels").mock(
        return_value=httpx.Response(200, json=channels_payload)
    )
    respx.get("https://api.sandbox.due.network/v1/kyc/endorsements").mock(
        return_value=httpx.Response(200, json=[{"code": "usd_pr_bank_v1", "status": "requested"}])
    )

    with TestClient(app) as client:
        # Unlinked wallet -> 409
        assert (
            client.post(
                "/api/virtual-accounts",
                json={
                    "wallet_id": str(w_unlinked.id),
                    "schema_in": "bank_sepa",
                    "currency_in": "EUR",
                },
            ).status_code
            == 409
        )

        # Unavailable channel -> 400
        bad_ch = client.post(
            "/api/virtual-accounts",
            json={"wallet_id": str(w_v1.id), "schema_in": "bank_uk", "currency_in": "GBP"},
        )
        assert bad_ch.status_code == 400
        assert bad_ch.json()["detail"]["code"] == "channel_not_available"

        # Missing endorsement -> 400
        no_end = client.post(
            "/api/virtual-accounts",
            json={"wallet_id": str(w_v1.id), "schema_in": "bank_us", "currency_in": "USD"},
        )
        assert no_end.status_code == 400
        assert no_end.json()["detail"]["fields"] == {"missing_endorsements": ["usd_pr_bank_v1"]}

        # Approve endorsement -> uppercase "BANK_US" normalizes cleanly & creates pending VA
        await save_endorsement(user_id=profile.id, code="usd_pr_bank_v1", status="approved")
        respx.post("https://api.sandbox.due.network/v1/virtual_accounts").mock(
            side_effect=[
                httpx.Response(
                    200,
                    json={
                        "id": None,
                        "key": "wlt_v1/bank_us/USD/base-sepolia/USDC/ref_usd",
                        "schemaIn": "bank_us",
                        "currencyIn": "USD",
                        "railOut": "base-sepolia",
                        "currencyOut": "USDC",
                        "details": None,
                    },
                ),
                httpx.Response(
                    200,
                    json={
                        "id": "va_eur_1",
                        "key": "wlt_v1/bank_sepa/EUR/base-sepolia/EURC/ref_eur",
                        "schemaIn": "bank_sepa",
                        "currencyIn": "EUR",
                        "railOut": "base-sepolia",
                        "currencyOut": "EURC",
                        "details": {"IBAN": "DE89VA1", "accountName": "Jane Doe"},
                    },
                ),
            ]
        )

        usd_va = client.post(
            "/api/virtual-accounts",
            json={
                "wallet_id": str(w_v1.id),
                "schema_in": " BANK_US ",
                "currency_in": " usd ",
                "reference": "ref_usd",
            },
        )
        assert usd_va.status_code == 200
        assert usd_va.json()["schema_in"] == "bank_us"
        assert usd_va.json()["currency_in"] == "USD"
        assert usd_va.json()["status"] == "pending"

        # Micro-deposits on pending VA auto-refreshes; when still no due_va_id -> {"items": []}
        respx.get(
            "https://api.sandbox.due.network/v1/virtual_accounts/wlt_v1/bank_us/USD/base-sepolia/USDC/ref_usd"
        ).mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": None,
                    "key": "wlt_v1/bank_us/USD/base-sepolia/USDC/ref_usd",
                    "schemaIn": "bank_us",
                    "currencyIn": "USD",
                    "railOut": "base-sepolia",
                    "currencyOut": "USDC",
                    "details": None,
                },
            )
        )
        assert client.get(f"/api/virtual-accounts/{usd_va.json()['id']}/micro-deposits").json() == {
            "items": []
        }

        # Named EUR VA
        eur_va = client.post(
            "/api/virtual-accounts",
            json={
                "wallet_id": str(w_v1.id),
                "schema_in": "bank_sepa",
                "currency_in": "EUR",
                "currency_out": "EURC",
                "reference": "ref_eur",
            },
        )
        assert eur_va.status_code == 200
        assert eur_va.json()["status"] == "active"
        assert eur_va.json()["is_named"] is True

        # Multiple active VAs matching same tuple must reuse cleanly without error
        await env.seed_virtual_account(
            profile.id,
            wallet_id=w_v1.id,
            due_va_key="k_eur_2",
            schema_in="bank_sepa",
            currency_in="EUR",
            rail_out="base-sepolia",
            currency_out="EURC",
            status="active",
        )
        reused = client.post(
            "/api/virtual-accounts",
            json={
                "wallet_id": str(w_v1.id),
                "schema_in": "bank_sepa",
                "currency_in": "EUR",
                "currency_out": "EURC",
            },
        )
        assert reused.status_code == 200
        assert reused.json()["id"] == eur_va.json()["id"]

        # Sync list detects Due-named ("Due Network S.L.") as is_named=False
        respx.get("https://api.sandbox.due.network/v1/virtual_accounts/list").mock(
            return_value=httpx.Response(
                200,
                json=[
                    {
                        "id": "va_pooled",
                        "key": "wlt_v1/bank_sepa/EUR/base-sepolia/EURC/pooled",
                        "destination": "wlt_v1",
                        "schemaIn": "bank_sepa",
                        "currencyIn": "EUR",
                        "railOut": "base-sepolia",
                        "currencyOut": "EURC",
                        "details": {"IBAN": "DE89POOLED", "accountName": "Due Network S.L."},
                    }
                ],
            )
        )
        synced = client.get("/api/virtual-accounts?sync=true").json()["accounts"]
        pooled = next(a for a in synced if a.get("due_va_id") == "va_pooled")
        assert pooled["is_named"] is False

        # 409 recovery on create_virtual_account
        respx.post("https://api.sandbox.due.network/v1/virtual_accounts").mock(
            return_value=httpx.Response(409, json={"message": "virtual account already exists"})
        )
        respx.get("https://api.sandbox.due.network/v1/virtual_accounts/list").mock(
            return_value=httpx.Response(
                200,
                json=[
                    {
                        "id": "va_rec_409",
                        "key": "wlt_v1/bank_sepa/EUR/base-sepolia/USDC/rec409",
                        "destination": "wlt_v1",
                        "schemaIn": "bank_sepa",
                        "currencyIn": "EUR",
                        "railOut": "base-sepolia",
                        "currencyOut": "USDC",
                        "details": {"IBAN": "DE89REC409", "accountName": "Jane Doe"},
                    }
                ],
            )
        )
        rec = client.post(
            "/api/virtual-accounts",
            json={
                "wallet_id": str(w_v1.id),
                "schema_in": "bank_sepa",
                "currency_in": "EUR",
                "currency_out": "USDC",
            },
        )
        assert rec.status_code == 200
        assert rec.json()["due_va_id"] == "va_rec_409"


@respx.mock
async def test_revoked_endorsement_on_due_sync_fails_va_creation(env: TestEnv) -> None:
    profile = await env.seed_profile(
        email="revoked@example.com",
        due_account_id="acct_revoked",
        kyc_status="approved",
        tos_status="accepted",
    )
    env.set_user(profile.id, profile.email)
    wallet = await env.seed_wallet(
        profile.id,
        kind="due_vault",
        due_wallet_id="wlt_rev1",
        address="0x1111111111111111111111111111111111111111",
        is_primary=True,
    )
    # Local cache claims usd_pr_bank_v1 is approved while a second endorsement is missing
    await save_endorsement(user_id=profile.id, code="usd_pr_bank_v1", status="approved")

    respx.get("https://api.sandbox.due.network/v1/channels").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "type": "static_deposit",
                    "currencyCode": "USD",
                    "railSettings": {"schemas": ["bank_us"]},
                    "endorsementsRequired": ["usd_pr_bank_v1", "usd_extra_v1"],
                }
            ],
        )
    )
    # Due sync reports usd_pr_bank_v1 was REVOKED and usd_extra_v1 is approved
    respx.get("https://api.sandbox.due.network/v1/kyc/endorsements").mock(
        return_value=httpx.Response(
            200,
            json=[
                {"code": "usd_pr_bank_v1", "status": "revoked"},
                {"code": "usd_extra_v1", "status": "approved"},
            ],
        )
    )

    with TestClient(app) as client:
        res = client.post(
            "/api/virtual-accounts",
            json={"wallet_id": str(wallet.id), "schema_in": "bank_us", "currency_in": "USD"},
        )
        assert res.status_code == 400
        assert res.json()["detail"]["code"] == "endorsement_required"
        assert res.json()["detail"]["fields"] == {"missing_endorsements": ["usd_pr_bank_v1"]}


@respx.mock
async def test_fallback_to_full_channels_returns_missing_endorsement(env: TestEnv) -> None:
    profile = await env.seed_profile(
        email="biz@example.com",
        due_account_id="acct_biz_1",
        account_type="business",
        kyc_status="approved",
        tos_status="accepted",
    )
    env.set_user(profile.id, profile.email)
    w_biz = await env.seed_wallet(
        profile.id,
        kind="due_vault",
        due_wallet_id="wlt_biz_1",
        due_vault_key_id="key_biz_1",
        address="0x1111111111111111111111111111111111111111",
    )

    def channels_side_effect(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("onlyAvailable") == "true":
            return httpx.Response(200, json=[])
        return httpx.Response(
            200,
            json=[
                {
                    "type": "static_deposit",
                    "accountType": "business",
                    "currencyCode": "USD",
                    "railSettings": {"schemas": ["bank_us"]},
                    "endorsementsRequired": ["usd_pr_bank_v1"],
                }
            ],
        )

    respx.get("https://api.sandbox.due.network/v1/channels").mock(side_effect=channels_side_effect)
    respx.get("https://api.sandbox.due.network/v1/kyc/endorsements").mock(
        return_value=httpx.Response(200, json=[{"code": "usd_pr_bank_v1", "status": "requested"}])
    )

    with TestClient(app) as client:
        res = client.post(
            "/api/virtual-accounts",
            json={"wallet_id": str(w_biz.id), "schema_in": "bank_us", "currency_in": "USD"},
        )
        assert res.status_code == 400
        assert res.json()["detail"]["code"] == "endorsement_required"
        assert res.json()["detail"]["fields"] == {"missing_endorsements": ["usd_pr_bank_v1"]}


@respx.mock
async def test_create_virtual_account_syncs_approved_endorsement_from_due(env: TestEnv) -> None:
    profile = await env.seed_profile(
        email="jane@example.com",
        due_account_id="acct_sync_va",
        account_type="individual",
    )
    env.set_user(profile.id, profile.email)
    w_sync = await env.seed_wallet(
        profile.id,
        kind="due_vault",
        due_wallet_id="wlt_sync_1",
        address="0x1111111111111111111111111111111111111111",
        network_family="evm",
        is_primary=True,
    )

    respx.get("https://api.sandbox.due.network/v1/channels").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "type": "static_deposit",
                    "accountType": "individual",
                    "currencyCode": "USD",
                    "railSettings": {"schemas": ["bank_us"]},
                    "endorsementsRequired": ["usd_pr_bank_v1"],
                }
            ],
        )
    )
    respx.get("https://api.sandbox.due.network/v1/kyc/endorsements").mock(
        return_value=httpx.Response(200, json=[{"code": "usd_pr_bank_v1", "status": "approved"}])
    )
    respx.post("https://api.sandbox.due.network/v1/virtual_accounts").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "va_sync_1",
                "key": "k_sync_1",
                "schemaIn": "bank_us",
                "currencyIn": "USD",
                "railOut": "base-sepolia",
                "currencyOut": "USDC",
                "details": {
                    "routingNumber": "123456789",
                    "accountNumber": "987654321",
                    "bankName": "Zenus",
                },
            },
        )
    )

    with TestClient(app) as client:
        res = client.post(
            "/api/virtual-accounts",
            json={"wallet_id": str(w_sync.id), "schema_in": "bank_us", "currency_in": "USD"},
        )
        assert res.status_code == 200
        assert res.json()["status"] == "active"

        endorsements = await list_user_endorsements(profile.id)
        assert len(endorsements) == 1
        assert endorsements[0].status == "approved"


def test_va_not_marked_active_until_really_issued_with_bank_details() -> None:
    from app.utils.due_mappers import extract_va_fields

    base = {
        "schemaIn": "bank_mena",
        "currencyIn": "AED",
        "railOut": "base-sepolia",
        "currencyOut": "USDC",
    }

    assert (
        extract_va_fields(
            {
                **base,
                "id": "va_1",
                "key": "k_1",
                "isActive": True,
                "issuedAt": "2026-12-10T00:00:00Z",
                "details": {},
            }
        )["status"]
        == "pending"
    )

    assert (
        extract_va_fields(
            {
                **base,
                "id": "va_2",
                "key": "k_2",
                "isActive": True,
                "issuedAt": None,
                "details": {"IBAN": "AE123"},
            }
        )["status"]
        == "pending"
    )

    assert (
        extract_va_fields(
            {
                **base,
                "id": "va_3",
                "key": "k_3",
                "isActive": False,
                "issuedAt": None,
                "details": None,
            }
        )["status"]
        == "pending"
    )

    assert (
        extract_va_fields(
            {
                **base,
                "id": "va_4",
                "key": "k_4",
                "isActive": True,
                "issuedAt": "2026-12-10T00:00:00Z",
                "details": {"IBAN": "AE1234567890", "bankName": "Zand Bank"},
            }
        )["status"]
        == "active"
    )


@respx.mock
async def test_micro_deposits_auto_refreshes_pending_va_and_queries_profile_once(
    env: TestEnv,
) -> None:
    profile = await env.seed_profile(
        email="jane@example.com",
        due_account_id="acct_md1",
        kyc_status="approved",
        tos_status="accepted",
    )
    env.set_user(profile.id, profile.email)
    wallet = await env.seed_wallet(profile.id, kind="due_vault", due_wallet_id="wlt_md1")
    va = await env.seed_virtual_account(
        profile.id,
        wallet_id=wallet.id,
        due_va_id=None,
        due_va_key="wlt_md1/bank_us/USD/base-sepolia/USDC/ref_md",
        schema_in="bank_us",
        currency_in="USD",
        rail_out="base-sepolia",
        currency_out="USDC",
        status="pending",
        details=None,
    )

    profile_reads = 0

    async def counting_get_profile(user_id: UUID):
        nonlocal profile_reads
        profile_reads += 1
        return await get_profile(user_id)

    env._monkeypatch.setattr("app.core.auth.get_profile", counting_get_profile)

    respx.get(
        "https://api.sandbox.due.network/v1/virtual_accounts/wlt_md1/bank_us/USD/base-sepolia/USDC/ref_md"
    ).mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "va_due_md1",
                "key": "wlt_md1/bank_us/USD/base-sepolia/USDC/ref_md",
                "schemaIn": "bank_us",
                "currencyIn": "USD",
                "railOut": "base-sepolia",
                "currencyOut": "USDC",
                "isActive": True,
                "issuedAt": "2026-12-10T00:00:00Z",
                "details": {
                    "routingNumber": "021000021",
                    "accountNumber": "99887766",
                    "accountName": "Jane Doe",
                },
            },
        )
    )
    tx_route = respx.get("https://api.sandbox.due.network/v1/transactions").mock(
        return_value=httpx.Response(200, json={"items": [{"id": "txn_md_1", "amount": "0.12"}]})
    )

    with TestClient(app) as client:
        res = client.get(f"/api/virtual-accounts/{va.id}/micro-deposits")
        assert res.status_code == 200
        assert res.json() == {"items": [{"id": "txn_md_1", "amount": "0.12"}]}
        assert dict(tx_route.calls.last.request.url.params) == {"virtualAccountId": "va_due_md1"}
        assert profile_reads == 1

        refreshed = await get_user_virtual_account(profile.id, va.id)
        assert refreshed is not None
        assert refreshed.status == "active"
        assert refreshed.due_va_id == "va_due_md1"
        assert len(await list_user_virtual_accounts(profile.id)) == 1


@respx.mock
async def test_create_business_sepa_va_requires_eur_va_named_endorsement(env: TestEnv) -> None:
    profile = await env.seed_profile(
        email="biz@example.com",
        due_account_id="acct_biz1",
        account_type="business",
        kyc_status="approved",
        tos_status="accepted",
    )
    env.set_user(profile.id, profile.email)
    w_biz = await env.seed_wallet(
        profile.id,
        kind="due_vault",
        due_wallet_id="wlt_biz1",
        address="0x0000000000000000000000000000000000000001",
        network_family="evm",
        is_primary=True,
    )

    respx.get("https://api.sandbox.due.network/v1/channels").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "type": "static_deposit",
                    "currencyCode": "EUR",
                    "railSettings": {"schemas": ["bank_sepa"]},
                    "endorsementsRequired": [],
                }
            ],
        )
    )
    respx.get("https://api.sandbox.due.network/v1/kyc/endorsements").mock(
        return_value=httpx.Response(200, json=[])
    )

    with TestClient(app) as client:
        res = client.post(
            "/api/virtual-accounts",
            json={"wallet_id": str(w_biz.id), "schema_in": "bank_sepa", "currency_in": "EUR"},
        )
        assert res.status_code == 400
        detail = res.json()["detail"]
        assert detail["code"] == "endorsement_required"
        assert detail["fields"] == {"missing_endorsements": ["eur_va_named_v1"]}
