from typing import Any

from app.banks import get_bank_rail
from app.clients.due import DueClient, get_due_client, require_field
from app.core.auth import CurrentUser, require_due_account, require_verified_user
from app.core.errors import DueAPIError
from app.db.recipients import (
    deactivate_recipient,
    get_user_recipient,
    list_active_recipients,
    save_recipient,
)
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
    return await save_recipient(row)


async def list_recipients(
    user: CurrentUser, *, sync: bool = False, due: DueClient | None = None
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

    return await list_active_recipients(user.id)


async def create_recipient(
    user: CurrentUser, payload: CreateRecipientRequest, *, due: DueClient | None = None
) -> dict[str, Any]:
    """Register a new payout recipient on Due and persist it locally."""
    due = due or get_due_client()
    _, due_account_id = await require_verified_user(user)
    details = payload.details
    schema = str(details.get("schema") or "") if isinstance(details, dict) else ""
    if schema.startswith("bank_"):
        details = get_bank_rail(schema).validate_and_normalize_recipient(details)
    recipient = await due.post(
        "/v1/recipients",
        account_id=due_account_id,
        json_body={
            "name": payload.name.strip(),
            "isExternal": payload.is_external,
            "details": details,
        },
    )
    return await upsert_recipient(user.id, recipient)


async def get_recipient(
    user: CurrentUser, recipient_id: str, *, due: DueClient | None = None
) -> dict[str, Any]:
    """Fetch and refresh a recipient by local ID."""
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    row = await get_user_recipient(user.id, recipient_id)
    if not row:
        raise DueAPIError(404, "recipient_not_found", "Recipient not found.")
    due_recipient = await due.get(
        f"/v1/recipients/{row['due_recipient_id']}",
        account_id=due_account_id,
    )
    return await upsert_recipient(user.id, due_recipient)


async def delete_recipient(
    user: CurrentUser, recipient_id: str, *, due: DueClient | None = None
) -> dict[str, Any]:
    """Delete a recipient on Due and soft-deactivate it locally."""
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    row = await get_user_recipient(user.id, recipient_id)
    if not row:
        raise DueAPIError(404, "recipient_not_found", "Recipient not found.")

    await due.delete(f"/v1/recipients/{row['due_recipient_id']}", account_id=due_account_id)
    updated = await deactivate_recipient(user.id, recipient_id)
    if not updated:
        raise DueAPIError(404, "recipient_not_found", "Recipient not found.")
    return updated[0]
