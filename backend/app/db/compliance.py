from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import case, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError

from app.core.enums import SubmissionStatus
from app.core.errors import ConflictError
from app.db.models import ComplianceSubmission, Endorsement, InformationRequest
from app.db.session import session_scope, translate_db_error
from app.utils.datetime import ensure_utc


def _newer_where(existing_ts_col: Any, incoming_ts: datetime | None) -> Any:
    """Build SQL WHERE clause enforcing newer-wins on source_updated_at."""
    if incoming_ts is None:
        return existing_ts_col.is_(None)
    return or_(existing_ts_col.is_(None), existing_ts_col <= incoming_ts)


def _submission_rank(col: Any) -> Any:
    return case(
        (col == SubmissionStatus.OPEN.value, 1),
        (col == SubmissionStatus.PROCESSING.value, 2),
        (col == SubmissionStatus.COMPLETED.value, 3),
        else_=0,
    )


# --- Compliance Submissions ---


async def get_user_submission(
    user_id: UUID,
    due_submission_id: str,
) -> ComplianceSubmission | None:
    """Fetch a compliance submission owned by a user by Due submission ID."""
    try:
        async with session_scope() as session:
            stmt = select(ComplianceSubmission).where(
                ComplianceSubmission.user_id == user_id,
                ComplianceSubmission.due_submission_id == due_submission_id,
            )
            return await session.scalar(stmt)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def list_user_submissions(user_id: UUID) -> list[ComplianceSubmission]:
    """List all compliance submissions owned by a user."""
    try:
        async with session_scope() as session:
            stmt = select(ComplianceSubmission).where(ComplianceSubmission.user_id == user_id)
            return list((await session.scalars(stmt)).all())
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def list_user_open_submissions(user_id: UUID) -> list[ComplianceSubmission]:
    """List open compliance submissions for a user."""
    try:
        async with session_scope() as session:
            stmt = select(ComplianceSubmission).where(
                ComplianceSubmission.user_id == user_id,
                ComplianceSubmission.status == SubmissionStatus.OPEN,
            )
            return list((await session.scalars(stmt)).all())
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def save_submission(
    *,
    user_id: UUID,
    due_submission_id: str,
    status: str,
    preset_code: str | None = None,
    subject_kind: str | None = None,
    is_video_id: bool = False,
    due_rfi_id: str | None = None,
    source_updated_at: datetime | None = None,
) -> ComplianceSubmission:
    """Atomically upsert a compliance submission preserving due_rfi_id and monotonic status."""
    norm_source_ts = ensure_utc(source_updated_at) if source_updated_at is not None else None
    now = datetime.now(UTC)
    try:
        async with session_scope() as session:
            insert_stmt = pg_insert(ComplianceSubmission).values(
                user_id=user_id,
                due_submission_id=due_submission_id,
                status=status,
                preset_code=preset_code,
                subject_kind=subject_kind,
                is_video_id=is_video_id,
                due_rfi_id=due_rfi_id,
                source_updated_at=norm_source_ts,
                created_at=now,
                updated_at=now,
            )
            monotonic_status = case(
                (
                    _submission_rank(insert_stmt.excluded.status)
                    >= _submission_rank(ComplianceSubmission.status),
                    insert_stmt.excluded.status,
                ),
                else_=ComplianceSubmission.status,
            )
            upsert_stmt = insert_stmt.on_conflict_do_update(
                index_elements=["due_submission_id"],
                set_={
                    "status": monotonic_status,
                    "preset_code": insert_stmt.excluded.preset_code,
                    "subject_kind": insert_stmt.excluded.subject_kind,
                    "is_video_id": insert_stmt.excluded.is_video_id,
                    "due_rfi_id": func.coalesce(
                        insert_stmt.excluded.due_rfi_id,
                        ComplianceSubmission.due_rfi_id,
                    ),
                    "source_updated_at": func.coalesce(
                        insert_stmt.excluded.source_updated_at,
                        ComplianceSubmission.source_updated_at,
                    ),
                    "updated_at": now,
                },
                where=(ComplianceSubmission.user_id == user_id)
                & _newer_where(ComplianceSubmission.source_updated_at, norm_source_ts),
            ).returning(ComplianceSubmission)
            submission = await session.scalar(upsert_stmt)
            await session.commit()
            if submission is not None:
                return submission
            existing = await session.scalar(
                select(ComplianceSubmission).where(
                    ComplianceSubmission.user_id == user_id,
                    ComplianceSubmission.due_submission_id == due_submission_id,
                )
            )
            if existing is None:
                raise ConflictError(
                    "submission_ownership_conflict",
                    "Compliance submission belongs to a different account.",
                )
            return existing
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


# --- Information Requests (RFIs) ---


async def get_user_rfi(user_id: UUID, due_rfi_id: str) -> InformationRequest | None:
    """Fetch an information request (RFI) owned by a user by Due RFI ID."""
    try:
        async with session_scope() as session:
            stmt = select(InformationRequest).where(
                InformationRequest.user_id == user_id,
                InformationRequest.due_rfi_id == due_rfi_id,
            )
            return await session.scalar(stmt)
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def list_user_rfis(user_id: UUID) -> list[InformationRequest]:
    """List all information requests for a user."""
    try:
        async with session_scope() as session:
            stmt = select(InformationRequest).where(InformationRequest.user_id == user_id)
            return list((await session.scalars(stmt)).all())
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def save_rfi(
    *,
    user_id: UUID,
    due_rfi_id: str,
    kind: str,
    status: str,
    preset_code: str | None = None,
    subject_kind: str | None = None,
    subject_id: str | None = None,
    active_submission_id: str | None = None,
    attempt_count: int = 1,
    source_updated_at: datetime | None = None,
) -> InformationRequest:
    """Atomically upsert an information request (RFI) on due_rfi_id."""
    norm_source_ts = ensure_utc(source_updated_at) if source_updated_at is not None else None
    now = datetime.now(UTC)
    try:
        async with session_scope() as session:
            insert_stmt = pg_insert(InformationRequest).values(
                user_id=user_id,
                due_rfi_id=due_rfi_id,
                kind=kind,
                status=status,
                preset_code=preset_code,
                subject_kind=subject_kind,
                subject_id=subject_id,
                active_submission_id=active_submission_id,
                attempt_count=attempt_count,
                source_updated_at=norm_source_ts,
                created_at=now,
                updated_at=now,
            )
            upsert_stmt = insert_stmt.on_conflict_do_update(
                index_elements=["due_rfi_id"],
                set_={
                    "kind": insert_stmt.excluded.kind,
                    "status": insert_stmt.excluded.status,
                    "preset_code": insert_stmt.excluded.preset_code,
                    "subject_kind": insert_stmt.excluded.subject_kind,
                    "subject_id": insert_stmt.excluded.subject_id,
                    "active_submission_id": insert_stmt.excluded.active_submission_id,
                    "attempt_count": insert_stmt.excluded.attempt_count,
                    "source_updated_at": func.coalesce(
                        insert_stmt.excluded.source_updated_at,
                        InformationRequest.source_updated_at,
                    ),
                    "updated_at": now,
                },
                where=(InformationRequest.user_id == user_id)
                & _newer_where(InformationRequest.source_updated_at, norm_source_ts),
            ).returning(InformationRequest)
            rfi = await session.scalar(upsert_stmt)
            await session.commit()
            if rfi is not None:
                return rfi
            existing = await session.scalar(
                select(InformationRequest).where(
                    InformationRequest.user_id == user_id,
                    InformationRequest.due_rfi_id == due_rfi_id,
                )
            )
            if existing is None:
                raise ConflictError(
                    "rfi_ownership_conflict",
                    "Information request belongs to a different account.",
                )
            return existing
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


# --- Endorsements ---


async def list_user_endorsements(
    user_id: UUID,
    *,
    codes: list[str] | None = None,
) -> list[Endorsement]:
    """List endorsements for a user, optionally filtered by code list."""
    if codes is not None and not codes:
        return []
    try:
        async with session_scope() as session:
            stmt = select(Endorsement).where(Endorsement.user_id == user_id)
            if codes is not None:
                stmt = stmt.where(Endorsement.code.in_(codes))
            return list((await session.scalars(stmt)).all())
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


async def save_endorsement(
    *,
    user_id: UUID,
    code: str,
    status: str,
    source_updated_at: datetime | None = None,
) -> Endorsement:
    """Atomically upsert an endorsement row on (user_id, code)."""
    norm_source_ts = ensure_utc(source_updated_at) if source_updated_at is not None else None
    now = datetime.now(UTC)
    try:
        async with session_scope() as session:
            insert_stmt = pg_insert(Endorsement).values(
                user_id=user_id,
                code=code,
                status=status,
                source_updated_at=norm_source_ts,
                created_at=now,
                updated_at=now,
            )
            upsert_stmt = insert_stmt.on_conflict_do_update(
                index_elements=["user_id", "code"],
                set_={
                    "status": insert_stmt.excluded.status,
                    "source_updated_at": func.coalesce(
                        insert_stmt.excluded.source_updated_at,
                        Endorsement.source_updated_at,
                    ),
                    "updated_at": now,
                },
                where=_newer_where(Endorsement.source_updated_at, norm_source_ts),
            ).returning(Endorsement)
            endorsement = await session.scalar(upsert_stmt)
            await session.commit()
            if endorsement is not None:
                return endorsement
            existing = await session.scalar(
                select(Endorsement).where(
                    Endorsement.user_id == user_id,
                    Endorsement.code == code,
                )
            )
            if existing is None:
                raise ConflictError(
                    "endorsement_conflict",
                    "Endorsement could not be saved due to a concurrent update.",
                )
            return existing
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc
