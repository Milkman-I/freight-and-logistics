from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.auth import require_admin
from app.schemas.admin import (
    AdminUsersListResponse,
    AdminUserUpdateResponse,
    UpdateUserFeesRequest,
    UpdateUserStatusRequest,
)
from app.services import admin as svc

router = APIRouter(
    prefix="/api/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)


@router.get("/users", response_model=AdminUsersListResponse)
async def list_users(
    search: str | None = Query(default=None),
    limit: int | None = Query(default=None, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> AdminUsersListResponse:
    """List users with their current per-user and effective application fees."""
    return await svc.list_users_with_fees(search=search, limit=limit, offset=offset)


@router.patch("/users/{user_id}/fees", response_model=AdminUserUpdateResponse)
async def update_user_fees(
    user_id: UUID,
    payload: UpdateUserFeesRequest,
) -> AdminUserUpdateResponse:
    """Set or clear per-user application fee overrides for a specific user."""
    return await svc.update_user_fees(user_id, payload)


@router.patch("/users/{user_id}/status", response_model=AdminUserUpdateResponse)
async def update_user_status(
    user_id: UUID,
    payload: UpdateUserStatusRequest,
) -> AdminUserUpdateResponse:
    """Deactivate or reactivate a user account."""
    return await svc.update_user_status(user_id, payload)
