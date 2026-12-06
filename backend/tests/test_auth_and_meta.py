from types import SimpleNamespace

import httpx
import respx
from fastapi.testclient import TestClient

from app.main import app


def test_real_jwt_auth_dependency_guards(env) -> None:
    env.fake_db.auth.tokens["valid-tok"] = SimpleNamespace(
        user=SimpleNamespace(id="user-1", email="jane@example.com")
    )
    env.fake_db.auth.tokens["empty-user-tok"] = SimpleNamespace(user=None)

    with TestClient(app) as client:
        # Missing token
        r_missing = client.get("/api/onboarding/status")
        assert r_missing.status_code == 401
        assert r_missing.json()["detail"]["code"] == "missing_bearer_token"

        # Invalid token rejected by Supabase Auth
        r_invalid = client.get(
            "/api/onboarding/status",
            headers={"Authorization": "Bearer wrong-token"},
        )
        assert r_invalid.status_code == 401
        assert r_invalid.json()["detail"]["code"] == "invalid_token"

        # Supabase Auth returns empty user
        r_empty = client.get(
            "/api/onboarding/status",
            headers={"Authorization": "Bearer empty-user-tok"},
        )
        assert r_empty.status_code == 401
        assert r_empty.json()["detail"]["code"] == "invalid_token"

        # Valid token succeeds
        r_ok = client.get(
            "/api/onboarding/status",
            headers={"Authorization": "Bearer valid-tok"},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["kyc_status"] == "not_started"

        # User authenticated in Auth but missing row in public.profiles -> 404
        env.fake_db.auth.tokens["no-profile-tok"] = SimpleNamespace(
            user=SimpleNamespace(id="user-ghost", email="ghost@example.com")
        )
        r_ghost = client.get(
            "/api/onboarding/status",
            headers={"Authorization": "Bearer no-profile-tok"},
        )
        assert r_ghost.status_code == 404
        assert r_ghost.json()["detail"]["code"] == "profile_not_found"


def test_account_and_verification_guards(env) -> None:
    env.set_user("user-1", "jane@example.com")
    with TestClient(app) as client:
        # No due_account_id yet -> 409 onboarding_not_started
        r_va = client.get("/api/virtual-accounts")
        assert r_va.status_code == 409
        assert r_va.json()["detail"]["code"] == "onboarding_not_started"

        # Has due_account_id, KYC under_review -> 403 kyc_not_approved
        env.seed_profile(kyc_status="under_review", tos_status="pending")
        r_kyc = client.post("/api/wallets/vault")
        assert r_kyc.status_code == 403
        assert r_kyc.json()["detail"]["code"] == "kyc_not_approved"

        # KYC approved, ToS pending -> 403 tos_not_accepted
        env.seed_profile(kyc_status="approved", tos_status="pending")
        r_tos = client.post("/api/wallets/vault")
        assert r_tos.status_code == 403
        assert r_tos.json()["detail"]["code"] == "tos_not_accepted"


@respx.mock
def test_meta_and_fx_endpoints(env) -> None:
    env.seed_profile(due_account_id="acct_meta_1")
    env.fake_db.auth.tokens["meta-tok"] = SimpleNamespace(
        user=SimpleNamespace(id="user-1", email="jane@example.com")
    )

    cat_route = respx.get("https://api.sandbox.due.network/v1/account_categories").mock(
        return_value=httpx.Response(200, json={"items": [{"code": "logistics"}]})
    )
    countries_route = respx.get("https://api.sandbox.due.network/v1/countries").mock(
        return_value=httpx.Response(200, json=[{"code": "US"}])
    )
    sub_route = respx.get("https://api.sandbox.due.network/v1/countries/subdivisions/US").mock(
        return_value=httpx.Response(200, json=[{"code": "NY"}])
    )
    channels_route = respx.get("https://api.sandbox.due.network/v1/channels").mock(
        return_value=httpx.Response(200, json=[{"id": "ch_usd"}])
    )
    respx.get("https://api.sandbox.due.network/v1/schemas").mock(
        return_value=httpx.Response(200, json=["bank_us", "bank_sepa"])
    )
    inst_route = respx.get(
        "https://api.sandbox.due.network/v1/financial_institutions/GB/bank_uk"
    ).mock(return_value=httpx.Response(200, json=[{"name": "Barclays"}]))
    respx.get("https://api.due.network/fx/markets").mock(
        return_value=httpx.Response(200, json={"markets": ["EUR/USD"]})
    )
    fx_quote_route = respx.post("https://api.due.network/fx/quote").mock(
        return_value=httpx.Response(200, json={"amountOut": "109.00"})
    )

    with TestClient(app) as client:
        # Categories individual, business + invalid 422
        assert client.get("/api/meta/categories?account_type=business&next=cur1").status_code == 200
        assert dict(cat_route.calls.last.request.url.params) == {
            "accountType": "business",
            "next": "cur1",
        }
        assert client.get("/api/meta/categories?account_type=corp").status_code == 422

        assert client.get("/api/meta/countries").json() == [{"code": "US"}]
        assert countries_route.called

        assert client.get("/api/meta/countries/us/subdivisions").json() == [{"code": "NY"}]
        assert sub_route.called

        # Channels without auth: no Due-Account-Id, no onlyAvailable
        assert client.get("/api/meta/channels").status_code == 200
        assert "Due-Account-Id" not in channels_route.calls.last.request.headers

        # Channels with invalid token falls back gracefully instead of 401
        assert (
            client.get(
                "/api/meta/channels",
                headers={"Authorization": "Bearer invalid-tok"},
            ).status_code
            == 200
        )
        assert "Due-Account-Id" not in channels_route.calls.last.request.headers

        # Channels with valid token injects Due-Account-Id and onlyAvailable=true
        assert (
            client.get(
                "/api/meta/channels",
                headers={"Authorization": "Bearer meta-tok"},
            ).status_code
            == 200
        )
        auth_req = channels_route.calls.last.request
        assert auth_req.headers["Due-Account-Id"] == "acct_meta_1"
        assert dict(auth_req.url.params) == {"onlyAvailable": "true"}

        # Auth-guarded meta endpoints
        assert client.get("/api/meta/schemas").status_code == 401
        assert client.get("/api/meta/institutions/gb/bank_uk").status_code == 401

        env.set_user("user-1", "jane@example.com")
        assert client.get("/api/meta/schemas").json() == ["bank_us", "bank_sepa"]
        assert client.get("/api/meta/institutions/gb/bank_uk").json() == [{"name": "Barclays"}]
        assert inst_route.called

        # Public FX routes
        assert client.get("/api/fx/markets").json() == {"markets": ["EUR/USD"]}
        q = client.post(
            "/api/fx/quote",
            json={"currency_in": "eur", "currency_out": "usd", "amount_in": "100"},
        )
        assert q.status_code == 200
        assert fx_quote_route.calls.last.request.content


def test_health_and_auth_error_variants(env) -> None:
    env.fake_db.auth.tokens["http-err-tok"] = httpx.ConnectError("auth down")
    env.fake_db.auth.tokens["runtime-err-tok"] = RuntimeError("unexpected")
    env.fake_db.auth.tokens["no-email-tok"] = SimpleNamespace(
        user=SimpleNamespace(id="user-1", email=None)
    )

    with TestClient(app) as client:
        h = client.get("/health")
        assert h.status_code == 200
        assert h.json() == {"status": "ok"}

        for tok in ("http-err-tok", "runtime-err-tok"):
            res = client.get("/api/onboarding/status", headers={"Authorization": f"Bearer {tok}"})
            assert res.status_code == 401
            assert res.json()["detail"]["code"] == "invalid_token"

        ok_no_email = client.get(
            "/api/onboarding/status",
            headers={"Authorization": "Bearer no-email-tok"},
        )
        assert ok_no_email.status_code == 200


@respx.mock
def test_meta_channels_only_available_false_and_fx_amount_out(env) -> None:
    env.seed_profile(due_account_id="acct_meta_2")
    env.fake_db.auth.tokens["meta-tok-2"] = SimpleNamespace(
        user=SimpleNamespace(id="user-1", email="jane@example.com")
    )
    channels_route = respx.get("https://api.sandbox.due.network/v1/channels").mock(
        return_value=httpx.Response(200, json=[{"id": "ch_all"}])
    )
    fx_route = respx.post("https://api.due.network/fx/quote").mock(
        return_value=httpx.Response(200, json={"amountIn": "92.00"})
    )

    with TestClient(app) as client:
        res = client.get(
            "/api/meta/channels?only_available=false",
            headers={"Authorization": "Bearer meta-tok-2"},
        )
        assert res.status_code == 200
        req = channels_route.calls.last.request
        assert req.headers["Due-Account-Id"] == "acct_meta_2"
        assert dict(req.url.params) == {}

        fx = client.post(
            "/api/fx/quote",
            json={"currency_in": "eur", "currency_out": "usd", "amount_out": "100"},
        )
        assert fx.status_code == 200
        assert b'"amountOut":"100"' in fx_route.calls.last.request.content
