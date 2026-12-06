from typing import Any

from app.clients.due import DueClient, get_due_client
from app.clients.supabase import get_supabase_client
from app.core.auth import CurrentUser, require_due_account
from app.core.errors import DueAPIError
from app.schemas.transfers import SandboxPayinRequest, SandboxRejectRequest

_SCHEMA_TO_DEFAULT_RAIL: dict[str, str] = {
    "bank_sepa": "sepa",
    "bank_us": "ach",
    "bank_uk": "fp",
    "bank_mexico": "spei",
    "bank_brazil": "brl_pix",
}


async def approve_kyc(user: CurrentUser, *, due: DueClient | None = None) -> dict[str, Any]:
    """Simulate Sumsub KYC approval in sandbox."""
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    result = await due.post(
        f"/dev/sumsub/applicants/{due_account_id}/approve",
        json_body={},
    )
    return {"due_account_id": due_account_id, "result": result}


async def reject_kyc(
    user: CurrentUser,
    payload: SandboxRejectRequest,
    *,
    due: DueClient | None = None,
) -> dict[str, Any]:
    """Simulate Sumsub KYC rejection or resubmission request in sandbox."""
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    result = await due.post(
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
    )
    return {"due_account_id": due_account_id, "result": result}


async def simulate_payin(
    user: CurrentUser,
    payload: SandboxPayinRequest,
    *,
    due: DueClient | None = None,
) -> Any:
    """Simulate an incoming fiat pay-in in sandbox."""
    due = due or get_due_client()
    await require_due_account(user)
    recipient = payload.recipient
    currency = payload.currency.upper()
    rail = payload.rail

    if payload.virtual_account_id and not recipient:
        row = await get_supabase_client().fetch_one(
            "virtual_accounts",
            {"id": payload.virtual_account_id, "user_id": user.id},
        )
        if not row:
            raise DueAPIError(404, "virtual_account_not_found", "Virtual account not found.")
        if row.get("details") is None:
            raise DueAPIError(
                409,
                "virtual_account_pending",
                "Virtual account details are not provisioned yet.",
            )
        recipient = row["details"]
        currency = str(row.get("currency_in") or currency).upper()
        if "rail" not in payload.model_fields_set:
            rail = _SCHEMA_TO_DEFAULT_RAIL.get(str(row.get("schema_in") or ""), rail)

    body: dict[str, Any] = {"currency": currency, "rail": rail, "amount": payload.amount}
    if payload.reference:
        body["reference"] = payload.reference
    if payload.sender:
        body["sender"] = payload.sender
    if recipient:
        body["recipient"] = recipient
    if payload.external_link:
        body["externalLink"] = payload.external_link
    return await due.post("/dev/payin", json_body=body)
