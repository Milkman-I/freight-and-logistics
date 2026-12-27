from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import DueAPIError, due_api_error_handler, sqlalchemy_error_handler
from app.db.profiles import get_profile
from app.routers import admin as admin_router
from tests.conftest import TestEnv, make_test_settings


def _make_admin_app() -> FastAPI:
    test_app = FastAPI()
    test_app.add_exception_handler(DueAPIError, due_api_error_handler)  # type: ignore[arg-type]
    test_app.add_exception_handler(SQLAlchemyError, sqlalchemy_error_handler)  # type: ignore[arg-type]
    test_app.include_router(admin_router.router)
    return test_app


def _with_admin_key(env: TestEnv, key: str = "super-secret-admin-key") -> None:
    patched = make_test_settings(**{**env.settings.model_dump(), "admin_api_key": key})
    env._monkeypatch.setattr("app.core.auth.get_settings", lambda: patched)
    env._monkeypatch.setattr("app.services.admin.get_settings", lambda: patched)


def test_admin_requires_valid_key(env: TestEnv) -> None:
    app = _make_admin_app()
    uid = uuid4()
    with TestClient(app) as client:
        # 1. ADMIN_API_KEY not configured -> 503
        unconfigured = make_test_settings(**{**env.settings.model_dump(), "admin_api_key": ""})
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
                f"/api/admin/users/{uid}/fees",
                json={"app_fee_bps": 50},
                headers={"X-Admin-Key": "wrong-key"},
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/api/admin/users/{uid}/status",
                json={"status": "deactivated"},
                headers={"X-Admin-Key": "wrong-key"},
            ).status_code
            == 403
        )


async def test_admin_list_users_search_pagination_and_telegram_bot_shape(env: TestEnv) -> None:
    _with_admin_key(env, "secret-123")
    jane = await env.seed_profile(
        email="jane@example.com",
        full_name="Jane Doe",
        due_account_id="acct_u1",
        kyc_status="approved",
        tos_status="accepted",
        app_fee_bps=250,
        app_fee_amount=Decimal("0"),
    )
    bob = await env.seed_profile(
        email="bob@freight.xyz",
        full_name="Bob Logistics",
        account_type="business",
        country="GB",
        due_account_id="acct_u2",
        kyc_status="approved",
        tos_status="accepted",
        app_fee_bps=75,
        app_fee_amount=Decimal("1.25"),
    )
    carol = await env.seed_profile(
        email="carol@shipping.io",
        full_name="Carol Carrier",
        due_account_id="acct_u3",
        kyc_status="under_review",
        tos_status="pending",
        app_fee_bps=100,
        app_fee_amount=Decimal("0.5"),
    )

    headers = {"X-Admin-Key": "secret-123"}
    app = _make_admin_app()
    with TestClient(app) as client:
        # telegram_bot compatibility: limit/offset omitted, defaults + effective_app_fee_* present
        res = client.get("/api/admin/users", headers=headers)
        assert res.status_code == 200
        body = res.json()
        assert body["defaults"] == {"app_fee_bps": 250, "app_fee_amount": 0.0}
        assert len(body["users"]) == 3

        bob_row = next(u for u in body["users"] if u["id"] == str(bob.id))
        assert bob_row["app_fee_bps"] == 75
        assert bob_row["app_fee_amount"] == 1.25
        assert bob_row["effective_app_fee_bps"] == 75
        assert bob_row["effective_app_fee_amount"] == 1.25

        jane_row = next(u for u in body["users"] if u["id"] == str(jane.id))
        assert jane_row["app_fee_bps"] == 250
        assert jane_row["app_fee_amount"] == 0.0
        assert jane_row["effective_app_fee_bps"] == 250
        assert jane_row["effective_app_fee_amount"] == 0.0

        # Search filter pushed to DB
        filtered = client.get("/api/admin/users?search=bob", headers=headers)
        assert filtered.status_code == 200
        assert [u["id"] for u in filtered.json()["users"]] == [str(bob.id)]

        by_uuid = client.get(f"/api/admin/users?search={carol.id}", headers=headers)
        assert by_uuid.status_code == 200
        assert [u["id"] for u in by_uuid.json()["users"]] == [str(carol.id)]

        # Optional pagination (limit & offset)
        page1 = client.get("/api/admin/users?limit=2&offset=0", headers=headers)
        assert page1.status_code == 200
        assert len(page1.json()["users"]) == 2

        page2 = client.get("/api/admin/users?limit=2&offset=2", headers=headers)
        assert page2.status_code == 200
        assert len(page2.json()["users"]) == 1

        all_paged_ids = {u["id"] for u in page1.json()["users"] + page2.json()["users"]}
        assert all_paged_ids == {str(jane.id), str(bob.id), str(carol.id)}

        # Pagination query validation
        assert client.get("/api/admin/users?limit=0", headers=headers).status_code == 422
        assert client.get("/api/admin/users?limit=501", headers=headers).status_code == 422
        assert client.get("/api/admin/users?offset=-1", headers=headers).status_code == 422


async def test_admin_update_fees_and_validation(env: TestEnv) -> None:
    _with_admin_key(env, "secret-123")
    jane = await env.seed_profile(
        email="jane@example.com",
        due_account_id="acct_u1",
        app_fee_bps=250,
        app_fee_amount=Decimal("0"),
    )
    headers = {"X-Admin-Key": "secret-123"}
    app = _make_admin_app()

    with TestClient(app) as client:
        # Update Jane's fee to 50 bps and 0.50 flat
        upd = client.patch(
            f"/api/admin/users/{jane.id}/fees",
            json={"app_fee_bps": 50, "app_fee_amount": "0.5"},
            headers=headers,
        )
        assert upd.status_code == 200
        user_data = upd.json()["user"]
        assert UUID(user_data["id"]) == jane.id
        assert user_data["app_fee_bps"] == 50
        assert user_data["effective_app_fee_bps"] == 50
        assert user_data["app_fee_amount"] == 0.5
        assert user_data["effective_app_fee_amount"] == 0.5

        # Reset app_fee_bps back to global default (250), leave app_fee_amount untouched
        reset = client.patch(
            f"/api/admin/users/{jane.id}/fees",
            json={"app_fee_bps": None},
            headers=headers,
        )
        assert reset.status_code == 200
        assert reset.json()["user"]["app_fee_bps"] == 250
        assert reset.json()["user"]["effective_app_fee_bps"] == 250
        assert reset.json()["user"]["app_fee_amount"] == 0.5

        # Empty body -> 400
        empty = client.patch(f"/api/admin/users/{jane.id}/fees", json={}, headers=headers)
        assert empty.status_code == 400
        assert empty.json()["detail"]["code"] == "no_fee_fields_provided"

        # Unknown valid UUID -> 404
        missing = client.patch(
            f"/api/admin/users/{uuid4()}/fees",
            json={"app_fee_bps": 25},
            headers=headers,
        )
        assert missing.status_code == 404
        assert missing.json()["detail"]["code"] == "user_not_found"

        # Invalid UUID path parameter -> 422
        assert (
            client.patch(
                "/api/admin/users/not-a-uuid/fees",
                json={"app_fee_bps": 25},
                headers=headers,
            ).status_code
            == 422
        )

        # Negative app_fee_amount and out-of-range bps -> 422
        assert (
            client.patch(
                f"/api/admin/users/{jane.id}/fees",
                json={"app_fee_amount": -1},
                headers=headers,
            ).status_code
            == 422
        )
        assert (
            client.patch(
                f"/api/admin/users/{jane.id}/fees",
                json={"app_fee_bps": -1001},
                headers=headers,
            ).status_code
            == 422
        )
        assert (
            client.patch(
                f"/api/admin/users/{jane.id}/fees",
                json={"app_fee_bps": 10001},
                headers=headers,
            ).status_code
            == 422
        )


async def test_admin_deactivate_reactivate_and_reject_blocked_status(env: TestEnv) -> None:
    _with_admin_key(env, "secret-123")
    user = await env.seed_profile(
        email="user@freight.xyz",
        full_name="Target User",
        due_account_id="acct_b1",
        status="active",
    )
    headers = {"X-Admin-Key": "secret-123"}
    app = _make_admin_app()

    with TestClient(app) as client:
        # Legacy "blocked" value rejected (DB CHECK allows only 'active' | 'deactivated')
        bad_status = client.patch(
            f"/api/admin/users/{user.id}/status",
            headers=headers,
            json={"status": "blocked"},
        )
        assert bad_status.status_code == 422

        # Invalid UUID -> 422
        assert (
            client.patch(
                "/api/admin/users/not-a-uuid/status",
                headers=headers,
                json={"status": "deactivated"},
            ).status_code
            == 422
        )

        # Deactivate -> 200 and persisted
        res_deact = client.patch(
            f"/api/admin/users/{user.id}/status",
            headers=headers,
            json={"status": "deactivated"},
        )
        assert res_deact.status_code == 200
        assert res_deact.json()["user"]["status"] == "deactivated"

        persisted = await get_profile(user.id)
        assert persisted is not None
        assert persisted.status == "deactivated"

        # Reactivate -> 200 and persisted
        res_react = client.patch(
            f"/api/admin/users/{user.id}/status",
            headers=headers,
            json={"status": "active"},
        )
        assert res_react.status_code == 200
        assert res_react.json()["user"]["status"] == "active"

        persisted_active = await get_profile(user.id)
        assert persisted_active is not None
        assert persisted_active.status == "active"

        # Unknown UUID -> 404
        missing = client.patch(
            f"/api/admin/users/{uuid4()}/status",
            headers=headers,
            json={"status": "deactivated"},
        )
        assert missing.status_code == 404
        assert missing.json()["detail"]["code"] == "user_not_found"
