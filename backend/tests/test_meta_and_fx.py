import httpx
import respx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.core.auth import get_current_user
from app.core.errors import DueAPIError, due_api_error_handler, sqlalchemy_error_handler
from app.core.security import create_access_token
from app.db.profiles import update_profile
from app.routers import health as health_router
from app.routers import meta as meta_router
from app.schemas.auth import CurrentUser
from app.services import meta as meta_service
from tests.conftest import TestEnv


def _make_meta_app() -> FastAPI:
    test_app = FastAPI()
    test_app.add_exception_handler(DueAPIError, due_api_error_handler)  # type: ignore[arg-type]
    test_app.add_exception_handler(SQLAlchemyError, sqlalchemy_error_handler)  # type: ignore[arg-type]
    test_app.include_router(health_router.router)
    test_app.include_router(meta_router.router)
    return test_app


@respx.mock
async def test_health_meta_and_fx_endpoints_and_validation(env: TestEnv) -> None:
    profile = await env.seed_profile(email="jane@example.com", due_account_id="acct_meta_1")
    token, _ = create_access_token(profile.id, profile.email, env.settings)

    # Verify renamed service/router symbols exist
    assert hasattr(health_router, "get_health")
    assert hasattr(meta_service, "list_fx_markets")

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

    app = _make_meta_app()
    with TestClient(app) as client:
        # Health
        health_res = client.get("/health")
        assert health_res.status_code == 200
        assert health_res.json() == {"status": "ok"}

        # Runtime config
        cfg = client.get("/api/meta/config")
        assert cfg.status_code == 200
        assert cfg.json() == {
            "default_settlement_rail": "base-sepolia",
            "default_settlement_currency": "USDC",
            "default_payout_rail": "base-sepolia",
            "default_payout_currency": "USDC",
            "is_sandbox": True,
            "enable_sandbox_tools": True,
        }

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
        assert client.get("/api/meta/countries/USA/subdivisions").status_code == 422
        assert client.get("/api/meta/countries/12/subdivisions").status_code == 422

        # Banks metadata endpoints
        banks_res = client.get("/api/meta/banks")
        assert banks_res.status_code == 200
        assert len(banks_res.json()) == 11
        bank_us = client.get("/api/meta/banks/bank_us")
        assert bank_us.status_code == 200
        assert bank_us.json()["schema"] == "bank_us"

        # Channels: anonymous, invalid JWT fallback, valid JWT with Due-Account-Id
        assert client.get("/api/meta/channels").status_code == 200
        assert "Due-Account-Id" not in channels_route.calls.last.request.headers

        assert (
            client.get(
                "/api/meta/channels",
                headers={"Authorization": "Bearer invalid-tok"},
            ).status_code
            == 200
        )
        assert "Due-Account-Id" not in channels_route.calls.last.request.headers

        assert (
            client.get(
                "/api/meta/channels",
                headers={"Authorization": f"Bearer {token}"},
            ).status_code
            == 200
        )
        auth_req = channels_route.calls.last.request
        assert auth_req.headers["Due-Account-Id"] == "acct_meta_1"
        assert dict(auth_req.url.params) == {}

        assert (
            client.get(
                "/api/meta/channels?only_available=true",
                headers={"Authorization": f"Bearer {token}"},
            ).status_code
            == 200
        )
        assert dict(channels_route.calls.last.request.url.params) == {"onlyAvailable": "true"}

        # Auth-guarded meta endpoints
        assert client.get("/api/meta/schemas").status_code == 401
        assert client.get("/api/meta/institutions/gb/bank_uk").status_code == 401

        cu = CurrentUser(id=profile.id, email=profile.email)
        app.dependency_overrides[get_current_user] = lambda: cu

        assert client.get("/api/meta/schemas").json() == ["bank_us", "bank_sepa"]
        assert client.get("/api/meta/institutions/gb/bank_uk").json() == [{"name": "Barclays"}]
        assert inst_route.calls.last.request.headers["Due-Account-Id"] == "acct_meta_1"

        # Path validation rejects invalid country & schema at router level (even before service)
        assert client.get("/api/meta/institutions/GBR/bank_uk").status_code == 422
        assert client.get("/api/meta/institutions/12/bank_uk").status_code == 422
        assert client.get("/api/meta/institutions/GB/bad$schema").status_code == 422
        assert client.get(f"/api/meta/institutions/GB/{'a' * 65}").status_code == 422

        # Institutions requires due_account_id
        await update_profile(profile.id, due_account_id=None)
        assert client.get("/api/meta/institutions/gb/bank_uk").status_code == 409

        # FX endpoints
        assert client.get("/api/fx/markets").json() == {"markets": ["EUR/USD"]}
        fx_res = client.post(
            "/api/fx/quote",
            json={"currency_in": "eur", "currency_out": "usd", "amount_in": "100"},
        )
        assert fx_res.status_code == 200
        assert fx_quote_route.called
        assert (
            client.post(
                "/api/fx/quote",
                json={"currency_in": "eur", "currency_out": "usd", "amount_in": "-10"},
            ).status_code
            == 422
        )
