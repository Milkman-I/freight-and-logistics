from typing import Any

from app.clients.due import DueClient, extract_items, get_due_client, require_field
from app.config import Settings, get_settings
from app.core.auth import CurrentUser, require_due_account, sync_profile_from_due
from app.core.errors import DueAPIError
from app.db.compliance import (
    get_rfi,
    get_submission,
    list_open_submissions,
    list_user_endorsements,
    list_user_rfis,
    save_endorsement,
    save_rfi,
    save_submission,
)
from app.schemas.onboarding import (
    ComplianceTask,
    ComplianceTasksResponse,
    EndorsementRequestResponse,
    EndorsementSummary,
    HostedLinkResponse,
)
from app.utils.due_mappers import find_video_id_check_id

_SUBMISSION_STATUS_ORDER = {"open": 1, "processing": 2, "completed": 3}


async def _sync_compliance_state(
    user: CurrentUser, due_account_id: str, due: DueClient
) -> list[EndorsementSummary]:
    for rfi in await due.paginate_items("/v1/information_requests", account_id=due_account_id):
        await upsert_rfi(user.id, rfi)

    for submission in await due.paginate_items("/v1/kyc/submissions", account_id=due_account_id):
        await upsert_submission(user.id, submission)

    return await list_endorsements(user, due=due, due_account_id=due_account_id)


async def upsert_submission(
    user_id: str, submission: dict[str, Any], *, due_rfi_id: str | None = None
) -> None:
    """Upsert a Due KYC/KYB submission monotonically (open -> processing -> completed)."""
    submission_id = submission.get("id")
    if not submission_id:
        return

    new_status = str(submission.get("status") or "open")
    existing = await get_submission(submission_id, columns="status")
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
        "is_video_id": find_video_id_check_id(submission) is not None,
        "status": new_status,
    }
    if due_rfi_id is not None:
        row["due_rfi_id"] = due_rfi_id
    await save_submission(row)


async def upsert_rfi(user_id: str, rfi: dict[str, Any]) -> None:
    """Upsert an information request and any nested submission."""
    rfi_id = rfi.get("id")
    if not rfi_id:
        return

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
    await save_rfi(row)


def _submission_to_task(
    submission: dict[str, Any],
    rfi_by_id: dict[str, dict[str, Any]],
    rfi_by_active_sub: dict[str, dict[str, Any]],
    kyc_status: str,
) -> tuple[ComplianceTask | None, str | None]:
    sub_id = submission["due_submission_id"]
    rfi_id = submission.get("due_rfi_id")
    rfi = rfi_by_id.get(rfi_id) if rfi_id else rfi_by_active_sub.get(sub_id)
    if rfi is not None:
        matched_rfi_id = rfi["due_rfi_id"]
        if rfi.get("status") != "requested":
            return None, matched_rfi_id
        task = ComplianceTask(
            submission_id=sub_id,
            information_request_id=matched_rfi_id,
            kind=rfi.get("kind") or "due_diligence",
            preset_code=submission.get("preset_code") or rfi.get("preset_code"),
            subject_kind=submission.get("subject_kind") or rfi.get("subject_kind"),
            is_video_id=bool(submission.get("is_video_id")),
            attempt_number=int(rfi.get("attempt_count") or 1),
            status=submission["status"],
        )
        return task, matched_rfi_id

    if not rfi_id and kyc_status in ("not_started", "incomplete"):
        task = ComplianceTask(
            submission_id=sub_id,
            information_request_id=None,
            kind="base_kyc",
            preset_code=submission.get("preset_code"),
            subject_kind=submission.get("subject_kind"),
            is_video_id=bool(submission.get("is_video_id")),
            attempt_number=1,
            status=submission["status"],
        )
        return task, None

    return None, None


def _unmatched_rfi_to_task(rfi: dict[str, Any]) -> ComplianceTask:
    due_rfi_id = rfi["due_rfi_id"]
    return ComplianceTask(
        submission_id=due_rfi_id,
        information_request_id=due_rfi_id,
        kind=rfi.get("kind") or "due_diligence",
        preset_code=rfi.get("preset_code"),
        subject_kind=rfi.get("subject_kind"),
        is_video_id=False,
        attempt_number=int(rfi.get("attempt_count") or 1),
        status="open",
    )


def build_open_compliance_tasks(
    profile: dict[str, Any], submissions: list[dict[str, Any]], rfis: list[dict[str, Any]]
) -> list[ComplianceTask]:
    """Build actionable open compliance tasks from local profile, submissions, and RFIs."""
    if profile.get("status") == "deactivated" or profile.get("kyc_status") == "rejected":
        return []

    rfi_by_id = {r["due_rfi_id"]: r for r in rfis if r.get("due_rfi_id")}
    rfi_by_active_sub = {
        r["active_submission_id"]: r for r in rfis if r.get("active_submission_id")
    }

    tasks: list[ComplianceTask] = []
    matched_rfi_ids: set[str] = set()
    kyc_status = profile.get("kyc_status", "not_started")
    for submission in submissions:
        task, matched_rfi_id = _submission_to_task(
            submission, rfi_by_id, rfi_by_active_sub, kyc_status
        )
        if matched_rfi_id:
            matched_rfi_ids.add(matched_rfi_id)
        if task is not None:
            tasks.append(task)

    for rfi in rfis:
        due_rfi_id = rfi.get("due_rfi_id")
        if (
            not due_rfi_id
            or due_rfi_id in matched_rfi_ids
            or rfi.get("status") != "requested"
            or rfi.get("active_submission_id")
        ):
            continue
        tasks.append(_unmatched_rfi_to_task(rfi))
    return tasks


async def _load_open_tasks(user_id: str, profile: dict[str, Any]) -> list[ComplianceTask]:
    if profile.get("status") == "deactivated" or profile.get("kyc_status") == "rejected":
        return []
    submissions = await list_open_submissions(user_id)
    rfis = await list_user_rfis(user_id)
    return build_open_compliance_tasks(profile, submissions, rfis)


async def count_open_compliance_tasks(user_id: str, profile: dict[str, Any]) -> int:
    """Count actionable open compliance tasks for a user."""
    return len(await _load_open_tasks(user_id, profile))


async def list_endorsements(
    user: CurrentUser, *, due: DueClient | None = None, due_account_id: str | None = None
) -> list[EndorsementSummary]:
    """Fetch and persist all Due endorsements for the current user."""
    due = due or get_due_client()
    if due_account_id is None:
        _, due_account_id = await require_due_account(user)
    raw = await due.get("/v1/kyc/endorsements", account_id=due_account_id)
    results: list[EndorsementSummary] = []
    for item in extract_items(raw):
        code = str(item.get("code") or "")
        endorsement_status = str(item.get("status") or "requested")
        if not code:
            continue
        await save_endorsement(
            {
                "user_id": user.id,
                "code": code,
                "status": endorsement_status,
            }
        )
        results.append(EndorsementSummary(code=code, status=endorsement_status))
    return results


def _map_endorsement_error(exc: DueAPIError) -> DueAPIError:
    lower_msg = exc.message.lower()
    if "not available on any channel" in lower_msg:
        friendly = "This currency account is not available for your account or region right now."
    elif "already exists" in lower_msg:
        friendly = (
            "Verification for this currency has already been requested. "
            "Please refresh to check its status."
        )
    else:
        friendly = exc.message
    return DueAPIError(exc.status_code, exc.code, friendly, fields=exc.fields)


def _extract_open_submission_id(current: str | None, submission: Any) -> str | None:
    if current or not isinstance(submission, dict) or submission.get("status") != "open":
        return current
    return submission.get("id")


async def _persist_endorsement_items(user_id: str, res: dict[str, Any]) -> str | None:
    open_sub_id: str | None = None
    for rfi in res.get("informationRequests") or []:
        if isinstance(rfi, dict):
            await upsert_rfi(user_id, rfi)
            open_sub_id = _extract_open_submission_id(open_sub_id, rfi.get("submission"))

    for submission in [res.get("submission"), *(res.get("submissions") or [])]:
        if isinstance(submission, dict):
            await upsert_submission(user_id, submission)
            open_sub_id = _extract_open_submission_id(open_sub_id, submission)
    return open_sub_id


async def request_endorsement(
    user: CurrentUser, code: str, *, due: DueClient | None = None
) -> EndorsementRequestResponse:
    """Request a Due channel endorsement and persist any returned RFIs/submissions."""
    due = due or get_due_client()
    profile, due_account_id = await require_due_account(user)
    if profile.get("kyc_status") != "approved":
        profile = await sync_profile_from_due(user.id, due_account_id, due=due)
    if profile.get("kyc_status") != "approved":
        raise DueAPIError(
            403, "kyc_not_approved", "Complete base KYC before requesting endorsements."
        )

    try:
        res = await due.post(
            f"/v1/kyc/endorsements/{code}", account_id=due_account_id, json_body={}
        )
    except DueAPIError as exc:
        raise _map_endorsement_error(exc) from exc

    endorsement_status = str(res.get("status") or "requested")
    await save_endorsement({"user_id": user.id, "code": code, "status": endorsement_status})
    open_sub_id = await _persist_endorsement_items(user.id, res)

    return EndorsementRequestResponse(
        code=code,
        status=endorsement_status,
        open_submission_id=open_sub_id,
        raw=res,
    )


async def get_compliance_tasks(
    user: CurrentUser, *, sync: bool = False, due: DueClient | None = None
) -> ComplianceTasksResponse:
    """Return open compliance tasks and endorsement statuses for the current user."""
    due = due or get_due_client()
    profile, due_account_id = await require_due_account(user)

    if sync:
        endorsements = await _sync_compliance_state(user, due_account_id, due)
    else:
        endorsement_rows = await list_user_endorsements(user.id)
        endorsements = [EndorsementSummary(**row) for row in endorsement_rows]

    tasks = await _load_open_tasks(user.id, profile)
    return ComplianceTasksResponse(tasks=tasks, endorsements=endorsements)


def _hosted_submission_url(settings: Settings, submission_id: str, token: Any) -> str:
    return f"{settings.due_app_url.rstrip('/')}/kyc_submissions/{submission_id}?token={token}"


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
    _, due_account_id = await require_due_account(user)

    sub_row = await get_submission(submission_id, user_id=user.id)
    if not sub_row:
        raise DueAPIError(404, "submission_not_found", "Compliance submission not found.")

    live_sub = await due.get(f"/v1/kyc/submissions/{submission_id}", account_id=due_account_id)
    await upsert_submission(user.id, live_sub)

    check_id = find_video_id_check_id(live_sub)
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
    return HostedLinkResponse(
        url=_hosted_submission_url(settings, submission_id, token),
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
    _, due_account_id = await require_due_account(user)

    rfi_row = await get_rfi(rfi_id, user_id=user.id)
    if not rfi_row:
        raise DueAPIError(404, "rfi_not_found", "Information request not found.")

    try:
        res = await due.post(
            f"/v1/information_requests/{rfi_id}/session",
            account_id=due_account_id,
            json_body={},
        )
    except DueAPIError as exc:
        if "submission must be open" in exc.message.lower():
            raise DueAPIError(
                409,
                "submission_not_open",
                "This verification step has already been submitted and is currently under review.",
            ) from exc
        raise
    url = res.get("url") or res.get("link")
    if not url and res.get("token") and rfi_row.get("active_submission_id"):
        url = _hosted_submission_url(settings, rfi_row["active_submission_id"], res["token"])
    if not url:
        raise DueAPIError(502, "due_malformed_response", "Due did not return a hosted RFI link.")
    return HostedLinkResponse(url=str(url), kind="rfi_session")
