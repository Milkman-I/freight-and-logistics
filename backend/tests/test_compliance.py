from uuid import uuid4

import httpx
import pytest
import respx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.clients.due import DueClient
from app.core.auth import get_current_user
from app.core.errors import DueAPIError, due_api_error_handler, sqlalchemy_error_handler
from app.db.compliance import get_user_submission, save_rfi, save_submission
from app.db.models import ComplianceSubmission, InformationRequest, Profile
from app.db.profiles import update_profile
from app.routers import compliance as compliance_router
from app.schemas.auth import CurrentUser
from app.services import compliance as compliance_service
from tests.conftest import TestEnv, make_test_settings


def _make_compliance_app(user: CurrentUser) -> FastAPI:
    test_app = FastAPI()
    test_app.add_exception_handler(DueAPIError, due_api_error_handler)  # type: ignore[arg-type]
    test_app.add_exception_handler(SQLAlchemyError, sqlalchemy_error_handler)  # type: ignore[arg-type]
    test_app.include_router(compliance_router.router)
    test_app.dependency_overrides[get_current_user] = lambda: user
    return test_app


@respx.mock
async def test_compliance_endorsements_rfis_submissions_and_links(env: TestEnv) -> None:
    assert hasattr(compliance_service, "sync_endorsements")
    assert hasattr(compliance_service, "create_submission_hosted_link")
    assert hasattr(compliance_service, "create_rfi_hosted_link")

    profile = await env.seed_profile(
        email="jane@example.com",
        due_account_id="acct_c1",
        kyc_status="under_review",
        tos_status="pending",
    )
    user = CurrentUser(id=profile.id, email=profile.email)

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

    app = _make_compliance_app(user)
    with TestClient(app) as client:
        # Endorsement blocked 403 before base KYC approved
        early = client.post("/api/compliance/endorsements/usd_pr_bank_v1")
        assert early.status_code == 403
        assert early.json()["detail"]["code"] == "kyc_not_approved"

        # Approve base KYC and request endorsement with RFI + video-ID submission
        await update_profile(profile.id, kyc_status="approved", tos_status="accepted")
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

        # Seed completed sub + standalone RFI/sub; verify monotonic guard & status normalization
        await save_submission(
            user_id=profile.id,
            due_submission_id="ksub_done_1",
            preset_code="base",
            status="completed",
        )
        await save_rfi(
            user_id=profile.id,
            due_rfi_id="ir_active_match",
            active_submission_id="ksub_no_rfi_fk",
            kind="due_diligence",
            status="requested",
        )
        await save_submission(
            user_id=profile.id,
            due_submission_id="ksub_no_rfi_fk",
            status="open",
        )
        respx.get("https://api.sandbox.due.network/v1/information_requests").mock(
            return_value=httpx.Response(200, json=[])
        )
        respx.get("https://api.sandbox.due.network/v1/kyc/submissions").mock(
            return_value=httpx.Response(
                200,
                json=[
                    {"id": "ksub_done_1", "status": "open", "presetCode": "base"},
                    {"id": "ksub_weird_status", "status": "brand_new_due_state"},
                ],
            )
        )
        # Paginated endorsements across 2 pages + unknown endorsement status safely normalized
        respx.get("https://api.sandbox.due.network/v1/kyc/endorsements").mock(
            side_effect=[
                httpx.Response(
                    200,
                    json={
                        "items": [{"code": "eur_va_named_v1", "status": "awaiting_approval"}],
                        "next": "page_2",
                    },
                ),
                httpx.Response(
                    200,
                    json={
                        "items": [
                            {"code": "usd_pr_bank_v1", "status": "processing_error"},
                            {"code": "gbp_v1", "status": "unexpected_due_state"},
                        ]
                    },
                ),
                httpx.Response(
                    200,
                    json=[
                        {"code": "eur_va_named_v1", "status": "awaiting_approval"},
                        {"code": "usd_pr_bank_v1", "status": "processing_error"},
                    ],
                ),
            ]
        )

        tasks_res = client.get("/api/compliance/tasks?sync=true")
        assert tasks_res.status_code == 200
        body = tasks_res.json()
        assert len(body["tasks"]) == 2
        assert {t["information_request_id"] for t in body["tasks"]} == {
            "ir_eur_1",
            "ir_active_match",
        }
        assert {e["code"]: e["status"] for e in body["endorsements"]} == {
            "eur_va_named_v1": "awaiting_approval",
            "usd_pr_bank_v1": "processing_error",
            "gbp_v1": "processing",
        }

        done_row = await get_user_submission(profile.id, "ksub_done_1")
        assert done_row is not None
        assert done_row.status == "completed"

        weird_row = await get_user_submission(profile.id, "ksub_weird_status")
        assert weird_row is not None
        assert weird_row.status == "processing"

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

        # Standard hosted submission link URL-encodes special token characters
        await save_submission(
            user_id=profile.id,
            due_submission_id="ksub_std_1",
            status="open",
        )
        respx.get("https://api.sandbox.due.network/v1/kyc/submissions/ksub_std_1").mock(
            return_value=httpx.Response(200, json={"id": "ksub_std_1", "status": "open"})
        )
        respx.post("https://api.sandbox.due.network/v1/kyc/sessions").mock(
            return_value=httpx.Response(200, json={"token": "ses+tok/1&x=2"})
        )
        sub_std = client.post("/api/compliance/submissions/ksub_std_1/link")
        assert sub_std.status_code == 200
        assert sub_std.json() == {
            "url": (
                "https://app.sandbox.due.network/kyc_submissions/ksub_std_1"
                "?token=ses%2Btok%2F1%26x%3D2"
            ),
            "kind": "hosted_submission",
        }

        # RFI link: URL-encoded token fallback, missing/non-dict -> 502, closed -> 409
        respx.post("https://api.sandbox.due.network/v1/information_requests/ir_eur_1/session").mock(
            side_effect=[
                httpx.Response(200, json={"token": "rfi+tok=1"}),
                httpx.Response(200, json={}),
                httpx.Response(200, json=["not-a-dict"]),
                httpx.Response(400, json={"message": "Submission must be open"}),
            ]
        )
        rfi_link = client.post("/api/compliance/rfi/ir_eur_1/link")
        assert rfi_link.status_code == 200
        assert rfi_link.json() == {
            "url": "https://app.sandbox.due.network/kyc_submissions/ksub_eur_1?token=rfi%2Btok%3D1",
            "kind": "rfi_session",
        }
        rfi_missing = client.post("/api/compliance/rfi/ir_eur_1/link")
        assert rfi_missing.status_code == 502
        assert rfi_missing.json()["detail"]["code"] == "due_malformed_response"

        rfi_non_dict = client.post("/api/compliance/rfi/ir_eur_1/link")
        assert rfi_non_dict.status_code == 502
        assert rfi_non_dict.json()["detail"]["code"] == "due_malformed_response"

        rfi_closed = client.post("/api/compliance/rfi/ir_eur_1/link")
        assert rfi_closed.status_code == 409
        assert rfi_closed.json()["detail"]["code"] == "submission_not_open"

        # Rejected account returns empty tasks list
        await update_profile(profile.id, kyc_status="rejected")
        rej_tasks = client.get("/api/compliance/tasks?sync=false")
        assert rej_tasks.status_code == 200
        assert rej_tasks.json()["tasks"] == []


async def test_compliance_endorsement_path_traversal_rejected(env: TestEnv) -> None:
    profile = await env.seed_profile(
        email="trav@example.com",
        due_account_id="acct_trav",
        kyc_status="approved",
        tos_status="accepted",
    )
    user = CurrentUser(id=profile.id, email=profile.email)
    app = _make_compliance_app(user)

    with TestClient(app) as client:
        assert client.post("/api/compliance/endorsements/bad$code").status_code == 422
        assert client.post(f"/api/compliance/endorsements/{'a' * 65}").status_code == 422

    # Direct service call rejects path traversal too
    with pytest.raises(DueAPIError) as exc_info:
        await compliance_service.request_endorsement(user, "../accounts")
    assert exc_info.value.status_code == 422
    assert exc_info.value.code == "invalid_schema"


async def test_compliance_monotonic_status_unit(env: TestEnv) -> None:
    profile = await env.seed_profile(email="mono@example.com")

    await compliance_service.upsert_submission(profile.id, {"status": "open"})
    assert await get_user_submission(profile.id, "sub_m1") is None

    await compliance_service.upsert_submission(profile.id, {"id": "sub_m1", "status": "completed"})
    await compliance_service.upsert_submission(profile.id, {"id": "sub_m1", "status": "processing"})
    await compliance_service.upsert_submission(profile.id, {"id": "sub_m1", "status": "open"})
    row = await get_user_submission(profile.id, "sub_m1")
    assert row is not None
    assert row.status == "completed"


@respx.mock
async def test_compliance_task_edge_cases_and_injected_due_client(env: TestEnv) -> None:
    uid = uuid4()
    active_incomplete = Profile(
        id=uid,
        email="edge@example.com",
        canonical_email="edge@example.com",
        status="active",
        kyc_status="incomplete",
    )
    base_sub = ComplianceSubmission(
        user_id=uid,
        due_submission_id="ksub_base_1",
        due_rfi_id=None,
        preset_code="base",
        subject_kind="individual",
        is_video_id=False,
        status="open",
    )
    unmatched_rfi = InformationRequest(
        user_id=uid,
        due_rfi_id="ir_no_sub",
        active_submission_id=None,
        kind="due_diligence",
        preset_code="usd_pr_bank_v1",
        subject_kind="company",
        attempt_count=2,
        status="requested",
    )

    # Open RFI without active_submission_id MUST set submission_id=None (never disguise due_rfi_id!)
    tasks = compliance_service.build_open_compliance_tasks(
        profile=active_incomplete,
        submissions=[base_sub],
        rfis=[unmatched_rfi],
    )
    assert len(tasks) == 2
    assert tasks[0].kind == "base_kyc"
    assert tasks[0].submission_id == "ksub_base_1"
    assert tasks[0].information_request_id is None
    assert tasks[1].information_request_id == "ir_no_sub"
    assert tasks[1].submission_id is None
    assert tasks[1].attempt_number == 2

    # Base-KYC submission is suppressed once kyc_status is under_review
    under_review_profile = Profile(
        id=uid,
        email="edge@example.com",
        canonical_email="edge@example.com",
        status="active",
        kyc_status="under_review",
    )
    assert (
        compliance_service.build_open_compliance_tasks(
            profile=under_review_profile,
            submissions=[base_sub],
            rfis=[],
        )
        == []
    )

    # request_endorsement passes injected due client to sync_profile_from_due
    seeded = await env.seed_profile(
        email="inj@example.com",
        due_account_id="acct_inj_1",
        kyc_status="under_review",
        tos_status="accepted",
    )
    custom_settings = make_test_settings(
        due_api_url="https://custom.due.test", due_api_key="dk_custom"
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
    user = CurrentUser(id=seeded.id, email=seeded.email)
    try:
        res = await compliance_service.request_endorsement(user, "usd_pr_bank_v1", due=custom_due)
        assert res.status == "requested"
        assert sync_route.called
        assert end_route.called

        # sync_endorsements skips profiles lookup when due_account_id is supplied
        profile_reads = 0

        async def spy_require_due_account(*_args: object, **_kwargs: object) -> object:
            nonlocal profile_reads
            profile_reads += 1
            raise AssertionError("Should not query profile when due_account_id is provided")

        env._monkeypatch.setattr(
            "app.services.compliance.require_due_account", spy_require_due_account
        )
        respx.get("https://custom.due.test/v1/kyc/endorsements").mock(
            return_value=httpx.Response(
                200, json=[{"code": "usd_pr_bank_v1", "status": "approved"}]
            )
        )
        ends = await compliance_service.sync_endorsements(
            user, due=custom_due, due_account_id="acct_inj_1"
        )
        assert len(ends) == 1 and ends[0].status == "approved"
        assert profile_reads == 0
    finally:
        await custom_due.aclose()
