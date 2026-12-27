from typing import Any, cast

from app.banks import get_bank_rail
from app.clients.due import DueClient, get_due_client
from app.core.auth import require_due_account
from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.db.virtual_accounts import get_user_virtual_account
from app.schemas.auth import CurrentUser
from app.schemas.meta import JsonValue
from app.schemas.sandbox import SandboxKycResponse, SandboxPayinRequest, SandboxRejectRequest


class SandboxService:
    """Sandbox-only simulation helpers for Sumsub KYC and incoming pay-ins."""

    def __init__(self, due: DueClient | None = None) -> None:
        self._due = due or get_due_client()

    async def approve_kyc(self, user: CurrentUser) -> SandboxKycResponse:
        """Simulate Sumsub KYC approval in sandbox."""
        _, due_account_id = await require_due_account(user)
        result = cast(
            JsonValue,
            await self._due.post(
                f"/dev/sumsub/applicants/{due_account_id}/approve",
                json_body={},
            ),
        )
        return SandboxKycResponse(due_account_id=due_account_id, result=result)

    async def reject_kyc(
        self,
        user: CurrentUser,
        payload: SandboxRejectRequest,
    ) -> SandboxKycResponse:
        """Simulate Sumsub KYC rejection or resubmission request in sandbox."""
        _, due_account_id = await require_due_account(user)
        result = cast(
            JsonValue,
            await self._due.post(
                f"/dev/sumsub/applicants/{due_account_id}/applicantReviewed/RED",
                json_body={
                    "review": {
                        "reviewStatus": "completed",
                        "reviewResult": {
                            "reviewAnswer": "RED",
                            "reviewRejectType": payload.reject_type,
                        },
                    }
                },
            ),
        )
        return SandboxKycResponse(due_account_id=due_account_id, result=result)

    async def simulate_payin(
        self,
        user: CurrentUser,
        payload: SandboxPayinRequest,
    ) -> JsonValue:
        """Simulate an incoming fiat pay-in in sandbox."""
        await require_due_account(user)

        if payload.virtual_account_id is not None and payload.recipient is not None:
            raise InvalidInputError(
                "conflicting_payin_target",
                "Provide either virtual_account_id or recipient, not both.",
            )

        recipient = payload.recipient
        currency = payload.currency.upper()
        rail = payload.rail

        if payload.virtual_account_id is not None:
            row = await get_user_virtual_account(user.id, payload.virtual_account_id)
            if row is None:
                raise NotFoundError("virtual_account_not_found", "Virtual account not found.")
            if not row.details:
                raise ConflictError(
                    "virtual_account_pending",
                    "Virtual account details are not provisioned yet.",
                )
            recipient = row.details
            currency = (row.currency_in or currency).upper()
            if "rail" not in payload.model_fields_set:
                rail = get_bank_rail(row.schema_in).default_sandbox_rail or rail

        body: dict[str, Any] = {"currency": currency, "rail": rail, "amount": payload.amount}
        if payload.reference:
            body["reference"] = payload.reference
        if payload.sender:
            body["sender"] = payload.sender
        if recipient:
            body["recipient"] = recipient
        if payload.external_link:
            body["externalLink"] = payload.external_link
        return cast(JsonValue, await self._due.post("/dev/payin", json_body=body))


def get_sandbox_service() -> SandboxService:
    """FastAPI dependency provider for SandboxService."""
    return SandboxService()
