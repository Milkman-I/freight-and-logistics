from types import SimpleNamespace

import httpx
import respx
from fastapi.testclient import TestClient

from app.main import app


@respx.mock
def test_meta_and_fx_endpoints_and_validation(env) -> None:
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
        cfg = client.get("/api/meta/config")
        assert cfg.status_code == 200
        assert cfg.json() == {
            "default_settlement_rail": "base-sepolia",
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

        # Channels: anonymous, invalid token fallback, valid token with Due-Account-Id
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
        assert inst_route.calls.last.request.headers["Due-Account-Id"] == "acct_meta_1"

        # Adversarial path injection / invalid country & schema rejected
        assert client.get("/api/meta/institutions/GBR/bank_uk").status_code == 422
        assert client.get("/api/meta/institutions/GB/bad$schema").status_code == 422

        # Institutions requires due_account_id
        env.seed_profile(due_account_id=None)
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


@respx.mock
def test_channels_enriched_with_clean_names_and_sorted(env) -> None:
    respx.get("https://api.sandbox.due.network/v1/channels").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "rail": "bob_local",
                    "currencyCode": "BOB",
                    "type": "deposit",
                    "feeBps": 115,
                    "feeFixed": "15",
                    "railSettings": {"speed": "< 6 hours"},
                },
                {
                    "rail": "wire",
                    "currencyCode": "USD",
                    "type": "static_deposit",
                    "feeBps": 20,
                    "feeFixed": "20",
                    "railSettings": {"speed": "up to 24 hours"},
                },
                {
                    "rail": "ach",
                    "currencyCode": "USD",
                    "type": "static_deposit",
                    "feeBps": 20,
                    "feeFixed": "1.5",
                    "railSettings": {"speed": "1-2 days"},
                },
                {
                    "rail": "mena_local",
                    "currencyCode": "AED",
                    "type": "static_deposit",
                    "feeBps": 0,
                    "feeFixed": "0",
                    "railSettings": {"speed": "5 minutes"},
                },
            ],
        )
    )

    with TestClient(app) as client:
        res = client.get("/api/meta/channels?only_available=false")
        assert res.status_code == 200
        data = res.json()
        assert [
            (c["currencyCode"], c["rail"], c["railDisplayName"], c["displayLabel"]) for c in data
        ] == [
            ("USD", "ach", "US ACH", "USD · US ACH"),
            ("USD", "wire", "FedWire", "USD · FedWire"),
            ("AED", "mena_local", "Local Bank", "AED · Local Bank"),
            ("BOB", "bob_local", "Local Bank", "BOB · Local Bank"),
        ]
        assert data[2]["speedRank"] == 1
