from typing import Any
from uuid import UUID

from app.banks import get_bank_rail
from app.clients.due import DueClient, get_due_client, require_field
from app.core.auth import require_due_account, require_verified_user
from app.core.errors import DueUpstreamError, NotFoundError
from app.db.models import Recipient
from app.db.recipients import (
    deactivate_user_recipient,
    get_user_recipient,
    list_user_active_recipients,
    save_recipient,
)
from app.schemas.auth import CurrentUser
from app.schemas.transfers import CreateRecipientRequest, RecipientResponse


class RecipientService:
    """Manage payout recipients synced between Due and PostgreSQL."""

    def __init__(self, due: DueClient | None = None) -> None:
        self._due = due or get_due_client()

    @staticmethod
    async def _upsert_recipient(user_id: UUID, recipient: dict[str, Any]) -> Recipient:
        """Upsert a Due recipient record into PostgreSQL."""
        raw_details = recipient.get("details")
        details = raw_details if isinstance(raw_details, dict) else {}
        due_recipient_id = str(require_field(recipient, "id", context="recipient"))
        label = str(recipient.get("label") or recipient.get("name") or "")
        schema = str(details.get("schema") or "").strip().lower()
        return await save_recipient(
            user_id=user_id,
            due_recipient_id=due_recipient_id,
            label=label,
            schema=schema,
            is_external=bool(recipient.get("isExternal", True)),
            is_active=bool(recipient.get("isActive", True)),
            details=details,
        )

    async def list_recipients(
        self,
        user: CurrentUser,
        *,
        sync: bool = False,
    ) -> list[RecipientResponse]:
        """List active recipients for the current user, optionally syncing from Due."""
        _, due_account_id = await require_due_account(user)

        if sync:
            for recipient in await self._due.paginate_items(
                "/v1/recipients",
                params={"withDeleted": "true"},
                account_id=due_account_id,
            ):
                if recipient.get("id"):
                    await self._upsert_recipient(user.id, recipient)

        rows = await list_user_active_recipients(user.id)
        return [RecipientResponse.model_validate(r) for r in rows]

    async def create_recipient(
        self,
        user: CurrentUser,
        payload: CreateRecipientRequest,
    ) -> RecipientResponse:
        """Register a new payout recipient on Due and persist it locally."""
        _, due_account_id = await require_verified_user(user, due=self._due)

        details = payload.details
        schema = str(details.get("schema") or "").strip().lower()
        if schema.startswith("bank_"):
            details = get_bank_rail(schema).validate_and_normalize_recipient(details)

        recipient = await self._due.post(
            "/v1/recipients",
            account_id=due_account_id,
            json_body={
                "name": payload.name.strip(),
                "isExternal": payload.is_external,
                "details": details,
            },
        )
        if not isinstance(recipient, dict):
            raise DueUpstreamError(
                502,
                "due_malformed_response",
                "Due API returned an unexpected recipient payload.",
            )
        saved = await self._upsert_recipient(user.id, recipient)
        return RecipientResponse.model_validate(saved)

    async def get_recipient(
        self,
        user: CurrentUser,
        recipient_id: UUID,
        *,
        sync: bool = True,
    ) -> RecipientResponse:
        """Fetch a recipient by local ID, optionally refreshing from Due."""
        _, due_account_id = await require_due_account(user)
        row = await get_user_recipient(user.id, recipient_id)
        if row is None:
            raise NotFoundError("recipient_not_found", "Recipient not found.")
        if sync:
            due_recipient = await self._due.get(
                f"/v1/recipients/{row.due_recipient_id}",
                account_id=due_account_id,
            )
            if not isinstance(due_recipient, dict):
                raise DueUpstreamError(
                    502,
                    "due_malformed_response",
                    "Due API returned an unexpected recipient payload.",
                )
            row = await self._upsert_recipient(user.id, due_recipient)
        return RecipientResponse.model_validate(row)

    async def delete_recipient(
        self,
        user: CurrentUser,
        recipient_id: UUID,
    ) -> RecipientResponse:
        """Delete an active recipient on Due and soft-deactivate it locally."""
        _, due_account_id = await require_due_account(user)
        row = await get_user_recipient(user.id, recipient_id, active_only=True)
        if row is None:
            raise NotFoundError("recipient_not_found", "Recipient not found.")

        await self._due.delete(f"/v1/recipients/{row.due_recipient_id}", account_id=due_account_id)
        updated = await deactivate_user_recipient(user.id, recipient_id)
        if updated is None:
            raise NotFoundError("recipient_not_found", "Recipient not found.")
        return RecipientResponse.model_validate(updated)


def get_recipient_service() -> RecipientService:
    """FastAPI dependency provider for RecipientService."""
    return RecipientService()
