import httpx
import respx
from fastapi.testclient import TestClient

from app.main import app


@respx.mock
def test_compliance_endorsements_rfis_submissions_and_links(env) -> None:
    env.set_user("user-1", "jane@example.com")
    env.seed_profile(due_account_id="acct_c1", kyc_status="under_review", tos_status="pending")
    respx.get("https://api.sandbox.due.network/v1/accounts/acct_c1").mock(
        return_value=httpx.Response(
            200,
            json={
                "status": "onboarding",
                "kyc": {"status": "manual_review"},
                "tos": {"status": "pending"},
            },
        )
    )

    with TestClient(app) as client:
        # Endorsement blocked 403 before base KYC approved
        early = client.post("/api/compliance/endorsements/usd_pr_bank_v1")
        assert early.status_code == 403
        assert early.json()["detail"]["code"] == "kyc_not_approved"

        # Approve base KYC and request endorsement with RFI + video-ID submission
        env.seed_profile(due_account_id="acct_c1", kyc_status="approved", tos_status="accepted")
        respx.post("https://api.sandbox.due.network/v1/kyc/endorsements/eur_va_named_v1").mock(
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
        assert end_req.json()["status"] == "processing"
        assert end_req.json()["open_submission_id"] == "ksub_eur_1"

        # Sync tasks: completed submission must NOT downgrade; standalone sub matches active_submission_id
        env.store["compliance_submissions"].append(
            {
                "user_id": "user-1",
                "due_submission_id": "ksub_done_1",
                "preset_code": "base",
                "status": "completed",
            }
        )
        env.store["information_requests"].append(
            {
                "user_id": "user-1",
                "due_rfi_id": "ir_active_match",
                "active_submission_id": "ksub_no_rfi_fk",
                "kind": "due_diligence",
                "status": "requested",
            }
        )
        env.store["compliance_submissions"].append(
            {
                "user_id": "user-1",
                "due_submission_id": "ksub_no_rfi_fk",
                "status": "open",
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
                json=[
                    {"code": "eur_va_named_v1", "status": "awaiting_approval"},
                    {"code": "usd_pr_bank_v1", "status": "processing_error"},
                ],
            )
        )

        tasks_res = client.get("/api/compliance/tasks?sync=true")
        assert tasks_res.status_code == 200
        body = tasks_res.json()
        assert len(body["tasks"]) == 2
        assert {t["information_request_id"] for t in body["tasks"]} == {
            "ir_eur_1",
            "ir_active_match",
        }
        done_rows = [
            r
            for r in env.store["compliance_submissions"]
            if r["due_submission_id"] == "ksub_done_1"
        ]
        assert done_rows[0]["status"] == "completed"

        ends = client.get("/api/compliance/endorsements")
        assert ends.status_code == 200
        assert len(ends.json()) == 2

        # Video-ID external check uses POST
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
        respx.post(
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

        # RFI link using token fallback & missing link -> 502
        respx.post("https://api.sandbox.due.network/v1/information_requests/ir_eur_1/session").mock(
            side_effect=[
                httpx.Response(200, json={"token": "rfi_tok_1"}),
                httpx.Response(200, json={}),
            ]
        )
        rfi_link = client.post("/api/compliance/rfi/ir_eur_1/link")
        assert rfi_link.status_code == 200
        assert rfi_link.json() == {
            "url": "https://app.sandbox.due.network/kyc_submissions/ksub_eur_1?token=rfi_tok_1",
            "kind": "rfi_session",
        }
        rfi_missing = client.post("/api/compliance/rfi/ir_eur_1/link")
        assert rfi_missing.status_code == 502
        assert rfi_missing.json()["detail"]["code"] == "due_malformed_response"

        # Rejected account returns empty tasks list
        env.seed_profile(due_account_id="acct_c1", kyc_status="rejected", tos_status="accepted")
        rej_tasks = client.get("/api/compliance/tasks")
        assert rej_tasks.status_code == 200
        assert rej_tasks.json()["tasks"] == []


async def test_compliance_monotonic_status_unit(env) -> None:
    from app.services.compliance import upsert_submission

    await upsert_submission("user-1", {"status": "open"})
    assert env.store["compliance_submissions"] == []

    await upsert_submission("user-1", {"id": "sub_m1", "status": "completed"})
    await upsert_submission("user-1", {"id": "sub_m1", "status": "processing"})
    await upsert_submission("user-1", {"id": "sub_m1", "status": "open"})
    assert env.store["compliance_submissions"][0]["status"] == "completed"
