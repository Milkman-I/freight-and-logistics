from typing import Any

from app.clients.supabase import get_supabase_client


async def get_submission(due_submission_id: str, *, user_id: str | None = None, columns: str = "*") -> dict[str, Any] | None:
    """Fetch a compliance submission by Due submission ID."""
    filters: dict[str, Any] = {"due_submission_id": due_submission_id}
    if user_id is not None:
        filters["user_id"] = user_id
    return await get_supabase_client().fetch_one("compliance_submissions", filters, columns=columns)


async def list_open_submissions(user_id: str) -> list[dict[str, Any]]:
    """List open compliance submissions for a user."""
    return await get_supabase_client().fetch_many("compliance_submissions", {"user_id": user_id, "status": "open"})


async def save_submission(row: dict[str, Any]) -> dict[str, Any]:
    """Upsert a compliance submission on due_submission_id."""
    return await get_supabase_client().upsert_one("compliance_submissions", row, on_conflict="due_submission_id")


async def get_rfi(due_rfi_id: str, *, user_id: str | None = None, columns: str = "*") -> dict[str, Any] | None:
    """Fetch an information request (RFI) by Due RFI ID."""
    filters: dict[str, Any] = {"due_rfi_id": due_rfi_id}
    if user_id is not None:
        filters["user_id"] = user_id
    return await get_supabase_client().fetch_one("information_requests", filters, columns=columns)


async def list_user_rfis(user_id: str) -> list[dict[str, Any]]:
    """List all information requests for a user."""
    return await get_supabase_client().fetch_many("information_requests", {"user_id": user_id})


async def save_rfi(row: dict[str, Any]) -> dict[str, Any]:
    """Upsert an information request on due_rfi_id."""
    return await get_supabase_client().upsert_one("information_requests", row, on_conflict="due_rfi_id")


async def update_rfi_event_time(due_rfi_id: str, occurred_at: str) -> None:
    """Update last_event_at on an information request."""
    await get_supabase_client().update("information_requests", {"last_event_at": occurred_at}, {"due_rfi_id": due_rfi_id})


async def get_endorsement(user_id: str, code: str, *, columns: str = "*") -> dict[str, Any] | None:
    """Fetch an endorsement row by user ID and code."""
    return await get_supabase_client().fetch_one("endorsements", {"user_id": user_id, "code": code}, columns=columns)


async def list_user_endorsements(user_id: str, *, codes: list[str] | None = None, columns: str = "code,status") -> list[dict[str, Any]]:
    """List endorsements for a user, optionally filtered by code list."""
    in_filters = {"code": codes} if codes is not None else None
    return await get_supabase_client().fetch_many("endorsements", {"user_id": user_id}, columns=columns, in_filters=in_filters)


async def save_endorsement(row: dict[str, Any]) -> dict[str, Any]:
    """Upsert an endorsement row on (user_id, code)."""
    return await get_supabase_client().upsert_one("endorsements", row, on_conflict="user_id,code")
