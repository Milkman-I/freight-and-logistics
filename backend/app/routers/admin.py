from typing import Any

from fastapi import APIRouter, Depends, Query

from app.core.auth import require_admin
from app.schemas.admin import UpdateUserFeesRequest, UpdateUserStatusRequest
from app.services import admin as svc

router = APIRouter(
    prefix="/api/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)


@router.get("/users")
async def list_users(search: str | None = Query(default=None)) -> dict[str, Any]:
    """List all users with their current per-user and effective application fees."""
    return await svc.list_users_with_fees(search=search)


@router.patch("/users/{user_id}/fees")
async def patch_user_fees(user_id: str, payload: UpdateUserFeesRequest) -> dict[str, Any]:
    """Set or clear per-user application fee overrides for a specific user."""
    return await svc.update_user_fees(user_id, payload)


@router.patch("/users/{user_id}/status")
async def patch_user_status(user_id: str, payload: UpdateUserStatusRequest) -> dict[str, Any]:
    """Block or reactivate a user account."""
    return await svc.update_user_status(user_id, payload)
