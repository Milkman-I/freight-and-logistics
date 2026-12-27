import json

import httpx
import respx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.core.auth import get_current_user
from app.core.errors import DueAPIError, due_api_error_handler, sqlalchemy_error_handler
from app.db.compliance import save_rfi, save_submission
from app.db.profiles import get_profile, update_profile
from app.routers import onboarding as onboarding_router
from app.schemas.auth import CurrentUser
from app.services import onboarding as onboarding_service
from tests.conftest import TestEnv


def _make_onboarding_app(user: CurrentUser) -> FastAPI:
    test_app = FastAPI()
    test_app.add_exception_handler(DueAPIError, due_api_error_handler)  # type: ignore[arg-type]
    test_app.add_exception_handler(SQLAlchemyError, sqlalchemy_error_handler)  # type: ignore[arg-type]
    test_app.include_router(onboarding_router.router)
    test_app.dependency_overrides[get_current_user] = lambda: user
    return test_app


@respx.mock
async def test_business_kyb_onboarding_resume_status_sync_and_links(env: TestEnv) -> None:
    assert hasattr(onboarding_service, "create_kyc_link")
    profile = await env.seed_profile(
        email="ops@acme.io",
        full_name="",
        due_account_id=None,
        kyc_status="not_started",
        tos_status="pending",
    )
    user = CurrentUser(id=profile.id, email=profile.email)

    acct_route = respx.post("https://api.sandbox.due.network/v1/accounts").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "acct_biz_1",
                "type": "business",
                "kyc": {"status": "resubmission_required"},
                "tos": {"status": "pending", "token": "tok_b1", "link": "/tos/tok_b1?lang=en"},
            },
        )
    )
    kyc_session_route = respx.post("https://api.sandbox.due.network/v1/kyc/session").mock(
        side_effect=[
            httpx.Response(200, json={"link": "https://app.sandbox.due.network/kyc/b1"}),
            httpx.Response(200, json={"link": "https://app.sandbox.due.network/kyc/b2"}),
            httpx.Response(200, json={"link": "https://app.sandbox.due.network/kyc/b3"}),
        ]
    )
    respx.get("https://api.sandbox.due.network/v1/accounts/acct_biz_1").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "acct_biz_1",
                "kyc": {"status": "manual_review"},
                "tos": {
                    "status": "accepted",
                    "token": "tok_b1",
                    "link": "/tos/tok_b1?lang=en",
                    "acceptedAt": "2026-12-04T06:00:00Z",
                },
            },
        )
    )

    app = _make_onboarding_app(user)
    with TestClient(app) as client:
        res = client.post(
            "/api/onboarding/account",
            json={
                "type": "business",
                "name": "  Acme Logistics LLC  ",
                "country": "de",
                "category": "  freight_forwarding  ",
                "kyc_return_url": "https://app.example.com/done",
            },
        )
        assert res.status_code == 200
        data = res.json()
        assert data["due_account_id"] == "acct_biz_1"
        assert data["kyc_status"] == "incomplete"
        assert data["tos_status"] == "pending"
        assert "lang=en&redirect=" in data["tos_url"]
        sent_body = json.loads(acct_route.calls.last.request.content.decode("utf-8"))
        assert sent_body["country"] == "DE"
        assert sent_body["name"] == "Acme Logistics LLC"
        assert sent_body["category"] == "freight_forwarding"
        assert sent_body["externalId"] == str(profile.id)

        # Calling create/resume again must NOT call POST /v1/accounts twice
        res_resume = client.post(
            "/api/onboarding/account",
            json={"type": "business", "name": "Acme", "country": "DE", "category": "freight"},
        )
        assert res_resume.status_code == 200
        assert acct_route.call_count == 1
        assert res_resume.json()["kyc_url"] == "https://app.sandbox.due.network/kyc/b2"

        # ToS link appends &redirect=
        tos = client.post(
            "/api/onboarding/tos/link",
            json={"redirect_url": "https://app.example.com/back"},
        )
        assert tos.status_code == 200
        assert tos.json() == {
            "tos_status": "pending",
            "tos_url": (
                "https://app.sandbox.due.network/tos/tok_b1?lang=en"
                "&redirect=https%3A%2F%2Fapp.example.com%2Fback"
            ),
        }

        # Force new KYC link
        kyc = client.post("/api/onboarding/kyc/link", json={"force": True})
        assert kyc.status_code == 200
        assert kyc.json() == {
            "kyc_status": "incomplete",
            "kyc_url": "https://app.sandbox.due.network/kyc/b3",
        }
        assert json.loads(kyc_session_route.calls.last.request.content.decode("utf-8")) == {
            "force": True
        }

        # Status with ?sync=true updates profile; open_tasks_count matches compliance tasks
        await save_submission(
            user_id=profile.id,
            due_submission_id="ksub_open_1",
            status="open",
        )
        status_res = client.get("/api/onboarding/status?sync=true")
        assert status_res.status_code == 200
        st = status_res.json()
        assert st["kyc_status"] == "under_review"
        assert st["tos_status"] == "accepted"
        assert st["open_tasks_count"] == 0

        persisted = await get_profile(profile.id)
        assert persisted is not None
        assert persisted.tos_accepted_at is not None

        await save_rfi(
            user_id=profile.id,
            due_rfi_id="ir_open_1",
            kind="due_diligence",
            active_submission_id="ksub_open_1",
            status="requested",
        )
        assert client.get("/api/onboarding/status?sync=false").json()["open_tasks_count"] == 1

        # Approved -> 409; rejected / deactivated -> 403
        await update_profile(profile.id, kyc_status="approved", tos_status="accepted")
        assert client.post("/api/onboarding/kyc/link").status_code == 409

        await update_profile(profile.id, kyc_status="rejected")
        rej_kyc = client.post("/api/onboarding/kyc/link")
        assert rej_kyc.status_code == 403
        assert rej_kyc.json()["detail"]["code"] == "kyc_rejected"
        assert (
            client.post(
                "/api/onboarding/account",
                json={"type": "business", "name": "Acme", "country": "DE", "category": "freight"},
            ).status_code
            == 403
        )

        await update_profile(profile.id, kyc_status="not_started", status="deactivated")
        deact_kyc = client.post("/api/onboarding/kyc/link")
        assert deact_kyc.status_code == 403
        assert deact_kyc.json()["detail"]["code"] == "account_blocked"


async def test_onboarding_rejects_non_http_urls_and_whitespace_fields(env: TestEnv) -> None:
    profile = await env.seed_profile(
        email="val@acme.io", due_account_id="acct_val_1", kyc_status="not_started"
    )
    user = CurrentUser(id=profile.id, email=profile.email)
    app = _make_onboarding_app(user)

    with TestClient(app) as client:
        for bad_url in (
            "javascript:alert(1)",
            "data:text/html,<script>alert(1)</script>",
            "ftp://example.com/return",
            "not-a-url",
            "http://",
        ):
            r_acct = client.post(
                "/api/onboarding/account",
                json={
                    "type": "individual",
                    "name": "Jane Doe",
                    "country": "US",
                    "category": "employed",
                    "kyc_return_url": bad_url,
                },
            )
            assert r_acct.status_code == 422, f"Expected 422 for kyc_return_url={bad_url!r}"

            r_tos = client.post(
                "/api/onboarding/tos/link",
                json={"redirect_url": bad_url},
            )
            assert r_tos.status_code == 422, f"Expected 422 for redirect_url={bad_url!r}"

        # Whitespace-only name or category -> 422
        assert (
            client.post(
                "/api/onboarding/account",
                json={
                    "type": "individual",
                    "name": "   ",
                    "country": "US",
                    "category": "employed",
                },
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/onboarding/account",
                json={
                    "type": "individual",
                    "name": "Jane Doe",
                    "country": "US",
                    "category": "   ",
                },
            ).status_code
            == 422
        )


@respx.mock
async def test_onboarding_409_paginated_recovery_and_non_dict_kyc_session(env: TestEnv) -> None:
    from app.utils.due_mappers import build_tos_url, map_due_kyc_status

    assert map_due_kyc_status(None) == "not_started"
    assert map_due_kyc_status("something_new") == "under_review"
    assert map_due_kyc_status("passed") == "approved"
    assert map_due_kyc_status("failed") == "rejected"
    assert build_tos_url(None, env.settings) is None
    assert (
        build_tos_url("tos/no_slash", env.settings)
        == "https://app.sandbox.due.network/tos/no_slash"
    )
    assert (
        build_tos_url("https://custom.due.network/tos/t1", env.settings)
        == "https://custom.due.network/tos/t1"
    )

    profile = await env.seed_profile(
        email="jane@example.com",
        due_account_id=None,
        kyc_status="not_started",
        tos_status="pending",
    )
    user = CurrentUser(id=profile.id, email=profile.email)

    respx.post("https://api.sandbox.due.network/v1/accounts").mock(
        return_value=httpx.Response(
            409,
            json={"code": "err_account_external_id_conflict", "message": "already exists"},
        )
    )
    respx.get("https://api.sandbox.due.network/v1/accounts/paginate").mock(
        side_effect=[
            httpx.Response(
                200, json={"items": [{"id": "acct_other", "externalId": "u2"}], "next": "c2"}
            ),
            httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "acct_rec_1",
                            "externalId": str(profile.id),
                            "kyc": {"status": "resubmission_required"},
                            "tos": {
                                "status": "weird_state",
                                "acceptedAt": "2026-12-04T06:00:00Z",
                            },
                        }
                    ]
                },
            ),
        ]
    )
    # Non-dict session response must not raise AttributeError
    respx.post("https://api.sandbox.due.network/v1/kyc/session").mock(
        return_value=httpx.Response(200, json=["unexpected-list"])
    )

    app = _make_onboarding_app(user)
    with TestClient(app) as client:
        res = client.post(
            "/api/onboarding/account",
            json={"type": "individual", "name": "Jane", "country": "US", "category": "employed"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["due_account_id"] == "acct_rec_1"
        assert body["tos_status"] == "pending"
        assert body["kyc_status"] == "incomplete"
        assert body["kyc_url"] is None


@respx.mock
async def test_onboarding_status_sync_catches_account_deactivation(env: TestEnv) -> None:
    profile = await env.seed_profile(
        email="jane@example.com",
        due_account_id="acct_done",
        kyc_status="approved",
        tos_status="accepted",
        status="active",
    )
    user = CurrentUser(id=profile.id, email=profile.email)
    acct_route = respx.get("https://api.sandbox.due.network/v1/accounts/acct_done").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "acct_done",
                "status": "deactivated",
                "kyc": {"status": "passed"},
                "tos": {"status": "accepted"},
            },
        )
    )
    app = _make_onboarding_app(user)
    with TestClient(app) as client:
        res = client.get("/api/onboarding/status?sync=true")
        assert res.status_code == 403
        assert res.json()["detail"]["code"] == "account_blocked"
        assert acct_route.called

    persisted = await get_profile(profile.id)
    assert persisted is not None
    assert persisted.status == "deactivated"
