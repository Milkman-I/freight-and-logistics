from typing import Any

from app.clients.due import DueClient, get_due_client, require_field
from app.clients.supabase import get_supabase_client
from app.core.auth import CurrentUser, require_due_account, require_verified_user
from app.core.errors import DueAPIError
from app.schemas.transfers import CreateRecipientRequest


async def upsert_recipient(user_id: str, recipient: dict[str, Any]) -> dict[str, Any]:
    """Upsert a Due recipient record into Supabase."""
    details = recipient.get("details") or {}
    row = {
        "user_id": user_id,
        "due_recipient_id": require_field(recipient, "id", context="recipient"),
        "label": recipient.get("label") or recipient.get("name") or "",
        "schema": details.get("schema") or "" if isinstance(details, dict) else "",
        "is_external": bool(recipient.get("isExternal", True)),
        "is_active": bool(recipient.get("isActive", True)),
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
    """List active recipients for the current user, optionally syncing from Due."""
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)

    if sync:
        for recipient in await due.paginate_items(
            "/v1/recipients",
            params={"withDeleted": "true"},
            account_id=due_account_id,
        ):
            if recipient.get("id"):
                await upsert_recipient(user.id, recipient)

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
    """Register a new payout recipient on Due and persist it locally."""
    due = due or get_due_client()
    _, due_account_id = await require_verified_user(user)
    recipient = await due.post(
        "/v1/recipients",
        account_id=due_account_id,
        json_body={
            "name": payload.name.strip(),
            "isExternal": payload.is_external,
            "details": payload.details,
        },
    )
    return await upsert_recipient(user.id, recipient)


async def get_recipient(
    user: CurrentUser,
    recipient_id: str,
    *,
    due: DueClient | None = None,
) -> dict[str, Any]:
    """Fetch and refresh a recipient by local ID."""
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    row = await get_supabase_client().fetch_one(
        "recipients",
        {"id": recipient_id, "user_id": user.id},
    )
    if not row:
        raise DueAPIError(404, "recipient_not_found", "Recipient not found.")
    due_recipient = await due.get(
        f"/v1/recipients/{row['due_recipient_id']}",
        account_id=due_account_id,
    )
    return await upsert_recipient(user.id, due_recipient)


async def delete_recipient(
    user: CurrentUser,
    recipient_id: str,
    *,
    due: DueClient | None = None,
) -> dict[str, Any]:
    """Delete a recipient on Due and soft-deactivate it locally."""
    due = due or get_due_client()
    supabase = get_supabase_client()
    _, due_account_id = await require_due_account(user)
    row = await supabase.fetch_one("recipients", {"id": recipient_id, "user_id": user.id})
    if not row:
        raise DueAPIError(404, "recipient_not_found", "Recipient not found.")

    await due.delete(f"/v1/recipients/{row['due_recipient_id']}", account_id=due_account_id)
    updated = await supabase.update(
        "recipients",
        {"is_active": False},
        {"id": recipient_id, "user_id": user.id},
    )
    if not updated:
        raise DueAPIError(404, "recipient_not_found", "Recipient not found.")
    return updated[0]
