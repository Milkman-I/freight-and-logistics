from datetime import UTC, datetime
from typing import Any

from app.clients.due import DueClient, extract_items, get_due_client, require_field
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

_SUBMISSION_STATUS_ORDER = {"open": 1, "processing": 2, "completed": 3}


def _find_video_id_check_id(submission: dict[str, Any]) -> str | None:
    """Return checkId if the submission contains a sumsub_video_id external check."""
    for check in submission.get("externalChecks") or []:
        if isinstance(check, dict) and check.get("type") == "sumsub_video_id" and check.get("id"):
            return str(check["id"])
    return None


async def upsert_submission(
    user_id: str,
    submission: dict[str, Any],
    *,
    due_rfi_id: str | None = None,
) -> None:
    """Upsert a Due KYC/KYB submission monotonically (open -> processing -> completed)."""
    submission_id = submission.get("id")
    if not submission_id:
        return

    supabase = get_supabase_client()
    new_status = str(submission.get("status") or "open")
    existing = await supabase.fetch_one(
        "compliance_submissions",
        {"due_submission_id": submission_id},
        columns="status",
    )
    if existing:
        current_status = str(existing.get("status") or "open")
        if _SUBMISSION_STATUS_ORDER.get(new_status, 0) < _SUBMISSION_STATUS_ORDER.get(
            current_status, 0
        ):
            new_status = current_status

    subject = submission.get("subject")
    subject_dict = subject if isinstance(subject, dict) else {}
    row: dict[str, Any] = {
        "user_id": user_id,
        "due_submission_id": submission_id,
        "preset_code": submission.get("presetCode"),
        "subject_kind": subject_dict.get("kind"),
        "is_video_id": _find_video_id_check_id(submission) is not None,
        "status": new_status,
    }
    if due_rfi_id is not None:
        row["due_rfi_id"] = due_rfi_id
    await supabase.upsert_one("compliance_submissions", row, on_conflict="due_submission_id")


async def upsert_rfi(
    user_id: str,
    rfi: dict[str, Any],
    *,
    last_event_at: str | None = None,
) -> None:
    """Upsert an information request and any nested submission."""
    rfi_id = rfi.get("id")
    if not rfi_id:
        return

    supabase = get_supabase_client()
    submissions = rfi.get("submissions") or []
    attempt_count = len(submissions) if isinstance(submissions, list) and submissions else 1
    active_submission_id = rfi.get("submissionId")
    nested_submission = rfi.get("submission")
    if isinstance(nested_submission, dict):
        active_submission_id = active_submission_id or nested_submission.get("id")
        await upsert_submission(user_id, nested_submission, due_rfi_id=rfi_id)

    subject = rfi.get("subject")
    subject_dict = subject if isinstance(subject, dict) else {}
    row: dict[str, Any] = {
        "user_id": user_id,
        "due_rfi_id": rfi_id,
        "kind": rfi.get("kind") or "due_diligence",
        "preset_code": rfi.get("presetCode"),
        "subject_kind": subject_dict.get("kind"),
        "subject_id": rfi.get("subjectId"),
        "active_submission_id": active_submission_id,
        "attempt_count": attempt_count,
        "status": rfi.get("status") or "requested",
    }
    if last_event_at is not None:
        row["last_event_at"] = last_event_at
    await supabase.upsert_one("information_requests", row, on_conflict="due_rfi_id")


def build_open_compliance_tasks(
    profile: dict[str, Any],
    submissions: list[dict[str, Any]],
    rfis: list[dict[str, Any]],
) -> list[ComplianceTask]:
    """Build actionable open compliance tasks from local profile, submissions, and RFIs."""
    if profile.get("status") == "deactivated" or profile.get("kyc_status") == "rejected":
        return []

    rfi_by_id = {r["due_rfi_id"]: r for r in rfis if r.get("due_rfi_id")}
    rfi_by_active_sub = {
        r["active_submission_id"]: r for r in rfis if r.get("active_submission_id")
    }

    tasks: list[ComplianceTask] = []
    kyc_status = profile.get("kyc_status", "not_started")
    for submission in submissions:
        sub_id = submission["due_submission_id"]
        rfi_id = submission.get("due_rfi_id")
        rfi = rfi_by_id.get(rfi_id) if rfi_id else rfi_by_active_sub.get(sub_id)
        if rfi is not None:
            if rfi.get("status") != "requested":
                continue
            tasks.append(
                ComplianceTask(
                    submission_id=sub_id,
                    information_request_id=rfi["due_rfi_id"],
                    kind=rfi.get("kind") or "due_diligence",
                    preset_code=submission.get("preset_code") or rfi.get("preset_code"),
                    subject_kind=submission.get("subject_kind") or rfi.get("subject_kind"),
                    is_video_id=bool(submission.get("is_video_id")),
                    attempt_number=int(rfi.get("attempt_count") or 1),
                    status=submission["status"],
                )
            )
        elif not rfi_id and kyc_status in ("not_started", "incomplete"):
            tasks.append(
                ComplianceTask(
                    submission_id=sub_id,
                    information_request_id=None,
                    kind="base_kyc",
                    preset_code=submission.get("preset_code"),
                    subject_kind=submission.get("subject_kind"),
                    is_video_id=bool(submission.get("is_video_id")),
                    attempt_number=1,
                    status=submission["status"],
                )
            )
    return tasks


async def count_open_compliance_tasks(user_id: str, profile: dict[str, Any]) -> int:
    """Count actionable open compliance tasks for a user."""
    if profile.get("status") == "deactivated" or profile.get("kyc_status") == "rejected":
        return 0
    supabase = get_supabase_client()
    submissions = await supabase.fetch_many(
        "compliance_submissions",
        {"user_id": user_id, "status": "open"},
    )
    rfis = await supabase.fetch_many("information_requests", {"user_id": user_id})
    return len(build_open_compliance_tasks(profile, submissions, rfis))


async def list_endorsements(
    user: CurrentUser,
    *,
    due: DueClient | None = None,
) -> list[EndorsementSummary]:
    """Fetch and persist all Due endorsements for the current user."""
    due = due or get_due_client()
    supabase = get_supabase_client()
    _, due_account_id = await require_due_account(user)
    raw = await due.get("/v1/kyc/endorsements", account_id=due_account_id)
    synced_at = datetime.now(UTC).isoformat()
    results: list[EndorsementSummary] = []
    for item in extract_items(raw):
        code = str(item.get("code") or "")
        endorsement_status = str(item.get("status") or "requested")
        if not code:
            continue
        await supabase.upsert_one(
            "endorsements",
            {
                "user_id": user.id,
                "code": code,
                "status": endorsement_status,
                "last_event_at": synced_at,
            },
            on_conflict="user_id,code",
        )
        results.append(EndorsementSummary(code=code, status=endorsement_status))
    return results


async def request_endorsement(
    user: CurrentUser,
    code: str,
    *,
    due: DueClient | None = None,
) -> EndorsementRequestResponse:
    """Request a Due channel endorsement and persist any returned RFIs/submissions."""
    due = due or get_due_client()
    supabase = get_supabase_client()
    profile, due_account_id = await require_due_account(user)
    if profile.get("kyc_status") != "approved":
        raise DueAPIError(
            403, "kyc_not_approved", "Complete base KYC before requesting endorsements."
        )

    try:
        res = await due.post(f"/v1/kyc/endorsements/{code}", account_id=due_account_id, json_body={})
    except DueAPIError as exc:
        raise DueAPIError(
            exc.status_code,
            exc.code,
            f"{exc.message} (Account: {due_account_id}, Endorsement: {code})",
            fields={**(exc.fields or {}), "due_account_id": due_account_id, "endorsement": code},
        ) from exc
    endorsement_status = str(res.get("status") or "requested")
    await supabase.upsert_one(
        "endorsements",
        {"user_id": user.id, "code": code, "status": endorsement_status},
        on_conflict="user_id,code",
    )

    # Persist initial RFIs & submissions directly from response (Due emits no creation webhook)
    open_sub_id: str | None = None
    for rfi in res.get("informationRequests") or []:
        if not isinstance(rfi, dict):
            continue
        await upsert_rfi(user.id, rfi)
        nested_sub = rfi.get("submission")
        if not open_sub_id and isinstance(nested_sub, dict) and nested_sub.get("status") == "open":
            open_sub_id = nested_sub.get("id")

    candidates = [res.get("submission"), *(res.get("submissions") or [])]
    for submission in candidates:
        if not isinstance(submission, dict):
            continue
        await upsert_submission(user.id, submission)
        if not open_sub_id and submission.get("status") == "open":
            open_sub_id = submission.get("id")

    return EndorsementRequestResponse(
        code=code,
        status=endorsement_status,
        open_submission_id=open_sub_id,
        raw=res,
    )


async def _sync_compliance_state(
    user: CurrentUser,
    due_account_id: str,
    due: DueClient,
) -> list[EndorsementSummary]:
    synced_at = datetime.now(UTC).isoformat()
    for rfi in await due.paginate_items("/v1/information_requests", account_id=due_account_id):
        await upsert_rfi(user.id, rfi, last_event_at=synced_at)

    for submission in await due.paginate_items("/v1/kyc/submissions", account_id=due_account_id):
        await upsert_submission(user.id, submission)

    return await list_endorsements(user, due=due)


async def get_compliance_tasks(
    user: CurrentUser,
    *,
    sync: bool = False,
    due: DueClient | None = None,
) -> ComplianceTasksResponse:
    """Return open compliance tasks and endorsement statuses for the current user."""
    due = due or get_due_client()
    supabase = get_supabase_client()
    profile, due_account_id = await require_due_account(user)

    endorsements: list[EndorsementSummary] | None = None
    if sync:
        endorsements = await _sync_compliance_state(user, due_account_id, due)

    if endorsements is None:
        endorsement_rows = await supabase.fetch_many(
            "endorsements",
            {"user_id": user.id},
            columns="code,status",
        )
        endorsements = [EndorsementSummary(**row) for row in endorsement_rows]

    if profile.get("status") == "deactivated" or profile.get("kyc_status") == "rejected":
        return ComplianceTasksResponse(tasks=[], endorsements=endorsements)

    submissions = await supabase.fetch_many(
        "compliance_submissions",
        {"user_id": user.id, "status": "open"},
    )
    rfis = await supabase.fetch_many("information_requests", {"user_id": user.id})
    tasks = build_open_compliance_tasks(profile, submissions, rfis)
    return ComplianceTasksResponse(tasks=tasks, endorsements=endorsements)


async def get_submission_hosted_link(
    user: CurrentUser,
    submission_id: str,
    *,
    due: DueClient | None = None,
    settings: Settings | None = None,
) -> HostedLinkResponse:
    """Generate a hosted submission or Sumsub video-ID link for an open compliance task."""
    due = due or get_due_client()
    settings = settings or get_settings()
    supabase = get_supabase_client()
    _, due_account_id = await require_due_account(user)

    sub_row = await supabase.fetch_one(
        "compliance_submissions",
        {"user_id": user.id, "due_submission_id": submission_id},
    )
    if not sub_row:
        raise DueAPIError(404, "submission_not_found", "Compliance submission not found.")

    live_sub = await due.get(f"/v1/kyc/submissions/{submission_id}", account_id=due_account_id)
    await upsert_submission(user.id, live_sub)

    check_id = _find_video_id_check_id(live_sub)
    if check_id:
        ext = await due.post(
            f"/v1/kyc/submissions/{submission_id}/external_checks/{check_id}/link",
            account_id=due_account_id,
            json_body={},
        )
        url = (ext.get("url") or ext.get("link")) if isinstance(ext, dict) else None
        if not url:
            raise DueAPIError(
                502,
                "due_malformed_response",
                "Due API response missing video-ID link URL.",
            )
        return HostedLinkResponse(url=str(url), kind="sumsub_video_id")

    session = await due.post(
        "/v1/kyc/sessions",
        account_id=due_account_id,
        json_body={"submissionId": submission_id},
    )
    token = require_field(session, "token", context="kyc session")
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
    """Generate a hosted RFI session link for an information request."""
    due = due or get_due_client()
    settings = settings or get_settings()
    supabase = get_supabase_client()
    _, due_account_id = await require_due_account(user)

    rfi_row = await supabase.fetch_one(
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
    if not url:
        raise DueAPIError(502, "missing_rfi_link", "Due did not return a hosted RFI link.")
    return HostedLinkResponse(url=str(url), kind="rfi_session")
