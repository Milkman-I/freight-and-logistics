from __future__ import annotations

import json
from typing import Any

import httpx
import respx
from fastapi.testclient import TestClient

from tests.conftest import DUE_FX_URL, DUE_SANDBOX_URL, TestEnv


@respx.mock
async def test_health_meta_and_fx_endpoints(env: TestEnv, client: TestClient) -> None:
    user = await env.seed_profile(email="meta@example.com", due_account_id="acct_meta")

    respx.get(f"{DUE_SANDBOX_URL}/v1/account_categories").mock(
        return_value=httpx.Response(200, json={"items": [{"code": "logistics"}]})
    )
    respx.get(f"{DUE_SANDBOX_URL}/v1/countries").mock(
        return_value=httpx.Response(200, json=[{"code": "US"}])
    )
    respx.get(f"{DUE_SANDBOX_URL}/v1/countries/subdivisions/US").mock(
        return_value=httpx.Response(200, json=[{"code": "NY"}])
    )
    channels_route = respx.get(f"{DUE_SANDBOX_URL}/v1/channels").mock(
        return_value=httpx.Response(200, json=[{"id": "ch_1"}])
    )
    respx.get(f"{DUE_SANDBOX_URL}/v1/schemas").mock(
        return_value=httpx.Response(200, json=["bank_us", "bank_sepa"])
    )
    respx.get(f"{DUE_SANDBOX_URL}/v1/financial_institutions/GB/bank_uk").mock(
        return_value=httpx.Response(200, json=[{"name": "Barclays"}])
    )
    respx.get(f"{DUE_FX_URL}/markets").mock(
        return_value=httpx.Response(200, json={"markets": ["EUR/USD"]})
    )
    respx.post(f"{DUE_FX_URL}/quote").mock(
        return_value=httpx.Response(200, json={"amountOut": "109.00"})
    )

    assert client.get("/health").json() == {"status": "ok"}
    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready"}
    assert ready.headers["X-Request-ID"]
    assert ready.headers["X-Content-Type-Options"] == "nosniff"
    assert ready.headers["X-Frame-Options"] == "DENY"
    assert client.get("/api/meta/config").json()["is_sandbox"] is True
    assert client.get("/api/meta/categories?account_type=business").status_code == 200
    assert client.get("/api/meta/countries").json() == [{"code": "US"}]
    # Second call served from TTL cache without hitting Due again
    assert client.get("/api/meta/countries").json() == [{"code": "US"}]
    assert client.get("/api/meta/countries/us/subdivisions").json() == [{"code": "NY"}]
    bad_country = client.get("/api/meta/countries/USA/subdivisions")
    assert bad_country.status_code == 422
    assert bad_country.json()["detail"]["code"] == "validation_error"
    assert len(client.get("/api/meta/banks").json()) == 11
    assert client.get("/api/meta/banks/bank_mena").json()["schema"] == "bank_mena"

    # Channels anonymous vs authenticated
    assert client.get("/api/meta/channels").status_code == 200
    assert "Due-Account-Id" not in channels_route.calls.last.request.headers

    headers = env.bearer_headers(user.id, user.email)
    assert client.get("/api/meta/channels?only_available=true", headers=headers).status_code == 200
    assert channels_route.calls.last.request.headers["Due-Account-Id"] == "acct_meta"
    assert client.get("/api/meta/schemas", headers=headers).json() == ["bank_us", "bank_sepa"]
    assert client.get("/api/meta/institutions/gb/bank_uk", headers=headers).json() == [
        {"name": "Barclays"}
    ]
    assert client.get("/api/meta/institutions/GB/bad$schema", headers=headers).status_code == 422

    # FX endpoints
    assert client.get("/api/fx/markets").json() == {"markets": ["EUR/USD"]}
    assert (
        client.post(
            "/api/fx/quote", json={"currency_in": "eur", "currency_out": "usd", "amount_in": "100"}
        ).status_code
        == 200
    )


async def test_admin_auth_users_fees_status_and_telegram_bot_compatibility(
    env: TestEnv, client: TestClient
) -> None:
    u1 = await env.seed_profile(
        email="alice@freight.xyz", full_name="Alice Freight", app_fee_bps=250
    )
    u2 = await env.seed_profile(
        email="bob@logistics.xyz",
        full_name="Bob Logistics",
        due_account_id="acct_bob",
        app_fee_bps=75,
    )

    # Admin auth guard
    assert client.get("/api/admin/users").status_code == 403
    assert client.get("/api/admin/users", headers={"X-Admin-Key": "wrong"}).status_code == 403

    # List users preserves telegram_bot envelope + effective_app_fee_bps
    res = client.get("/api/admin/users", headers=env.admin_headers)
    assert res.status_code == 200
    body = res.json()
    assert body["defaults"] == {"app_fee_bps": 250}
    bob = next(u for u in body["users"] if u["id"] == str(u2.id))
    assert bob["effective_app_fee_bps"] == 75

    # SQL search & optional limit/offset (wildcards treated literally)
    filtered = client.get("/api/admin/users?search=bob&limit=1&offset=0", headers=env.admin_headers)
    assert [u["id"] for u in filtered.json()["users"]] == [str(u2.id)]
    wildcard = client.get("/api/admin/users", params={"search": "%"}, headers=env.admin_headers)
    assert wildcard.status_code == 200
    assert wildcard.json()["users"] == []
    underscore = client.get(
        "/api/admin/users", params={"search": "acct_bob"}, headers=env.admin_headers
    )
    assert [u["id"] for u in underscore.json()["users"]] == [str(u2.id)]
    no_underscore = client.get(
        "/api/admin/users", params={"search": "b_b"}, headers=env.admin_headers
    )
    assert no_underscore.json()["users"] == []

    # Fee update, reset, and validation
    upd = client.patch(
        f"/api/admin/users/{u1.id}/fees",
        headers=env.admin_headers,
        json={"app_fee_bps": 50},
    )
    assert upd.status_code == 200
    assert upd.json()["user"]["effective_app_fee_bps"] == 50

    reset = client.patch(
        f"/api/admin/users/{u1.id}/fees",
        headers=env.admin_headers,
        json={"app_fee_bps": None},
    )
    assert reset.status_code == 200
    assert reset.json()["user"]["effective_app_fee_bps"] == 250
    assert (
        client.patch(
            f"/api/admin/users/{u1.id}/fees",
            headers=env.admin_headers,
            json={"app_fee_bps": 10001},
        ).status_code
        == 422
    )

    # Status accepts active/deactivated, revokes refresh tokens, and rejects invalid values
    from datetime import UTC, datetime, timedelta
    from uuid import uuid4

    from app.core.security import hash_opaque_token
    from app.db.auth_tokens import create_refresh_token, get_refresh_token_by_hash

    await create_refresh_token(
        user_id=u1.id,
        token_hash=hash_opaque_token("u1-active-refresh-token"),
        family_id=uuid4(),
        expires_at=datetime.now(UTC) + timedelta(days=7),
    )
    deact = client.patch(
        f"/api/admin/users/{u1.id}/status",
        headers=env.admin_headers,
        json={"status": "deactivated"},
    )
    assert deact.status_code == 200
    assert deact.json()["user"]["status"] == "deactivated"
    revoked_tok = await get_refresh_token_by_hash(hash_opaque_token("u1-active-refresh-token"))
    assert revoked_tok is not None and revoked_tok.revoked_at is not None

    assert (
        client.patch(
            f"/api/admin/users/{u1.id}/status",
            headers=env.admin_headers,
            json={"status": "blocked"},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            "/api/admin/users/not-a-uuid/status",
            headers=env.admin_headers,
            json={"status": "deactivated"},
        ).status_code
        == 422
    )


@respx.mock
async def test_per_user_fee_injected_in_estimate_quote_and_virtual_account(
    env: TestEnv, client: TestClient
) -> None:
    user = await env.seed_profile(
        email="vip@example.com",
        due_account_id="acct_vip",
        app_fee_bps=50,
    )
    wallet = await env.seed_wallet(user.id, due_wallet_id="wlt_vip")
    env.set_user(user.id, user.email)

    captured_quotes: list[dict[str, Any]] = []
    captured_vas: list[dict[str, Any]] = []

    def capture_quote(request: httpx.Request) -> httpx.Response:
        captured_quotes.append(json.loads(request.content))
        return httpx.Response(200, json={"token": "qt_1"})

    def capture_va(request: httpx.Request) -> httpx.Response:
        captured_vas.append(json.loads(request.content))
        return httpx.Response(
            201,
            json={
                "id": "va_vip",
                "key": "k_vip",
                "schemaIn": "bank_sepa",
                "currencyIn": "EUR",
                "railOut": "base-sepolia",
                "currencyOut": "EURC",
                "details": {"IBAN": "DE89370400440532013000"},
            },
        )

    respx.post(f"{DUE_SANDBOX_URL}/v1/transfers/estimate").mock(side_effect=capture_quote)
    respx.post(f"{DUE_SANDBOX_URL}/v1/transfers/quote").mock(side_effect=capture_quote)
    respx.get(f"{DUE_SANDBOX_URL}/v1/channels").mock(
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
    respx.post(f"{DUE_SANDBOX_URL}/v1/virtual_accounts").mock(side_effect=capture_va)

    q_payload = {
        "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "100"},
        "destination": {"rail": "sepa", "currency": "EUR"},
    }
    assert client.post("/api/transfers/estimate", json=q_payload).status_code == 200
    assert client.post("/api/transfers/quote", json=q_payload).status_code == 200
    for body in captured_quotes:
        assert body["source"]["applicationFeeBps"] == 50
        assert "applicationFeeAmount" not in body["source"]

    va_res = client.post(
        "/api/virtual-accounts",
        json={
            "wallet_id": str(wallet.id),
            "schema_in": "bank_sepa",
            "currency_in": "EUR",
            "currency_out": "EURC",
        },
    )
    assert va_res.status_code == 200
    assert captured_vas[0]["applicationFeeBps"] == 50
    assert "applicationFeeAmount" not in captured_vas[0]


@respx.mock
async def test_sandbox_guards_kyc_and_payin_validation(env: TestEnv, client: TestClient) -> None:
    user = await env.seed_profile(email="sb@example.com", due_account_id="acct_sb1")
    va_ready = await env.seed_virtual_account(
        user.id,
        schema_in="bank_us",
        currency_in="USD",
        details={"routingNumber": "021000021", "accountNumber": "123456"},
    )
    va_empty = await env.seed_virtual_account(
        user.id, schema_in="bank_us", currency_in="USD", details={}, status="pending"
    )
    env.set_user(user.id, user.email)

    # Disabled sandbox tools -> 404
    env.patch_settings(enable_sandbox_tools=False)
    assert client.post("/api/dev/kyc/approve").status_code == 404

    env.patch_settings(enable_sandbox_tools=True)
    respx.post(f"{DUE_SANDBOX_URL}/dev/sumsub/applicants/acct_sb1/approve").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )
    respx.post(f"{DUE_SANDBOX_URL}/dev/sumsub/applicants/acct_sb1/applicantReviewed/RED").mock(
        return_value=httpx.Response(200, json={"rejected": "RETRY"})
    )
    payin_route = respx.post(f"{DUE_SANDBOX_URL}/dev/payin").mock(
        return_value=httpx.Response(200, json={"id": "payin_1"})
    )

    assert client.post("/api/dev/kyc/approve").status_code == 200
    assert client.post("/api/dev/kyc/reject", json={"reject_type": "RETRY"}).status_code == 200

    # Auto-maps bank_us -> ach
    payin = client.post(
        "/api/dev/payin", json={"virtual_account_id": str(va_ready.id), "amount": "250.00"}
    )
    assert payin.status_code == 200
    assert json.loads(payin_route.calls.last.request.content)["rail"] == "ach"

    # Empty {} details -> 409; conflicting virtual_account_id + recipient -> 422
    assert (
        client.post("/api/dev/payin", json={"virtual_account_id": str(va_empty.id)}).status_code
        == 409
    )
    assert (
        client.post(
            "/api/dev/payin",
            json={"virtual_account_id": str(va_ready.id), "recipient": {"accountNumber": "123"}},
        ).status_code
        == 422
    )
