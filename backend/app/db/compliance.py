from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.core.enums import SubmissionStatus
from app.db.models import ComplianceSubmission, Endorsement, InformationRequest
from app.db.session import session_scope, translate_db_error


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
) -> ComplianceSubmission:
    """Upsert a compliance submission on due_submission_id, preserving due_rfi_id if None."""
    try:
        async with session_scope() as session:
            existing = await session.scalar(
                select(ComplianceSubmission).where(
                    ComplianceSubmission.user_id == user_id,
                    ComplianceSubmission.due_submission_id == due_submission_id,
                )
            )
            if existing is not None:
                existing.status = status
                existing.preset_code = preset_code
                existing.subject_kind = subject_kind
                existing.is_video_id = is_video_id
                if due_rfi_id is not None:
                    existing.due_rfi_id = due_rfi_id
                existing.updated_at = datetime.now(UTC)
                submission = existing
            else:
                submission = ComplianceSubmission(
                    user_id=user_id,
                    due_submission_id=due_submission_id,
                    status=status,
                    preset_code=preset_code,
                    subject_kind=subject_kind,
                    is_video_id=is_video_id,
                    due_rfi_id=due_rfi_id,
                )
                session.add(submission)

            await session.commit()
            await session.refresh(submission)
            return submission
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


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
) -> InformationRequest:
    """Upsert an information request (RFI) on due_rfi_id."""
    try:
        async with session_scope() as session:
            existing = await session.scalar(
                select(InformationRequest).where(
                    InformationRequest.user_id == user_id,
                    InformationRequest.due_rfi_id == due_rfi_id,
                )
            )
            if existing is not None:
                existing.kind = kind
                existing.status = status
                existing.preset_code = preset_code
                existing.subject_kind = subject_kind
                existing.subject_id = subject_id
                existing.active_submission_id = active_submission_id
                existing.attempt_count = attempt_count
                existing.updated_at = datetime.now(UTC)
                rfi = existing
            else:
                rfi = InformationRequest(
                    user_id=user_id,
                    due_rfi_id=due_rfi_id,
                    kind=kind,
                    status=status,
                    preset_code=preset_code,
                    subject_kind=subject_kind,
                    subject_id=subject_id,
                    active_submission_id=active_submission_id,
                    attempt_count=attempt_count,
                )
                session.add(rfi)

            await session.commit()
            await session.refresh(rfi)
            return rfi
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc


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
) -> Endorsement:
    """Upsert an endorsement row on (user_id, code)."""
    try:
        async with session_scope() as session:
            existing = await session.scalar(
                select(Endorsement).where(
                    Endorsement.user_id == user_id,
                    Endorsement.code == code,
                )
            )
            if existing is not None:
                existing.status = status
                existing.updated_at = datetime.now(UTC)
                endorsement = existing
            else:
                endorsement = Endorsement(
                    user_id=user_id,
                    code=code,
                    status=status,
                )
                session.add(endorsement)

            await session.commit()
            await session.refresh(endorsement)
            return endorsement
    except SQLAlchemyError as exc:
        raise translate_db_error(exc) from exc
