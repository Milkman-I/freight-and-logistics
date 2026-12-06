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
        # 1. Create business KYB account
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
        assert sent_body["type"] == "business"
        assert sent_body["country"] == "DE"
        assert sent_body["kycReturnUrl"] == "https://app.example.com/done"

        # 2. Calling create/resume again must NOT call POST /v1/accounts twice
        res_resume = client.post(
            "/api/onboarding/account",
            json={"type": "business", "name": "Acme", "country": "DE", "category": "freight"},
        )
        assert res_resume.status_code == 200
        assert acct_route.call_count == 1
        assert res_resume.json()["kyc_url"] == "https://app.sandbox.due.network/kyc/b2"

        # 3. ToS link appends ?redirect= or &redirect= properly
        tos = client.post(
            "/api/onboarding/tos/link",
            json={"redirect_url": "https://app.example.com/back"},
        )
        assert tos.status_code == 200
        assert tos.json()["tos_url"] == (
            "https://app.sandbox.due.network/tos/tok_b1?lang=en"
            "&redirect=https%3A%2F%2Fapp.example.com%2Fback"
        )

        # 4. Force new KYC link
        kyc = client.post("/api/onboarding/kyc/link", json={"force": True})
        assert kyc.status_code == 200
        assert json.loads(kyc_session_route.calls.last.request.content.decode("utf-8")) == {
            "force": True
        }

        # 5. Status with ?sync=true updates profile and counts open compliance submissions
        env.store["compliance_submissions"].append(
            {"user_id": "user-1", "due_submission_id": "ksub_open_1", "status": "open"}
        )
        status_res = client.get("/api/onboarding/status?sync=true")
        assert status_res.status_code == 200
        st = status_res.json()
        assert st["kyc_status"] == "under_review"
        assert st["tos_status"] == "accepted"
        assert st["open_tasks_count"] == 1

        # 6. KYC link returns 409 once approved
        env.seed_profile(due_account_id="acct_biz_1", kyc_status="approved", tos_status="accepted")
        already = client.post("/api/onboarding/kyc/link")
        assert already.status_code == 409
        assert already.json()["detail"]["code"] == "kyc_already_approved"


@respx.mock
def test_compliance_endorsements_rfis_submissions_and_links(env) -> None:
    env.set_user("user-1", "jane@example.com")
    env.seed_profile(due_account_id="acct_c1", kyc_status="under_review", tos_status="pending")

    with TestClient(app) as client:
        # Endorsement blocked 403 before base KYC approved
        early = client.post("/api/compliance/endorsements/usd_pr_bank_v1")
        assert early.status_code == 403
        assert early.json()["detail"]["code"] == "kyc_not_approved"

        # Approve base KYC and request endorsement with RFI + standalone submission
        env.seed_profile(due_account_id="acct_c1", kyc_status="approved", tos_status="accepted")
        respx.post("https://api.sandbox.due.network/v1/kyc/endorsements/eur_va_named_v1").mock(
            return_value=httpx.Response(
                200,
                json={
                    "code": "eur_va_named_v1",
                    "status": "requested",
                    "informationRequests": [
                        {
                            "id": "ir_eur_1",
                            "kind": "endorsement",
                            "presetCode": "eur_va_named_v1",
                            "subject": {"kind": "company"},
                            "status": "requested",
                            "submission": {
                                "id": "ksub_eur_1",
                                "status": "open",
                                "presetCode": "eur_va_named_v1",
                                "externalChecks": [{"id": "chk_vid_1", "type": "sumsub_video_id"}],
                            },
                        }
                    ],
                },
            )
        )
        end_req = client.post("/api/compliance/endorsements/eur_va_named_v1")
        assert end_req.status_code == 200
        assert end_req.json()["open_submission_id"] == "ksub_eur_1"

        # Sync tasks from Due: simulate already-completed submission NOT downgraded by open sync
        env.store["compliance_submissions"].append(
            {
                "user_id": "user-1",
                "due_submission_id": "ksub_done_1",
                "preset_code": "base",
                "status": "completed",
            }
        )
        respx.get("https://api.sandbox.due.network/v1/information_requests").mock(
            return_value=httpx.Response(200, json=[])
        )
        respx.get("https://api.sandbox.due.network/v1/kyc/submissions").mock(
            return_value=httpx.Response(
                200,
                json=[{"id": "ksub_done_1", "status": "open", "presetCode": "base"}],
            )
        )
        respx.get("https://api.sandbox.due.network/v1/kyc/endorsements").mock(
            return_value=httpx.Response(
                200,
                json=[{"code": "eur_va_named_v1", "status": "requested"}],
            )
        )

        tasks_res = client.get("/api/compliance/tasks?sync=true")
        assert tasks_res.status_code == 200
        body = tasks_res.json()
        assert len(body["tasks"]) == 1
        assert body["tasks"][0]["submission_id"] == "ksub_eur_1"
        assert body["tasks"][0]["is_video_id"] is True
        done_rows = [
            r
            for r in env.store["compliance_submissions"]
            if r["due_submission_id"] == "ksub_done_1"
        ]
        assert done_rows[0]["status"] == "completed"

        # GET endorsements sync
        ends = client.get("/api/compliance/endorsements")
        assert ends.status_code == 200
        assert ends.json() == [{"code": "eur_va_named_v1", "status": "requested"}]

        # Submission hosted link: sumsub_video_id external check
        respx.get("https://api.sandbox.due.network/v1/kyc/submissions/ksub_eur_1").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": "ksub_eur_1",
                    "status": "open",
                    "externalChecks": [{"id": "chk_vid_1", "type": "sumsub_video_id"}],
                },
            )
        )
        respx.get(
            "https://api.sandbox.due.network/v1/kyc/submissions/ksub_eur_1/external_checks/chk_vid_1/link"
        ).mock(return_value=httpx.Response(200, json={"url": "https://sumsub.example.com/vid/1"}))
        sub_vid = client.post("/api/compliance/submissions/ksub_eur_1/link")
        assert sub_vid.status_code == 200
        assert sub_vid.json() == {
            "url": "https://sumsub.example.com/vid/1",
            "kind": "sumsub_video_id",
        }

        # Standard hosted submission link
        env.store["compliance_submissions"].append(
            {"user_id": "user-1", "due_submission_id": "ksub_std_1", "status": "open"}
        )
        respx.get("https://api.sandbox.due.network/v1/kyc/submissions/ksub_std_1").mock(
            return_value=httpx.Response(200, json={"id": "ksub_std_1", "status": "open"})
        )
        respx.post("https://api.sandbox.due.network/v1/kyc/sessions").mock(
            return_value=httpx.Response(200, json={"token": "ses_tok_1"})
        )
        sub_std = client.post("/api/compliance/submissions/ksub_std_1/link")
        assert sub_std.status_code == 200
        assert sub_std.json() == {
            "url": "https://app.sandbox.due.network/kyc_submissions/ksub_std_1?token=ses_tok_1",
            "kind": "hosted_submission",
        }

        # RFI link using token fallback
        respx.post("https://api.sandbox.due.network/v1/information_requests/ir_eur_1/session").mock(
            return_value=httpx.Response(200, json={"token": "rfi_tok_1"})
        )
        rfi_link = client.post("/api/compliance/rfi/ir_eur_1/link")
        assert rfi_link.status_code == 200
        assert rfi_link.json() == {
            "url": "https://app.sandbox.due.network/kyc_submissions/ksub_eur_1?token=rfi_tok_1",
            "kind": "rfi_session",
        }

        # Ownership / 404 isolation
        assert client.post("/api/compliance/submissions/ksub_other/link").status_code == 404
        assert client.post("/api/compliance/rfi/ir_other/link").status_code == 404

        # Rejected / deactivated account returns empty tasks list
        env.seed_profile(due_account_id="acct_c1", kyc_status="rejected", tos_status="accepted")
        rej_tasks = client.get("/api/compliance/tasks")
        assert rej_tasks.status_code == 200
        assert rej_tasks.json()["tasks"] == []
        assert len(rej_tasks.json()["endorsements"]) == 1


async def test_onboarding_and_compliance_unit_edge_cases(env) -> None:
    from app.services.compliance import persist_submission_record
    from app.services.onboarding import build_tos_url, map_due_kyc_status

    assert map_due_kyc_status(None) == "not_started"
    assert map_due_kyc_status("something_new") == "under_review"
    assert map_due_kyc_status("passed") == "approved"
    assert map_due_kyc_status("failed") == "rejected"

    assert build_tos_url(None, env.settings) is None
    assert (
        build_tos_url("/tos/t1", env.settings, "https://app.example.com/cb")
        == "https://app.sandbox.due.network/tos/t1?redirect=https%3A%2F%2Fapp.example.com%2Fcb"
    )
    assert (
        build_tos_url("https://custom.due.network/tos/t1", env.settings)
        == "https://custom.due.network/tos/t1"
    )

    # Missing id is a no-op
    await persist_submission_record("user-1", {"status": "open"})
    assert env.store["compliance_submissions"] == []

    # Monotonic status: completed -> processing/open must NOT downgrade
    await persist_submission_record("user-1", {"id": "sub_mono", "status": "completed"})
    await persist_submission_record("user-1", {"id": "sub_mono", "status": "processing"})
    await persist_submission_record("user-1", {"id": "sub_mono", "status": "open"})
    assert env.store["compliance_submissions"][0]["status"] == "completed"

    # Monotonic status: processing -> open must NOT downgrade, processing -> completed DOES upgrade
    await persist_submission_record("user-1", {"id": "sub_mono_2", "status": "processing"})
    await persist_submission_record("user-1", {"id": "sub_mono_2", "status": "open"})
    assert env.store["compliance_submissions"][1]["status"] == "processing"
    await persist_submission_record("user-1", {"id": "sub_mono_2", "status": "completed"})
    assert env.store["compliance_submissions"][1]["status"] == "completed"


@respx.mock
def test_onboarding_status_sync_skips_due_when_already_verified(env) -> None:
    env.set_user("user-1", "jane@example.com")
    env.seed_profile(due_account_id="acct_done", kyc_status="approved", tos_status="accepted")
    acct_route = respx.get("https://api.sandbox.due.network/v1/accounts/acct_done").mock(
        return_value=httpx.Response(200, json={"id": "acct_done"})
    )
    with TestClient(app) as client:
        res = client.get("/api/onboarding/status?sync=true")
        assert res.status_code == 200
        assert not acct_route.called


@respx.mock
def test_rfi_missing_link_returns_502(env) -> None:
    env.set_user("user-1", "jane@example.com")
    env.seed_profile(due_account_id="acct_rfi_502")
    env.store["information_requests"].append(
        {"user_id": "user-1", "due_rfi_id": "ir_empty_1", "status": "requested"}
    )
    respx.post("https://api.sandbox.due.network/v1/information_requests/ir_empty_1/session").mock(
        return_value=httpx.Response(200, json={})
    )
    with TestClient(app) as client:
        res = client.post("/api/compliance/rfi/ir_empty_1/link")
        assert res.status_code == 502
        assert res.json()["detail"]["code"] == "missing_rfi_link"
