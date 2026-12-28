import logging
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote
from uuid import UUID

from app.clients.due import DueClient, get_due_client, require_field
from app.config import Settings, get_settings
from app.core.auth import require_due_account, sync_profile_from_due
from app.core.enums import (
    ComplianceTaskKind,
    EndorsementStatus,
    HostedLinkKind,
    KycStatus,
    RfiStatus,
    SubmissionStatus,
    UserStatus,
)
from app.core.errors import (
    ConflictError,
    DueUpstreamError,
    NotFoundError,
    PermissionDeniedError,
)
from app.db.compliance import (
    get_user_rfi,
    get_user_submission,
    list_user_endorsements,
    list_user_open_submissions,
    list_user_rfis,
    save_endorsement,
    save_rfi,
    save_submission,
)
from app.db.models import ComplianceSubmission, InformationRequest, Profile
from app.schemas.auth import CurrentUser
from app.schemas.onboarding import (
    ComplianceTask,
    ComplianceTasksResponse,
    EndorsementRequestResponse,
    EndorsementSummary,
    HostedLinkResponse,
)
from app.utils.datetime import parse_iso_datetime
from app.utils.validation import validate_schema_name

logger = logging.getLogger(__name__)

_SUBMISSION_STATUS_ORDER: dict[SubmissionStatus, int] = {
    SubmissionStatus.OPEN: 1,
    SubmissionStatus.PROCESSING: 2,
    SubmissionStatus.COMPLETED: 3,
}


class ComplianceService:
    """Compliance submissions, RFIs, endorsements, and hosted verification links."""

    def __init__(
        self,
        due: DueClient | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._due = due or get_due_client()
        self._settings = settings or get_settings()

    # --- Static Helpers ---

    @staticmethod
    def _find_video_id_check_id(submission: dict[str, Any]) -> str | None:
        """Return checkId if the submission contains a sumsub_video_id external check."""
        for check in submission.get("externalChecks") or []:
            if (
                isinstance(check, dict)
                and check.get("type") == HostedLinkKind.SUMSUB_VIDEO_ID
                and check.get("id")
            ):
                return str(check["id"])
        return None

    @staticmethod
    def _normalize_submission_status(raw: object) -> SubmissionStatus:
        status = str(raw or "").strip()
        if not status:
            return SubmissionStatus.OPEN
        if status in SubmissionStatus:
            return SubmissionStatus(status)
        logger.warning("Unknown Due submission status %r; defaulting to 'processing'", raw)
        return SubmissionStatus.PROCESSING

    @staticmethod
    def _normalize_endorsement_status(raw: object) -> EndorsementStatus:
        status = str(raw or "").strip()
        if not status:
            return EndorsementStatus.REQUESTED
        if status in EndorsementStatus:
            return EndorsementStatus(status)
        logger.warning("Unknown Due endorsement status %r; defaulting to 'processing'", raw)
        return EndorsementStatus.PROCESSING

    @staticmethod
    def _map_endorsement_error(exc: DueUpstreamError) -> DueUpstreamError:
        lower_msg = exc.message.lower()
        if "not available on any channel" in lower_msg:
            friendly = (
                "This currency account is not available for your account or region right now."
            )
        elif "already exists" in lower_msg:
            friendly = (
                "Verification for this currency has already been requested. "
                "Please refresh to check its status."
            )
        else:
            friendly = exc.message
        return DueUpstreamError(
            exc.status_code,
            exc.code,
            friendly,
            fields=exc.fields,
            request_id=exc.request_id,
            raw=exc.raw,
        )

    @staticmethod
    def _submission_to_task(
        submission: ComplianceSubmission,
        rfi_by_id: dict[str, InformationRequest],
        rfi_by_active_sub: dict[str, InformationRequest],
        kyc_status: str,
    ) -> tuple[ComplianceTask | None, str | None]:
        sub_id = submission.due_submission_id
        rfi_id = submission.due_rfi_id
        rfi = rfi_by_id.get(rfi_id) if rfi_id else rfi_by_active_sub.get(sub_id)
        if rfi is not None:
            matched_rfi_id = rfi.due_rfi_id
            if rfi.status != RfiStatus.REQUESTED:
                return None, matched_rfi_id
            task = ComplianceTask(
                submission_id=sub_id,
                information_request_id=matched_rfi_id,
                kind=rfi.kind or ComplianceTaskKind.DUE_DILIGENCE,
                preset_code=submission.preset_code or rfi.preset_code,
                subject_kind=submission.subject_kind or rfi.subject_kind,
                is_video_id=bool(submission.is_video_id),
                attempt_number=int(rfi.attempt_count or 1),
                status=SubmissionStatus(submission.status),
            )
            return task, matched_rfi_id

        if not rfi_id and kyc_status in (KycStatus.NOT_STARTED, KycStatus.INCOMPLETE):
            task = ComplianceTask(
                submission_id=sub_id,
                information_request_id=None,
                kind=ComplianceTaskKind.BASE_KYC,
                preset_code=submission.preset_code,
                subject_kind=submission.subject_kind,
                is_video_id=bool(submission.is_video_id),
                attempt_number=1,
                status=SubmissionStatus(submission.status),
            )
            return task, None

        return None, None

    @staticmethod
    def _unmatched_rfi_to_task(rfi: InformationRequest) -> ComplianceTask:
        return ComplianceTask(
            submission_id=None,
            information_request_id=rfi.due_rfi_id,
            kind=rfi.kind or ComplianceTaskKind.DUE_DILIGENCE,
            preset_code=rfi.preset_code,
            subject_kind=rfi.subject_kind,
            is_video_id=False,
            attempt_number=int(rfi.attempt_count or 1),
            status=SubmissionStatus.OPEN,
        )

    @classmethod
    def build_open_compliance_tasks(
        cls,
        profile: Profile,
        submissions: list[ComplianceSubmission],
        rfis: list[InformationRequest],
    ) -> list[ComplianceTask]:
        """Build actionable open compliance tasks from local profile, submissions, and RFIs."""
        if profile.status == UserStatus.DEACTIVATED or profile.kyc_status == KycStatus.REJECTED:
            return []

        rfi_by_id = {r.due_rfi_id: r for r in rfis if r.due_rfi_id}
        rfi_by_active_sub = {r.active_submission_id: r for r in rfis if r.active_submission_id}

        tasks: list[ComplianceTask] = []
        matched_rfi_ids: set[str] = set()
        for submission in submissions:
            task, matched_rfi_id = cls._submission_to_task(
                submission, rfi_by_id, rfi_by_active_sub, profile.kyc_status
            )
            if matched_rfi_id:
                matched_rfi_ids.add(matched_rfi_id)
            if task is not None:
                tasks.append(task)

        for rfi in rfis:
            if (
                not rfi.due_rfi_id
                or rfi.due_rfi_id in matched_rfi_ids
                or rfi.status != RfiStatus.REQUESTED
                or rfi.active_submission_id
            ):
                continue
            tasks.append(cls._unmatched_rfi_to_task(rfi))
        return tasks

    # --- Internal Persistence & Sync ---

    def _hosted_submission_url(self, submission_id: str, token: str) -> str:
        base = self._settings.due_app_url.rstrip("/")
        return f"{base}/kyc_submissions/{submission_id}?token={quote(token, safe='')}"

    async def upsert_submission(
        self,
        user_id: UUID,
        submission: dict[str, Any],
        *,
        due_rfi_id: str | None = None,
        source_updated_at: datetime | None = None,
    ) -> None:
        """Upsert a compliance submission row, ignoring stale updates."""
        raw_id = submission.get("id")
        if not raw_id:
            return
        submission_id = str(raw_id)

        new_status = self._normalize_submission_status(submission.get("status"))
        existing = await get_user_submission(user_id, submission_id)
        if existing is not None:
            current_status = self._normalize_submission_status(existing.status)
            if _SUBMISSION_STATUS_ORDER[new_status] < _SUBMISSION_STATUS_ORDER[current_status]:
                new_status = current_status

        subject = submission.get("subject")
        subject_dict = subject if isinstance(subject, dict) else {}
        raw_preset = submission.get("presetCode")
        raw_subject_kind = subject_dict.get("kind")

        await save_submission(
            user_id=user_id,
            due_submission_id=submission_id,
            status=new_status,
            preset_code=str(raw_preset) if raw_preset is not None else None,
            subject_kind=str(raw_subject_kind) if raw_subject_kind is not None else None,
            is_video_id=self._find_video_id_check_id(submission) is not None,
            due_rfi_id=due_rfi_id,
            source_updated_at=source_updated_at or parse_iso_datetime(submission.get("updatedAt")),
        )

    async def _persist_endorsement_items(self, user_id: UUID, res: dict[str, Any]) -> str | None:
        open_sub_id: str | None = None
        for rfi in res.get("informationRequests") or []:
            if isinstance(rfi, dict):
                await self.upsert_rfi(user_id, rfi)
                nested = rfi.get("submission")
                if (
                    open_sub_id is None
                    and isinstance(nested, dict)
                    and nested.get("status") == SubmissionStatus.OPEN
                ):
                    raw_nested_id = nested.get("id")
                    open_sub_id = str(raw_nested_id) if raw_nested_id else None

        for submission in [res.get("submission"), *(res.get("submissions") or [])]:
            if isinstance(submission, dict):
                await self.upsert_submission(user_id, submission)
                if open_sub_id is None and submission.get("status") == SubmissionStatus.OPEN:
                    raw_sub_id = submission.get("id")
                    open_sub_id = str(raw_sub_id) if raw_sub_id else None
        return open_sub_id

    async def _load_open_tasks(self, user_id: UUID, profile: Profile) -> list[ComplianceTask]:
        submissions = await list_user_open_submissions(user_id)
        rfis = await list_user_rfis(user_id)
        return self.build_open_compliance_tasks(profile, submissions, rfis)

    async def _sync_compliance_state(
        self,
        user: CurrentUser,
        due_account_id: str,
    ) -> list[EndorsementSummary]:
        sync_started_at = datetime.now(UTC)
        for rfi in await self._due.paginate_items(
            "/v1/information_requests", account_id=due_account_id
        ):
            rfi_ts = parse_iso_datetime(rfi.get("updatedAt")) or sync_started_at
            await self.upsert_rfi(user.id, rfi, source_updated_at=rfi_ts)

        for submission in await self._due.paginate_items(
            "/v1/kyc/submissions", account_id=due_account_id
        ):
            sub_ts = parse_iso_datetime(submission.get("updatedAt")) or sync_started_at
            await self.upsert_submission(user.id, submission, source_updated_at=sub_ts)

        return await self.sync_endorsements(user, due_account_id=due_account_id)

    # --- Public Compliance API ---

    async def upsert_rfi(
        self,
        user_id: UUID,
        rfi: dict[str, Any],
        *,
        source_updated_at: datetime | None = None,
    ) -> None:
        """Upsert an information request and any nested submission."""
        raw_id = rfi.get("id")
        if not raw_id:
            return
        rfi_id = str(raw_id)
        resolved_ts = source_updated_at or parse_iso_datetime(rfi.get("updatedAt"))

        submissions = rfi.get("submissions") or []
        attempt_count = len(submissions) if isinstance(submissions, list) and submissions else 1
        raw_active_sub = rfi.get("submissionId")
        nested_submission = rfi.get("submission")
        if isinstance(nested_submission, dict):
            raw_active_sub = raw_active_sub or nested_submission.get("id")
            await self.upsert_submission(
                user_id,
                nested_submission,
                due_rfi_id=rfi_id,
                source_updated_at=resolved_ts,
            )

        subject = rfi.get("subject")
        subject_dict = subject if isinstance(subject, dict) else {}
        raw_preset = rfi.get("presetCode")
        raw_subject_kind = subject_dict.get("kind")
        raw_subject_id = rfi.get("subjectId")

        await save_rfi(
            user_id=user_id,
            due_rfi_id=rfi_id,
            kind=str(rfi.get("kind") or ComplianceTaskKind.DUE_DILIGENCE),
            status=str(rfi.get("status") or RfiStatus.REQUESTED),
            preset_code=str(raw_preset) if raw_preset is not None else None,
            subject_kind=str(raw_subject_kind) if raw_subject_kind is not None else None,
            subject_id=str(raw_subject_id) if raw_subject_id is not None else None,
            active_submission_id=str(raw_active_sub) if raw_active_sub is not None else None,
            attempt_count=attempt_count,
            source_updated_at=resolved_ts,
        )

    async def count_open_compliance_tasks(self, user_id: UUID, profile: Profile) -> int:
        """Count actionable open compliance tasks for a user."""
        return len(await self._load_open_tasks(user_id, profile))

    async def get_compliance_tasks(
        self,
        user: CurrentUser,
        *,
        sync: bool = False,
    ) -> ComplianceTasksResponse:
        """Return open compliance tasks and endorsement statuses for the current user."""
        profile, due_account_id = await require_due_account(user)

        if sync:
            endorsements = await self._sync_compliance_state(user, due_account_id)
        else:
            endorsement_rows = await list_user_endorsements(user.id)
            endorsements = [
                EndorsementSummary(
                    code=row.code,
                    status=self._normalize_endorsement_status(row.status),
                )
                for row in endorsement_rows
            ]

        tasks = await self._load_open_tasks(user.id, profile)
        return ComplianceTasksResponse(tasks=tasks, endorsements=endorsements)

    async def sync_endorsements(
        self,
        user: CurrentUser,
        *,
        due_account_id: str | None = None,
    ) -> list[EndorsementSummary]:
        """Fetch and persist all Due endorsements for the current user."""
        if due_account_id is None:
            _, due_account_id = await require_due_account(user)

        sync_started_at = datetime.now(UTC)
        items = await self._due.paginate_items("/v1/kyc/endorsements", account_id=due_account_id)
        results: list[EndorsementSummary] = []
        for item in items:
            code = str(item.get("code") or "")
            if not code:
                continue
            endorsement_status = self._normalize_endorsement_status(item.get("status"))
            item_ts = parse_iso_datetime(item.get("updatedAt")) or sync_started_at
            saved = await save_endorsement(
                user_id=user.id,
                code=code,
                status=endorsement_status,
                source_updated_at=item_ts,
            )
            results.append(
                EndorsementSummary(
                    code=saved.code,
                    status=self._normalize_endorsement_status(saved.status),
                )
            )
        return results

    async def request_endorsement(
        self,
        user: CurrentUser,
        code: str,
    ) -> EndorsementRequestResponse:
        """Request a Due channel endorsement and persist any returned RFIs/submissions."""
        validated_code = validate_schema_name(code)
        profile, due_account_id = await require_due_account(user)
        if profile.kyc_status != KycStatus.APPROVED:
            profile = await sync_profile_from_due(user.id, due_account_id, due=self._due)
        if profile.kyc_status != KycStatus.APPROVED:
            raise PermissionDeniedError(
                "kyc_not_approved", "Complete base KYC before requesting endorsements."
            )

        try:
            res = await self._due.post(
                f"/v1/kyc/endorsements/{validated_code}",
                account_id=due_account_id,
                json_body={},
            )
        except DueUpstreamError as exc:
            raise self._map_endorsement_error(exc) from exc

        res_dict = res if isinstance(res, dict) else {}
        endorsement_status = self._normalize_endorsement_status(res_dict.get("status"))
        await save_endorsement(user_id=user.id, code=validated_code, status=endorsement_status)
        open_sub_id = await self._persist_endorsement_items(user.id, res_dict)

        return EndorsementRequestResponse(
            code=validated_code,
            status=endorsement_status,
            open_submission_id=open_sub_id,
            raw=res_dict,
        )

    async def create_submission_hosted_link(
        self,
        user: CurrentUser,
        submission_id: str,
    ) -> HostedLinkResponse:
        """Generate a hosted submission or Sumsub video-ID link for an open compliance task."""
        _, due_account_id = await require_due_account(user)

        sub_row = await get_user_submission(user.id, submission_id)
        if sub_row is None:
            raise NotFoundError("submission_not_found", "Compliance submission not found.")

        live_sub = await self._due.get(
            f"/v1/kyc/submissions/{submission_id}", account_id=due_account_id
        )
        if isinstance(live_sub, dict):
            await self.upsert_submission(user.id, live_sub)
            check_id = self._find_video_id_check_id(live_sub)
        else:
            check_id = None

        if check_id:
            ext = await self._due.post(
                f"/v1/kyc/submissions/{submission_id}/external_checks/{check_id}/link",
                account_id=due_account_id,
                json_body={},
            )
            url = (ext.get("url") or ext.get("link")) if isinstance(ext, dict) else None
            if not url:
                raise DueUpstreamError(
                    502,
                    "due_malformed_response",
                    "Due API response missing video-ID link URL.",
                )
            return HostedLinkResponse(url=str(url), kind=HostedLinkKind.SUMSUB_VIDEO_ID)

        session = await self._due.post(
            "/v1/kyc/sessions",
            account_id=due_account_id,
            json_body={"submissionId": submission_id},
        )
        token = str(require_field(session, "token", context="kyc session"))
        return HostedLinkResponse(
            url=self._hosted_submission_url(submission_id, token),
            kind=HostedLinkKind.HOSTED_SUBMISSION,
        )

    async def create_rfi_hosted_link(
        self,
        user: CurrentUser,
        rfi_id: str,
    ) -> HostedLinkResponse:
        """Generate a hosted RFI session link for an information request."""
        _, due_account_id = await require_due_account(user)

        rfi_row = await get_user_rfi(user.id, rfi_id)
        if rfi_row is None:
            raise NotFoundError("rfi_not_found", "Information request not found.")

        try:
            res = await self._due.post_object(
                f"/v1/information_requests/{rfi_id}/session",
                account_id=due_account_id,
                json_body={},
            )
        except DueUpstreamError as exc:
            if "submission must be open" in exc.message.lower():
                raise ConflictError(
                    "submission_not_open",
                    "This verification step has already been submitted "
                    "and is currently under review.",
                ) from exc
            raise

        url = res.get("url") or res.get("link")
        token = res.get("token")
        if not url and token and rfi_row.active_submission_id:
            url = self._hosted_submission_url(rfi_row.active_submission_id, str(token))
        if not url:
            raise DueUpstreamError(
                502, "due_malformed_response", "Due did not return a hosted RFI link."
            )
        return HostedLinkResponse(url=str(url), kind=HostedLinkKind.RFI_SESSION)


def get_compliance_service() -> ComplianceService:
    """FastAPI dependency provider for ComplianceService."""
    return ComplianceService()
