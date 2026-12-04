from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status

from app.clients.due import get_due_client
from app.clients.supabase import get_supabase_client
from app.config import get_settings
from app.core.auth import CurrentUser, get_current_user, require_due_account
from app.schemas.transfers import SandboxPayinRequest, SandboxRejectRequest

router = APIRouter(prefix="/api/dev", tags=["sandbox"])


def _ensure_sandbox_enabled() -> None:
    settings = get_settings()
    if not settings.enable_sandbox_tools or not settings.is_sandbox:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")


@router.post("/kyc/approve")
async def approve_kyc(
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, Any]:
    _ensure_sandbox_enabled()
    _, due_account_id = await require_due_account(user)
    res = await get_due_client().post(
        f"/dev/sumsub/applicants/{due_account_id}/approve",
        json_body={},
    )
    return {"due_account_id": due_account_id, "result": res}


@router.post("/kyc/reject")
async def reject_kyc(
    payload: SandboxRejectRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> dict[str, Any]:
    _ensure_sandbox_enabled()
    _, due_account_id = await require_due_account(user)
    res = await get_due_client().post(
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
    return {"due_account_id": due_account_id, "result": res}


@router.post("/payin")
async def simulate_payin(
    payload: SandboxPayinRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> Any:
    _ensure_sandbox_enabled()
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
            raise HTTPException(status_code=404, detail="Virtual account not found")
        recipient = row.get("details")
        currency = str(row.get("currency_in") or currency).upper()

    body: dict[str, Any] = {"currency": currency, "rail": rail, "amount": payload.amount}
    if payload.reference:
        body["reference"] = payload.reference
    if payload.sender:
        body["sender"] = payload.sender
    if recipient:
        body["recipient"] = recipient
    if payload.external_link:
        body["externalLink"] = payload.external_link
    return await get_due_client().post("/dev/payin", json_body=body)
