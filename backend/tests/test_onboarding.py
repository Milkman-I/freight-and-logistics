import json

import httpx
import respx
from fastapi.testclient import TestClient

from app.main import app


@respx.mock
def test_business_kyb_onboarding_resume_status_sync_and_links(env) -> None:
    env.set_user("user-1", "ops@acme.io")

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

    with TestClient(app) as client:
        res = client.post(
            "/api/onboarding/account",
            json={
                "type": "business",
                "name": "Acme Logistics LLC",
                "country": "de",
                "category": "freight_forwarding",
                "kyc_return_url": "https://app.example.com/done",
            },
        )
        assert res.status_code == 200
        data = res.json()
        assert data["due_account_id"] == "acct_biz_1"
        assert data["kyc_status"] == "incomplete"
        assert "lang=en&redirect=" in data["tos_url"]
        sent_body = json.loads(acct_route.calls.last.request.content.decode("utf-8"))
        assert sent_body["country"] == "DE"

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
        assert tos.json()["tos_url"] == (
            "https://app.sandbox.due.network/tos/tok_b1?lang=en"
            "&redirect=https%3A%2F%2Fapp.example.com%2Fback"
        )

        # Force new KYC link
        kyc = client.post("/api/onboarding/kyc/link", json={"force": True})
        assert kyc.status_code == 200
        assert json.loads(kyc_session_route.calls.last.request.content.decode("utf-8")) == {
            "force": True
        }

        # Status with ?sync=true updates profile; open_tasks_count matches compliance tasks
        env.store["compliance_submissions"].append(
            {"user_id": "user-1", "due_submission_id": "ksub_open_1", "status": "open"}
        )
        status_res = client.get("/api/onboarding/status?sync=true")
        assert status_res.status_code == 200
        st = status_res.json()
        assert st["kyc_status"] == "under_review"
        assert st["open_tasks_count"] == 0

        env.store["information_requests"].append(
            {
                "user_id": "user-1",
                "due_rfi_id": "ir_open_1",
                "active_submission_id": "ksub_open_1",
                "status": "requested",
            }
        )
        assert client.get("/api/onboarding/status").json()["open_tasks_count"] == 1

        # Approved -> 409; rejected / deactivated -> 403
        env.seed_profile(due_account_id="acct_biz_1", kyc_status="approved", tos_status="accepted")
        assert client.post("/api/onboarding/kyc/link").status_code == 409

        env.seed_profile(due_account_id="acct_biz_1", kyc_status="rejected", tos_status="accepted")
        assert client.post("/api/onboarding/kyc/link").status_code == 403
        assert (
            client.post(
                "/api/onboarding/account",
                json={"type": "business", "name": "Acme", "country": "DE", "category": "freight"},
            ).status_code
            == 403
        )

        env.seed_profile(
            due_account_id="acct_biz_1",
            kyc_status="not_started",
            status="deactivated",
        )
        assert client.post("/api/onboarding/kyc/link").status_code == 403


@respx.mock
def test_onboarding_409_paginated_recovery_and_unit_helpers(env) -> None:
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

    env.set_user("user-1", "jane@example.com")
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
                            "externalId": "user-1",
                            "kyc": {"status": "passed"},
                            "tos": {"status": "weird_state"},
                        }
                    ]
                },
            ),
        ]
    )
    with TestClient(app) as client:
        res = client.post(
            "/api/onboarding/account",
            json={"type": "individual", "name": "Jane", "country": "US", "category": "employed"},
        )
        assert res.status_code == 200
        assert res.json()["due_account_id"] == "acct_rec_1"
        assert res.json()["tos_status"] == "pending"


@respx.mock
def test_onboarding_status_sync_catches_account_deactivation(env) -> None:
    env.set_user("user-1", "jane@example.com")
    env.seed_profile(due_account_id="acct_done", kyc_status="approved", tos_status="accepted")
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
    with TestClient(app) as client:
        res = client.get("/api/onboarding/status?sync=true")
        assert res.status_code == 200
        assert acct_route.called
        assert env.store["profiles"][0]["status"] == "deactivated"
