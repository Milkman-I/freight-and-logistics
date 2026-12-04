from typing import Any

from app.clients.due import DueClient, get_due_client
from app.clients.supabase import get_supabase_client
from app.config import Settings, get_settings
from app.core.auth import CurrentUser, require_due_account
from app.core.errors import DueAPIError
from app.schemas.onboarding import (
    ComplianceTask,
    ComplianceTasksResponse,
    EndorsementRequestResponse,
    EndorsementSummary,
    HostedLinkResponse,
)


def _has_video_id_check(submission: dict[str, Any]) -> str | None:
    """Return checkId if the submission contains a pending/required sumsub_video_id check."""
    for chk in submission.get("externalChecks") or []:
        if isinstance(chk, dict) and chk.get("type") == "sumsub_video_id" and chk.get("id"):
            return str(chk["id"])
    return None


async def persist_submission_record(
    user_id: str,
    submission: dict[str, Any],
    *,
    due_rfi_id: str | None = None,
) -> None:
    """Upsert a Due KYC/KYB submission monotonically (open -> processing -> completed)."""
    sub_id = submission.get("id")
    if not sub_id:
        return
    sb = get_supabase_client()
    order = {"open": 1, "processing": 2, "completed": 3}
    new_status = str(submission.get("status") or "open")
    existing = await sb.fetch_one(
        "compliance_submissions",
        {"due_submission_id": sub_id},
        columns="status",
    )
    if existing:
        cur_status = str(existing.get("status") or "open")
        if order.get(new_status, 0) < order.get(cur_status, 0):
            new_status = cur_status

    subject = submission.get("subject") or {}
    row: dict[str, Any] = {
        "user_id": user_id,
        "due_submission_id": sub_id,
        "preset_code": submission.get("presetCode"),
        "subject_kind": subject.get("kind"),
        "is_video_id": _has_video_id_check(submission) is not None,
        "status": new_status,
    }
    if due_rfi_id is not None:
        row["due_rfi_id"] = due_rfi_id
    await sb.upsert_one("compliance_submissions", row, on_conflict="due_submission_id")


async def persist_rfi_record(user_id: str, rfi: dict[str, Any]) -> None:
    """Upsert an information request and any nested submission."""
    rfi_id = rfi.get("id")
    if not rfi_id:
        return
    sb = get_supabase_client()
    submissions = rfi.get("submissions") or []
    attempt_count = len(submissions) if isinstance(submissions, list) and submissions else 1
    active_sub_id = rfi.get("submissionId")
    nested_sub = rfi.get("submission")
    if isinstance(nested_sub, dict):
        active_sub_id = active_sub_id or nested_sub.get("id")
        await persist_submission_record(user_id, nested_sub, due_rfi_id=rfi_id)

    await sb.upsert_one(
        "information_requests",
        {
            "user_id": user_id,
            "due_rfi_id": rfi_id,
            "kind": rfi.get("kind") or "due_diligence",
            "preset_code": rfi.get("presetCode"),
            "subject_kind": (rfi.get("subject") or {}).get("kind"),
            "subject_id": rfi.get("subjectId"),
            "active_submission_id": active_sub_id,
            "attempt_count": attempt_count,
            "status": rfi.get("status") or "requested",
        },
        on_conflict="due_rfi_id",
    )


async def list_endorsements(
    user: CurrentUser,
    *,
    due: DueClient | None = None,
) -> list[EndorsementSummary]:
    due = due or get_due_client()
    sb = get_supabase_client()
    _, due_account_id = await require_due_account(user)
    raw = await due.get("/v1/kyc/endorsements", account_id=due_account_id)
    items = raw if isinstance(raw, list) else raw.get("items", [])
    results: list[EndorsementSummary] = []
    for item in items:
        code = str(item.get("code") or "")
        st = str(item.get("status") or "requested")
        if not code:
            continue
        await sb.upsert_one(
            "endorsements",
            {"user_id": user.id, "code": code, "status": st},
            on_conflict="user_id,code",
        )
        results.append(EndorsementSummary(code=code, status=st))
    return results


async def request_endorsement(
    user: CurrentUser,
    code: str,
    *,
    due: DueClient | None = None,
) -> EndorsementRequestResponse:
    due = due or get_due_client()
    sb = get_supabase_client()
    profile, due_account_id = await require_due_account(user)
    if profile.get("kyc_status") != "approved":
        raise DueAPIError(403, "kyc_not_approved", "Complete base KYC before requesting endorsements.")

    res = await due.post(f"/v1/kyc/endorsements/{code}", account_id=due_account_id, json_body={})
    st = str(res.get("status") or "requested")
    await sb.upsert_one(
        "endorsements",
        {"user_id": user.id, "code": code, "status": st},
        on_conflict="user_id,code",
    )

    # Persist initial RFIs & submissions directly from response (Due emits no creation webhook)
    open_sub_id: str | None = None
    for rfi in res.get("informationRequests") or []:
        if isinstance(rfi, dict):
            await persist_rfi_record(user.id, rfi)
            if (
                not open_sub_id
                and isinstance(rfi.get("submission"), dict)
                and rfi["submission"].get("status") == "open"
            ):
                open_sub_id = rfi["submission"].get("id")

    sub = res.get("submission")
    if isinstance(sub, dict):
        await persist_submission_record(user.id, sub)
        if sub.get("status") == "open":
            open_sub_id = open_sub_id or sub.get("id")
    for s in res.get("submissions") or []:
        if isinstance(s, dict):
            await persist_submission_record(user.id, s)
            if not open_sub_id and s.get("status") == "open":
                open_sub_id = s.get("id")

    return EndorsementRequestResponse(
        code=code,
        status=st,
        open_submission_id=open_sub_id,
        raw=res,
    )


async def get_compliance_tasks(
    user: CurrentUser,
    *,
    sync: bool = False,
    due: DueClient | None = None,
) -> ComplianceTasksResponse:
    due = due or get_due_client()
    sb = get_supabase_client()
    profile, due_account_id = await require_due_account(user)

    if sync:
        rfi_resp = await due.get("/v1/information_requests", account_id=due_account_id)
        rfi_items = rfi_resp if isinstance(rfi_resp, list) else rfi_resp.get("items", [])
        for rfi in rfi_items:
            if isinstance(rfi, dict):
                await persist_rfi_record(user.id, rfi)

        sub_resp = await due.get("/v1/kyc/submissions", account_id=due_account_id)
        sub_items = sub_resp if isinstance(sub_resp, list) else sub_resp.get("items", [])
        for s in sub_items:
            if isinstance(s, dict):
                await persist_submission_record(user.id, s)

        await list_endorsements(user, due=due)

    if profile.get("status") == "deactivated" or profile.get("kyc_status") == "rejected":
        end_rows = await sb.fetch_many("endorsements", {"user_id": user.id}, columns="code,status")
        return ComplianceTasksResponse(
            tasks=[],
            endorsements=[EndorsementSummary(**r) for r in end_rows],
        )

    subs_rows = await sb.fetch_many(
        "compliance_submissions",
        {"user_id": user.id, "status": "open"},
    )
    rfis_rows = await sb.fetch_many("information_requests", {"user_id": user.id})
    rfi_by_id = {r["due_rfi_id"]: r for r in rfis_rows}

    tasks: list[ComplianceTask] = []
    kyc_status = profile.get("kyc_status", "not_started")
    for sub in subs_rows:
        rfi_id = sub.get("due_rfi_id")
        if rfi_id:
            rfi = rfi_by_id.get(rfi_id)
            if not rfi or rfi.get("status") != "requested":
                continue
            tasks.append(
                ComplianceTask(
                    submission_id=sub["due_submission_id"],
                    information_request_id=rfi_id,
                    kind=rfi.get("kind") or "due_diligence",
                    preset_code=sub.get("preset_code") or rfi.get("preset_code"),
                    subject_kind=sub.get("subject_kind") or rfi.get("subject_kind"),
                    is_video_id=bool(sub.get("is_video_id")),
                    attempt_number=int(rfi.get("attempt_count") or 1),
                    status=sub["status"],
                )
            )
        elif kyc_status in ("not_started", "incomplete"):
            tasks.append(
                ComplianceTask(
                    submission_id=sub["due_submission_id"],
                    information_request_id=None,
                    kind="base_kyc",
                    preset_code=sub.get("preset_code"),
                    subject_kind=sub.get("subject_kind"),
                    is_video_id=bool(sub.get("is_video_id")),
                    attempt_number=1,
                    status=sub["status"],
                )
            )

    end_rows = await sb.fetch_many("endorsements", {"user_id": user.id}, columns="code,status")
    return ComplianceTasksResponse(
        tasks=tasks,
        endorsements=[EndorsementSummary(**r) for r in end_rows],
    )


async def get_submission_hosted_link(
    user: CurrentUser,
    submission_id: str,
    *,
    due: DueClient | None = None,
    settings: Settings | None = None,
) -> HostedLinkResponse:
    due = due or get_due_client()
    settings = settings or get_settings()
    sb = get_supabase_client()
    _, due_account_id = await require_due_account(user)

    sub_row = await sb.fetch_one(
        "compliance_submissions",
        {"user_id": user.id, "due_submission_id": submission_id},
    )
    if not sub_row:
        raise DueAPIError(404, "submission_not_found", "Compliance submission not found.")

    live_sub = await due.get(f"/v1/kyc/submissions/{submission_id}", account_id=due_account_id)
    await persist_submission_record(user.id, live_sub)

    check_id = _has_video_id_check(live_sub)
    if check_id:
        ext = await due.post(
            f"/v1/kyc/submissions/{submission_id}/external_checks/{check_id}/link",
            account_id=due_account_id,
            json_body={},
        )
        return HostedLinkResponse(url=str(ext["url"]), kind="sumsub_video_id")

    session = await due.post(
        "/v1/kyc/sessions",
        account_id=due_account_id,
        json_body={"submissionId": submission_id},
    )
    token = session["token"]
    base = settings.due_app_url.rstrip("/")
    return HostedLinkResponse(
        url=f"{base}/kyc_submissions/{submission_id}?token={token}",
        kind="hosted_submission",
    )


async def get_rfi_hosted_link(
    user: CurrentUser,
    rfi_id: str,
    *,
    due: DueClient | None = None,
    settings: Settings | None = None,
) -> HostedLinkResponse:
    due = due or get_due_client()
    settings = settings or get_settings()
    sb = get_supabase_client()
    _, due_account_id = await require_due_account(user)

    rfi_row = await sb.fetch_one(
        "information_requests",
        {"user_id": user.id, "due_rfi_id": rfi_id},
    )
    if not rfi_row:
        raise DueAPIError(404, "rfi_not_found", "Information request not found.")

    res = await due.post(
        f"/v1/information_requests/{rfi_id}/session",
        account_id=due_account_id,
        json_body={},
    )
    url = res.get("url") or res.get("link")
    if not url and res.get("token") and rfi_row.get("active_submission_id"):
        sub_id = rfi_row["active_submission_id"]
        url = f"{settings.due_app_url.rstrip('/')}/kyc_submissions/{sub_id}?token={res['token']}"
    return HostedLinkResponse(url=str(url), kind="rfi_session")
