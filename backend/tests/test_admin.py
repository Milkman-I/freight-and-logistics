import json

import httpx
import respx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app


def _with_admin_key(env, key: str = "super-secret-admin-key") -> None:
    patched = Settings(
        _env_file=None,
        **{**env.settings.model_dump(), "admin_api_key": key},
    )
    env._monkeypatch.setattr("app.core.auth.get_settings", lambda: patched)
    env._monkeypatch.setattr("app.services.admin.get_settings", lambda: patched)


def test_admin_requires_valid_key(env) -> None:
    with TestClient(app) as client:
        # 1. ADMIN_API_KEY not configured -> 503
        unconfigured = Settings(
            _env_file=None,
            **{**env.settings.model_dump(), "admin_api_key": ""},
        )
        env._monkeypatch.setattr("app.core.auth.get_settings", lambda: unconfigured)
        assert client.get("/api/admin/users").status_code == 503

        # 2. Missing or wrong X-Admin-Key -> 403
        _with_admin_key(env, "secret-123")
        assert client.get("/api/admin/users").status_code == 403
        assert (
            client.get("/api/admin/users", headers={"X-Admin-Key": "wrong-key"}).status_code == 403
        )
        assert (
            client.patch(
                "/api/admin/users/user-1/fees",
                json={"app_fee_bps": 50},
                headers={"X-Admin-Key": "wrong-key"},
            ).status_code
            == 403
        )


def test_admin_list_users_and_update_fees(env) -> None:
    _with_admin_key(env, "secret-123")
    env.seed_profile(due_account_id="acct_u1", kyc_status="approved", tos_status="accepted")
    env.store["profiles"].append(
        {
            "id": "user-2",
            "email": "bob@freight.xyz",
            "full_name": "Bob Logistics",
            "account_type": "business",
            "country": "GB",
            "due_account_id": "acct_u2",
            "kyc_status": "approved",
            "tos_status": "accepted",
            "status": "active",
            "app_fee_bps": 75,
            "app_fee_amount": 1.25,
        }
    )

    headers = {"X-Admin-Key": "secret-123"}
    with TestClient(app) as client:
        res = client.get("/api/admin/users", headers=headers)
        assert res.status_code == 200
        body = res.json()
        assert body["defaults"] == {"app_fee_bps": 250, "app_fee_amount": 0.0}
        assert len(body["users"]) == 2

        bob = next(u for u in body["users"] if u["id"] == "user-2")
        assert bob["app_fee_bps"] == 75
        assert bob["effective_app_fee_bps"] == 75
        assert bob["effective_app_fee_amount"] == 1.25

        jane = next(u for u in body["users"] if u["id"] == "user-1")
        assert jane["app_fee_bps"] == 250
        assert jane["effective_app_fee_bps"] == 250

        # Search filter
        filtered = client.get("/api/admin/users?search=bob", headers=headers).json()
        assert [u["id"] for u in filtered["users"]] == ["user-2"]

        # Update Jane's fee to 50 bps (0.5%)
        upd = client.patch(
            "/api/admin/users/user-1/fees",
            json={"app_fee_bps": 50, "app_fee_amount": 0.5},
            headers=headers,
        )
        assert upd.status_code == 200
        assert upd.json()["user"]["app_fee_bps"] == 50
        assert upd.json()["user"]["effective_app_fee_bps"] == 50
        assert upd.json()["user"]["effective_app_fee_amount"] == 0.5

        # Reset app_fee_bps back to global default (250), leave app_fee_amount untouched
        reset = client.patch(
            "/api/admin/users/user-1/fees",
            json={"app_fee_bps": None},
            headers=headers,
        )
        assert reset.status_code == 200
        assert reset.json()["user"]["app_fee_bps"] == 250
        assert reset.json()["user"]["effective_app_fee_bps"] == 250
        assert reset.json()["user"]["app_fee_amount"] == 0.5

        # Empty body -> 400, unknown user -> 404
        assert (
            client.patch("/api/admin/users/user-1/fees", json={}, headers=headers).status_code
            == 400
        )
        assert (
            client.patch(
                "/api/admin/users/missing-user/fees",
                json={"app_fee_bps": 25},
                headers=headers,
            ).status_code
            == 404
        )


@respx.mock
def test_per_user_fee_injected_in_quote_estimate_and_va(env) -> None:
    env.set_user("user-1", "jane@example.com")
    env.seed_profile(due_account_id="acct_fee_1", kyc_status="approved", tos_status="accepted")
    env.store["profiles"][0]["app_fee_bps"] = 50
    env.store["profiles"][0]["app_fee_amount"] = 1.5
    env.store["wallets"].append(
        {
            "id": "w_fee_1",
            "user_id": "user-1",
            "kind": "due_vault",
            "due_wallet_id": "wlt_fee_1",
            "due_vault_key_id": "vk_fee_1",
            "address": "0x1111111111111111111111111111111111111111",
            "network_family": "evm",
            "is_primary": True,
        }
    )

    captured_quote_bodies: list[dict] = []
    captured_va_bodies: list[dict] = []

    def capture_quote(request: httpx.Request) -> httpx.Response:
        captured_quote_bodies.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "quoteToken": "qt_1",
                "source": {"rail": "base", "currency": "USDC", "amount": "100"},
                "destination": {"rail": "sepa", "currency": "EUR", "amount": "90"},
                "fxRate": "0.90",
            },
        )

    base = env.settings.due_api_url
    respx.post(f"{base}/v1/transfers/estimate").mock(side_effect=capture_quote)
    respx.post(f"{base}/v1/transfers/quote").mock(side_effect=capture_quote)
    respx.get(f"{base}/v1/channels").mock(
        return_value=httpx.Response(
            200,
            json={
                "channels": [
                    {
                        "type": "static_deposit",
                        "currencyCode": "EUR",
                        "railSettings": {"schemas": ["sepa"]},
                        "endorsementsRequired": [],
                    }
                ]
            },
        )
    )

    def capture_va(request: httpx.Request) -> httpx.Response:
        captured_va_bodies.append(json.loads(request.content))
        return httpx.Response(
            201,
            json={
                "id": "va_fee_1",
                "key": "k_fee_1",
                "schemaIn": "sepa",
                "currencyIn": "EUR",
                "railOut": "base",
                "currencyOut": "EURC",
                "details": {"IBAN": "DE89370400440532013000"},
            },
        )

    respx.post(f"{base}/v1/virtual_accounts").mock(side_effect=capture_va)

    with TestClient(app) as client:
        q_payload = {
            "source": {"rail": "base", "currency": "USDC", "amount": "100"},
            "destination": {"rail": "sepa", "currency": "EUR"},
        }
        assert client.post("/api/transfers/estimate", json=q_payload).status_code == 200
        assert client.post("/api/transfers/quote", json=q_payload).status_code == 200
        assert len(captured_quote_bodies) == 2
        for body in captured_quote_bodies:
            assert body["source"]["applicationFeeBps"] == 50
            assert body["source"]["applicationFeeAmount"] == "1.5"

        va_res = client.post(
            "/api/virtual-accounts",
            json={
                "wallet_id": "w_fee_1",
                "schema_in": "sepa",
                "currency_in": "EUR",
                "rail_out": "base",
                "currency_out": "EURC",
            },
        )
        assert va_res.status_code == 200
        assert captured_va_bodies[0]["applicationFeeBps"] == 50
        assert captured_va_bodies[0]["applicationFeeAmount"] == "1.5"


def test_admin_block_and_reactivate_user(env) -> None:
    _with_admin_key(env, "secret-123")
    env.store["profiles"] = [
        {
            "id": "u-block-1",
            "email": "blocked@freight.xyz",
            "full_name": "Blocked User",
            "account_type": "individual",
            "country": "US",
            "due_account_id": "acct_b1",
            "kyc_status": "approved",
            "tos_status": "accepted",
            "status": "active",
            "app_fee_bps": 250,
            "app_fee_amount": 0.0,
        }
    ]
    with TestClient(app) as client:
        res_block = client.patch(
            "/api/admin/users/u-block-1/status",
            headers={"X-Admin-Key": "secret-123"},
            json={"status": "blocked"},
        )
        assert res_block.status_code == 200
        assert res_block.json()["user"]["status"] == "blocked"
        assert env.store["profiles"][0]["status"] == "blocked"

        res_reactivate = client.patch(
            "/api/admin/users/u-block-1/status",
            headers={"X-Admin-Key": "secret-123"},
            json={"status": "active"},
        )
        assert res_reactivate.status_code == 200
        assert res_reactivate.json()["user"]["status"] == "active"
        assert env.store["profiles"][0]["status"] == "active"
