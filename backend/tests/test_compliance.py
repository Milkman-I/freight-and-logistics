import httpx
import respx
from fastapi.testclient import TestClient

from app.clients.due import DueClient
from app.config import Settings
from app.core.auth import CurrentUser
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


@respx.mock
async def test_compliance_task_edge_cases_and_injected_due_client(env) -> None:
    from app.services.compliance import (
        build_open_compliance_tasks,
        list_endorsements,
        request_endorsement,
    )

    # Open RFI without active_submission_id falls back to due_rfi_id;
    # base_kyc submission without RFI is surfaced when kyc_status is not_started/incomplete
    tasks = build_open_compliance_tasks(
        profile={"status": "active", "kyc_status": "incomplete"},
        submissions=[
            {
                "due_submission_id": "ksub_base_1",
                "due_rfi_id": None,
                "preset_code": "base",
                "subject_kind": "individual",
                "is_video_id": False,
                "status": "open",
            }
        ],
        rfis=[
            {
                "due_rfi_id": "ir_no_sub",
                "active_submission_id": None,
                "kind": "due_diligence",
                "preset_code": "usd_pr_bank_v1",
                "subject_kind": "company",
                "attempt_count": 2,
                "status": "requested",
            }
        ],
    )
    assert len(tasks) == 2
    assert tasks[0].kind == "base_kyc"
    assert tasks[0].submission_id == "ksub_base_1"
    assert tasks[0].information_request_id is None
    assert tasks[1].information_request_id == "ir_no_sub"
    assert tasks[1].submission_id == "ir_no_sub"
    assert tasks[1].attempt_number == 2

    # Base-KYC submission is suppressed once kyc_status is under_review/approved
    assert (
        build_open_compliance_tasks(
            profile={"status": "active", "kyc_status": "under_review"},
            submissions=[{"due_submission_id": "ksub_base_1", "status": "open"}],
            rfis=[],
        )
        == []
    )

    # request_endorsement passes injected due client to sync_profile_from_due
    env.seed_profile(due_account_id="acct_inj_1", kyc_status="under_review", tos_status="accepted")
    custom_settings = Settings(
        _env_file=None, due_api_url="https://custom.due.test", due_api_key="dk_custom"
    )
    custom_due = DueClient(custom_settings)
    sync_route = respx.get("https://custom.due.test/v1/accounts/acct_inj_1").mock(
        return_value=httpx.Response(
            200,
            json={"status": "active", "kyc": {"status": "passed"}, "tos": {"status": "accepted"}},
        )
    )
    end_route = respx.post("https://custom.due.test/v1/kyc/endorsements/usd_pr_bank_v1").mock(
        return_value=httpx.Response(200, json={"code": "usd_pr_bank_v1", "status": "requested"})
    )
    user = CurrentUser(id="user-1", email="jane@example.com")
    try:
        res = await request_endorsement(user, "usd_pr_bank_v1", due=custom_due)
        assert res.status == "requested"
        assert sync_route.called
        assert end_route.called

        # list_endorsements skips profiles lookup when due_account_id is supplied
        profile_reads = 0
        orig_fetch_one = env.sb_client.fetch_one

        async def spy_fetch_one(table: str, filters: dict, *, columns: str = "*"):
            nonlocal profile_reads
            if table == "profiles":
                profile_reads += 1
            return await orig_fetch_one(table, filters, columns=columns)

        env._monkeypatch.setattr(env.sb_client, "fetch_one", spy_fetch_one)
        respx.get("https://custom.due.test/v1/kyc/endorsements").mock(
            return_value=httpx.Response(
                200, json=[{"code": "usd_pr_bank_v1", "status": "approved"}]
            )
        )
        ends = await list_endorsements(user, due=custom_due, due_account_id="acct_inj_1")
        assert len(ends) == 1 and ends[0].status == "approved"
        assert profile_reads == 0
    finally:
        await custom_due.aclose()
