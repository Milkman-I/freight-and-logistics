from __future__ import annotations

import json

import httpx
import respx
from fastapi.testclient import TestClient

from app.services.compliance import ComplianceService
from tests.conftest import DUE_SANDBOX_URL, TestEnv


@respx.mock
async def test_onboarding_create_resume_status_sync_and_links(
    env: TestEnv, client: TestClient
) -> None:
    user = await env.seed_profile(
        email="ops@acme.io", due_account_id=None, kyc_status="not_started", tos_status="pending"
    )
    env.set_user(user.id, user.email)

    acct_route = respx.post(f"{DUE_SANDBOX_URL}/v1/accounts").mock(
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
    kyc_route = respx.post(f"{DUE_SANDBOX_URL}/v1/kyc/session").mock(
        return_value=httpx.Response(200, json={"link": "https://app.sandbox.due.network/kyc/b1"})
    )
    respx.get(f"{DUE_SANDBOX_URL}/v1/accounts/acct_biz_1").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "acct_biz_1",
                "status": "active",
                "kyc": {"status": "manual_review"},
                "tos": {
                    "status": "accepted",
                    "link": "/tos/tok_b1?lang=en",
                    "acceptedAt": "2026-12-04T06:00:00Z",
                },
            },
        )
    )

    created = client.post(
        "/api/onboarding/account",
        json={
            "type": "business",
            "name": "Acme Logistics LLC",
            "country": "de",
            "category": "freight_forwarding",
            "kyc_return_url": "https://app.example.com/done",
        },
    )
    assert created.status_code == 200
    assert created.json()["due_account_id"] == "acct_biz_1"
    assert created.json()["kyc_status"] == "incomplete"
    assert "lang=en&redirect=" in created.json()["tos_url"]

    # Calling create/resume again must not re-POST /v1/accounts
    resumed = client.post(
        "/api/onboarding/account",
        json={"type": "business", "name": "Acme", "country": "DE", "category": "freight"},
    )
    assert resumed.status_code == 200
    assert acct_route.call_count == 1

    # Invalid URL schemes rejected
    assert (
        client.post(
            "/api/onboarding/tos/link", json={"redirect_url": "javascript:alert(1)"}
        ).status_code
        == 422
    )
    tos = client.post(
        "/api/onboarding/tos/link", json={"redirect_url": "https://app.example.com/back"}
    )
    assert tos.status_code == 200
    assert "redirect=https%3A%2F%2Fapp.example.com%2Fback" in tos.json()["tos_url"]

    # Force KYC link
    kyc = client.post("/api/onboarding/kyc/link", json={"force": True})
    assert kyc.status_code == 200
    assert json.loads(kyc_route.calls.last.request.content) == {"force": True}

    # Status sync updates profile
    status_res = client.get("/api/onboarding/status?sync=true")
    assert status_res.status_code == 200
    assert status_res.json()["kyc_status"] == "under_review"
    assert status_res.json()["tos_status"] == "accepted"

    # Approved -> 409 on /kyc/link; rejected -> 403
    await env.seed_profile(
        user_id=user.id, email=user.email, due_account_id="acct_biz_1", kyc_status="approved"
    )
    assert client.post("/api/onboarding/kyc/link").status_code == 409

    await env.seed_profile(
        user_id=user.id, email=user.email, due_account_id="acct_biz_1", kyc_status="rejected"
    )
    assert client.post("/api/onboarding/kyc/link").status_code == 403


@respx.mock
async def test_onboarding_409_paginated_recovery(env: TestEnv, client: TestClient) -> None:
    user = await env.seed_profile(
        email="recover@example.com",
        due_account_id=None,
        kyc_status="not_started",
        tos_status="pending",
    )
    env.set_user(user.id, user.email)

    respx.post(f"{DUE_SANDBOX_URL}/v1/accounts").mock(
        return_value=httpx.Response(409, json={"code": "err_account_external_id_conflict"})
    )
    respx.get(f"{DUE_SANDBOX_URL}/v1/accounts/paginate").mock(
        side_effect=[
            httpx.Response(
                200, json={"items": [{"id": "acct_other", "externalId": "other"}], "next": "p2"}
            ),
            httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "acct_recovered",
                            "externalId": str(user.id),
                            "kyc": {"status": "passed"},
                        }
                    ]
                },
            ),
        ]
    )
    res = client.post(
        "/api/onboarding/account",
        json={"type": "individual", "name": "Jane", "country": "US", "category": "employed"},
    )
    assert res.status_code == 200
    assert res.json()["due_account_id"] == "acct_recovered"


@respx.mock
async def test_compliance_endorsements_tasks_links_and_path_traversal_guard(
    env: TestEnv, client: TestClient
) -> None:
    user = await env.seed_profile(
        email="comp@example.com",
        due_account_id="acct_c1",
        kyc_status="approved",
        tos_status="accepted",
    )
    env.set_user(user.id, user.email)

    # Path traversal / invalid endorsement code rejected 422
    assert client.post("/api/compliance/endorsements/bad$code").status_code == 422

    # Request endorsement persists nested RFI & video-ID submission
    respx.post(f"{DUE_SANDBOX_URL}/v1/kyc/endorsements/eur_va_named_v1").mock(
        return_value=httpx.Response(
            200,
            json={
                "code": "eur_va_named_v1",
                "status": "processing",
                "informationRequests": [
                    {
                        "id": "ir_eur_1",
                        "kind": "endorsement",
                        "presetCode": "eur_va_named_v1",
                        "status": "requested",
                        "submission": {
                            "id": "ksub_eur_1",
                            "status": "open",
                            "externalChecks": [{"id": "chk_vid_1", "type": "sumsub_video_id"}],
                        },
                    }
                ],
            },
        )
    )
    req_res = client.post("/api/compliance/endorsements/eur_va_named_v1")
    assert req_res.status_code == 200
    assert req_res.json()["open_submission_id"] == "ksub_eur_1"

    # Monotonic submission status: completed never downgrades back to open
    compliance_svc = ComplianceService(due=env.due_client, settings=env.settings)
    await compliance_svc._upsert_submission(user.id, {"id": "ksub_done", "status": "completed"})
    await compliance_svc._upsert_submission(user.id, {"id": "ksub_done", "status": "open"})

    respx.get(f"{DUE_SANDBOX_URL}/v1/information_requests").mock(
        return_value=httpx.Response(200, json=[])
    )
    respx.get(f"{DUE_SANDBOX_URL}/v1/kyc/submissions").mock(
        return_value=httpx.Response(200, json=[{"id": "ksub_done", "status": "open"}])
    )
    respx.get(f"{DUE_SANDBOX_URL}/v1/kyc/endorsements").mock(
        return_value=httpx.Response(
            200, json=[{"code": "eur_va_named_v1", "status": "awaiting_approval"}]
        )
    )
    tasks_res = client.get("/api/compliance/tasks?sync=true")
    assert tasks_res.status_code == 200
    assert [t["submission_id"] for t in tasks_res.json()["tasks"]] == ["ksub_eur_1"]

    # Video-ID hosted link
    respx.get(f"{DUE_SANDBOX_URL}/v1/kyc/submissions/ksub_eur_1").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "ksub_eur_1",
                "status": "open",
                "externalChecks": [{"id": "chk_vid_1", "type": "sumsub_video_id"}],
            },
        )
    )
    respx.post(
        f"{DUE_SANDBOX_URL}/v1/kyc/submissions/ksub_eur_1/external_checks/chk_vid_1/link"
    ).mock(return_value=httpx.Response(200, json={"url": "https://sumsub.example.com/vid/1"}))
    vid = client.post("/api/compliance/submissions/ksub_eur_1/link")
    assert vid.status_code == 200
    assert vid.json() == {"url": "https://sumsub.example.com/vid/1", "kind": "sumsub_video_id"}

    # Standard hosted submission link URL-encodes token
    await env.seed_submission(user.id, "ksub_std_1", status="open")
    respx.get(f"{DUE_SANDBOX_URL}/v1/kyc/submissions/ksub_std_1").mock(
        return_value=httpx.Response(200, json={"id": "ksub_std_1", "status": "open"})
    )
    respx.post(f"{DUE_SANDBOX_URL}/v1/kyc/sessions").mock(
        return_value=httpx.Response(200, json={"token": "tok+with/chars="})
    )
    std = client.post("/api/compliance/submissions/ksub_std_1/link")
    assert std.status_code == 200
    assert "token=tok%2Bwith%2Fchars%3D" in std.json()["url"]

    # RFI session link with token fallback
    respx.post(f"{DUE_SANDBOX_URL}/v1/information_requests/ir_eur_1/session").mock(
        return_value=httpx.Response(200, json={"token": "rfi_tok_1"})
    )
    rfi_link = client.post("/api/compliance/rfi/ir_eur_1/link")
    assert rfi_link.status_code == 200
    assert rfi_link.json()["kind"] == "rfi_session"

    # Unmatched RFI uses submission_id=None (never disguises due_rfi_id as submission_id)
    unmatched_rfi = await env.seed_rfi(user.id, "ir_no_sub", active_submission_id=None)
    tasks = ComplianceService.build_open_compliance_tasks(user, [], [unmatched_rfi])
    assert len(tasks) == 1
    assert tasks[0].submission_id is None
    assert tasks[0].information_request_id == "ir_no_sub"
