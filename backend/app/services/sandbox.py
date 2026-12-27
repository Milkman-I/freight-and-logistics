from typing import Any, cast

from app.banks import get_bank_rail
from app.clients.due import DueClient, get_due_client
from app.core.auth import require_due_account
from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.db.virtual_accounts import get_user_virtual_account
from app.schemas.auth import CurrentUser
from app.schemas.meta import JsonValue
from app.schemas.sandbox import SandboxKycResponse, SandboxPayinRequest, SandboxRejectRequest


async def approve_kyc(user: CurrentUser, *, due: DueClient | None = None) -> SandboxKycResponse:
    """Simulate Sumsub KYC approval in sandbox."""
    client = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    result = cast(
        JsonValue,
        await client.post(
            f"/dev/sumsub/applicants/{due_account_id}/approve",
            json_body={},
        ),
    )
    return SandboxKycResponse(due_account_id=due_account_id, result=result)


async def reject_kyc(
    user: CurrentUser, payload: SandboxRejectRequest, *, due: DueClient | None = None
) -> SandboxKycResponse:
    """Simulate Sumsub KYC rejection or resubmission request in sandbox."""
    client = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    result = cast(
        JsonValue,
        await client.post(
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
    user: CurrentUser, payload: SandboxPayinRequest, *, due: DueClient | None = None
) -> JsonValue:
    """Simulate an incoming fiat pay-in in sandbox."""
    client = due or get_due_client()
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
    return cast(JsonValue, await client.post("/dev/payin", json_body=body))
