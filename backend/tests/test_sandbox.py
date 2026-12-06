import json

import httpx
import respx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app


@respx.mock
def test_sandbox_routes_guards_and_payin(env) -> None:
    env.set_user("user-1", "jane@example.com")
    env.seed_profile(due_account_id="acct_sb1", kyc_status="pending", tos_status="pending")
    env.store["virtual_accounts"].extend(
        [
            {
                "id": "va_us_1",
                "user_id": "user-1",
                "due_va_key": "k_us1",
                "schema_in": "bank_us",
                "currency_in": "USD",
                "details": {"routingNumber": "021000021", "accountNumber": "123456"},
            },
            {
                "id": "va_pending",
                "user_id": "user-1",
                "due_va_key": "k_pend",
                "schema_in": "bank_us",
                "currency_in": "USD",
                "details": None,
            },
        ]
    )

    with TestClient(app) as client:
        # Guard 1: enable_sandbox_tools=False -> 404
        disabled = Settings(
            _env_file=None,
            **{**env.settings.model_dump(), "enable_sandbox_tools": False},
        )
        env._monkeypatch.setattr("app.routers.sandbox.get_settings", lambda: disabled)
        assert client.post("/api/dev/kyc/approve").status_code == 404

        # Guard 2: live URL even if enable_sandbox_tools=True -> 404
        prod = Settings(
            _env_file=None,
            **{
                **env.settings.model_dump(),
                "enable_sandbox_tools": True,
                "due_api_url": "https://api.due.network",
            },
        )
        env._monkeypatch.setattr("app.routers.sandbox.get_settings", lambda: prod)
        assert client.post("/api/dev/kyc/approve").status_code == 404

        # Enabled in sandbox
        env._monkeypatch.setattr("app.routers.sandbox.get_settings", lambda: env.settings)
        respx.post("https://api.sandbox.due.network/dev/sumsub/applicants/acct_sb1/approve").mock(
            return_value=httpx.Response(200, json={"ok": True})
        )
        respx.post(
            "https://api.sandbox.due.network/dev/sumsub/applicants/acct_sb1/applicantReviewed/RED"
        ).mock(return_value=httpx.Response(200, json={"rejected": "RETRY"}))
        payin_route = respx.post("https://api.sandbox.due.network/dev/payin").mock(
            return_value=httpx.Response(200, json={"id": "payin_1"})
        )

        assert client.post("/api/dev/kyc/approve").json() == {
            "due_account_id": "acct_sb1",
            "result": {"ok": True},
        }
        assert client.post("/api/dev/kyc/reject", json={"reject_type": "RETRY"}).json() == {
            "due_account_id": "acct_sb1",
            "result": {"rejected": "RETRY"},
        }

        # Payin on bank_us VA auto-maps rail to "ach"
        payin = client.post(
            "/api/dev/payin",
            json={"virtual_account_id": "va_us_1", "amount": "250.00", "reference": "INV-1"},
        )
        assert payin.status_code == 200
        sent = json.loads(payin_route.calls.last.request.content.decode("utf-8"))
        assert sent["currency"] == "USD"
        assert sent["rail"] == "ach"

        # Pending VA -> 409, missing VA -> 404
        assert (
            client.post("/api/dev/payin", json={"virtual_account_id": "va_pending"}).status_code
            == 409
        )
        assert (
            client.post("/api/dev/payin", json={"virtual_account_id": "va_missing"}).status_code
            == 404
        )
