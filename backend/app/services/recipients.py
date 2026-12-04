from typing import Any

from app.clients.due import DueClient, get_due_client
from app.clients.supabase import get_supabase_client
from app.core.auth import CurrentUser, require_due_account, require_verified_user
from app.core.errors import DueAPIError
from app.schemas.transfers import CreateRecipientRequest


async def _upsert_recipient(user_id: str, rec: dict[str, Any]) -> dict[str, Any]:
    details = rec.get("details") or {}
    row = {
        "user_id": user_id,
        "due_recipient_id": rec["id"],
        "label": rec.get("label") or rec.get("name") or "",
        "schema": details.get("schema") or "",
        "is_external": bool(rec.get("isExternal", True)),
        "is_active": bool(rec.get("isActive", True)),
        "details": details,
    }
    return await get_supabase_client().upsert_one(
        "recipients",
        row,
        on_conflict="due_recipient_id",
    )


async def list_recipients(
    user: CurrentUser,
    *,
    sync: bool = False,
    due: DueClient | None = None,
) -> list[dict[str, Any]]:
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)

    if sync:
        raw = await due.get("/v1/recipients", account_id=due_account_id)
        items = raw if isinstance(raw, list) else raw.get("items", [])
        for rec in items:
            if isinstance(rec, dict) and rec.get("id"):
                await _upsert_recipient(user.id, rec)

    return await get_supabase_client().fetch_many(
        "recipients",
        {"user_id": user.id, "is_active": True},
        order_by="created_at",
        desc=True,
    )


async def create_recipient(
    user: CurrentUser,
    payload: CreateRecipientRequest,
    *,
    due: DueClient | None = None,
) -> dict[str, Any]:
    due = due or get_due_client()
    _, due_account_id = await require_verified_user(user)
    rec = await due.post(
        "/v1/recipients",
        account_id=due_account_id,
        json_body={
            "name": payload.name.strip(),
            "isExternal": payload.is_external,
            "details": payload.details,
        },
    )
    return await _upsert_recipient(user.id, rec)


async def get_recipient(
    user: CurrentUser,
    recipient_id: str,
    *,
    due: DueClient | None = None,
) -> dict[str, Any]:
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    row = await get_supabase_client().fetch_one(
        "recipients",
        {"id": recipient_id, "user_id": user.id},
    )
    if not row:
        raise DueAPIError(404, "recipient_not_found", "Recipient not found.")
    due_rec = await due.get(
        f"/v1/recipients/{row['due_recipient_id']}",
        account_id=due_account_id,
    )
    return await _upsert_recipient(user.id, due_rec)


async def delete_recipient(
    user: CurrentUser,
    recipient_id: str,
    *,
    due: DueClient | None = None,
) -> dict[str, Any]:
    due = due or get_due_client()
    sb = get_supabase_client()
    _, due_account_id = await require_due_account(user)
    row = await sb.fetch_one("recipients", {"id": recipient_id, "user_id": user.id})
    if not row:
        raise DueAPIError(404, "recipient_not_found", "Recipient not found.")

    await due.delete(f"/v1/recipients/{row['due_recipient_id']}", account_id=due_account_id)
    updated = await sb.update(
        "recipients",
        {"is_active": False},
        {"id": recipient_id, "user_id": user.id},
    )
    return updated[0]
