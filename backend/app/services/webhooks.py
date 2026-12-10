import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
from postgrest.exceptions import APIError

from app.clients.supabase import get_supabase_client
from app.config import Settings, get_settings
from app.core.errors import DueAPIError
from app.core.security import verify_due_webhook_signature
from app.db.compliance import get_endorsement, get_rfi, save_endorsement, update_rfi_event_time
from app.db.profiles import get_profile, get_profile_by_due_account, update_profile
from app.db.transfers import get_transfer_by_due_id, save_transfer, update_transfer_event_time
from app.db.webhooks import get_webhook_event, save_webhook_event
from app.services.compliance import upsert_rfi, upsert_submission
from app.services.transfers import resolve_inbound_sweep, upsert_transfer
from app.services.virtual_accounts import upsert_virtual_account
from app.utils.datetime import is_older_event
from app.utils.due_mappers import map_due_kyc_status
from app.utils.money import format_decimal, parse_amount

EventHandler = Callable[[dict[str, Any], str | None], Awaitable[None]]
_EVENT_LOCKS: dict[str, asyncio.Lock] = {}


async def _get_user_id_by_due_account(due_account_id: str | None) -> str | None:
    if not due_account_id:
        return None
    row = await get_profile_by_due_account(due_account_id)
    return str(row["id"]) if row else None


async def _handle_tos_accepted(data: dict[str, Any], occurred_at: str | None) -> None:
    user_id = await _get_user_id_by_due_account(data.get("id"))
    if not user_id:
        return
    existing = await get_profile(user_id, columns="last_tos_event_at")
    if is_older_event(occurred_at, existing.get("last_tos_event_at") if existing else None):
        return
    tos_obj = data.get("tos") or {}
    updates: dict[str, Any] = {
        "tos_status": tos_obj.get("status") or "accepted",
        "tos_accepted_at": tos_obj.get("acceptedAt"),
    }
    if occurred_at:
        updates["last_tos_event_at"] = occurred_at
    if data.get("status") == "deactivated":
        updates["status"] = "deactivated"
    elif data.get("status") in ("active", "onboarding"):
        updates["status"] = "active"
    await update_profile(user_id, updates)


async def _handle_kyc_status_changed(data: dict[str, Any], occurred_at: str | None) -> None:
    user_id = await _get_user_id_by_due_account(data.get("id"))
    if not user_id:
        return
    existing = await get_profile(user_id, columns="last_kyc_event_at")
    if is_older_event(occurred_at, existing.get("last_kyc_event_at") if existing else None):
        return
    updates: dict[str, Any] = {}
    kyc_status = (data.get("kyc") or {}).get("status")
    if kyc_status:
        updates["kyc_status"] = map_due_kyc_status(kyc_status)
    if occurred_at:
        updates["last_kyc_event_at"] = occurred_at
    if data.get("status") == "deactivated":
        updates["status"] = "deactivated"
    elif data.get("status") in ("active", "onboarding"):
        updates["status"] = "active"
    if updates:
        await update_profile(user_id, updates)


async def _handle_submission_event(data: dict[str, Any], _occurred_at: str | None) -> None:
    user_id = await _get_user_id_by_due_account(data.get("ownerId"))
    if user_id:
        await upsert_submission(user_id, data)


async def _handle_rfi_updated(data: dict[str, Any], occurred_at: str | None) -> None:
    user_id = await _get_user_id_by_due_account(data.get("ownerId"))
    rfi_id = data.get("id")
    if not (user_id and rfi_id):
        return
    existing = await get_rfi(rfi_id, columns="last_event_at")
    if is_older_event(occurred_at, existing.get("last_event_at") if existing else None):
        return
    await upsert_rfi(user_id, data)
    if occurred_at:
        await update_rfi_event_time(rfi_id, occurred_at)


async def _handle_endorsement_changed(data: dict[str, Any], occurred_at: str | None) -> None:
    endorsement = data.get("endorsement") or data
    code = endorsement.get("code")
    status = endorsement.get("status")
    user_id = await _get_user_id_by_due_account(endorsement.get("ownerId"))
    if not (user_id and code and status):
        return
    existing = await get_endorsement(user_id, code, columns="last_event_at")
    if is_older_event(occurred_at, existing.get("last_event_at") if existing else None):
        return
    await save_endorsement(
        {
            "user_id": user_id,
            "code": code,
            "status": status,
            "last_event_at": occurred_at,
        }
    )


async def _handle_virtual_account_updated(data: dict[str, Any], occurred_at: str | None) -> None:
    user_id = await _get_user_id_by_due_account(data.get("ownerId"))
    va_key = data.get("key")
    if not (user_id and va_key):
        return
    existing = await get_supabase_client().fetch_one("virtual_accounts", {"due_va_key": va_key}, columns="updated_at")
    if is_older_event(occurred_at, existing.get("updated_at") if existing else None):
        return
    await upsert_virtual_account(user_id, data)


async def _handle_transfer_status_changed(data: dict[str, Any], occurred_at: str | None) -> None:
    user_id = await _get_user_id_by_due_account(data.get("ownerId"))
    transfer_id = data.get("id")
    if not (user_id and transfer_id):
        return
    existing = await get_transfer_by_due_id(transfer_id, columns="last_event_at,direction,wallet_id")
    if is_older_event(occurred_at, existing.get("last_event_at") if existing else None):
        return

    va_id = (data.get("source") or {}).get("virtualAccountId")
    direction = existing["direction"] if existing else ("in" if va_id else "out")
    wallet_id, category = await resolve_inbound_sweep(va_id, direction)
    if wallet_id is None and existing:
        wallet_id = existing.get("wallet_id")
    row = await upsert_transfer(
        user_id,
        data,
        direction=direction,
        wallet_id=wallet_id,
        category=category or None,
    )
    if occurred_at:
        await update_transfer_event_time(row["id"], occurred_at)


async def _handle_transaction_confirmed(data: dict[str, Any], occurred_at: str | None) -> None:
    user_id = await _get_user_id_by_due_account(data.get("ownerId"))
    tx_id = data.get("id")
    if not (user_id and tx_id) or data.get("transferId"):
        return
    due_tf_id = f"txn_{tx_id}"
    existing = await get_transfer_by_due_id(due_tf_id, columns="last_event_at")
    if is_older_event(occurred_at, existing.get("last_event_at") if existing else None):
        return
    currency = str(data.get("currency") or "USD").upper()
    row: dict[str, Any] = {
        "user_id": user_id,
        "due_transfer_id": due_tf_id,
        "direction": "in",
        "amount": format_decimal(parse_amount(data.get("amount"))),
        "currency": currency,
        "rail": data.get("rail"),
        "status": "settled",
        "description": data.get("reference") or str(data.get("rail") or "deposit"),
    }
    if occurred_at:
        row["last_event_at"] = occurred_at
    await save_transfer(row)


_EVENT_HANDLERS: dict[str, EventHandler] = {
    "bp.tos_accepted": _handle_tos_accepted,
    "bp.kyc.status_changed": _handle_kyc_status_changed,
    "transfers.kyc.sumsub.status_changed": _handle_kyc_status_changed,
    "transfers.kyc.submission.status_changed": _handle_submission_event,
    "transfers.kyc.submission.created": _handle_submission_event,
    "information_request.updated": _handle_rfi_updated,
    "endorsement.status_changed": _handle_endorsement_changed,
    "virtual_account.updated": _handle_virtual_account_updated,
    "transfer.status_changed": _handle_transfer_status_changed,
    "transaction.confirmed": _handle_transaction_confirmed,
}


async def process_due_webhook(raw_body: bytes, signature_hex: str, *, settings: Settings | None = None) -> dict[str, Any]:
    """Verify Ed25519 signature, deduplicate envelope ID, and sync Due event to Supabase."""
    settings = settings or get_settings()
    pem = settings.due_webhook_public_key_pem
    if not pem:
        raise DueAPIError(
            503,
            "webhook_key_not_configured",
            "Webhook public key is not configured.",
        )

    if not verify_due_webhook_signature(raw_body, signature_hex, pem):
        raise DueAPIError(401, "invalid_webhook_signature", "Invalid X-Webhook-Signature.")

    try:
        event = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DueAPIError(400, "invalid_webhook_payload", "Invalid webhook JSON payload.") from exc

    if not isinstance(event, dict):
        raise DueAPIError(400, "invalid_webhook_payload", "Webhook payload must be a JSON object.")

    event_id = event.get("id")
    event_type = str(event.get("type") or "unknown")
    data = event.get("data") or {}
    occurred_at = event.get("occurredAt")
    attempted_at = event.get("attemptedAt")

    lock = _EVENT_LOCKS.setdefault(str(event_id), asyncio.Lock()) if event_id else None
    if lock is not None:
        async with lock:
            return await _process_due_event_locked(
                event=event,
                event_id=str(event_id),
                event_type=event_type,
                data=data,
                occurred_at=occurred_at,
                attempted_at=attempted_at,
            )
    return await _process_due_event_locked(
        event=event,
        event_id=None,
        event_type=event_type,
        data=data,
        occurred_at=occurred_at,
        attempted_at=attempted_at,
    )


async def _process_due_event_locked(
    *,
    event: dict[str, Any],
    event_id: str | None,
    event_type: str,
    data: dict[str, Any],
    occurred_at: str | None,
    attempted_at: str | None,
) -> dict[str, Any]:
    if event_id:
        seen = await get_webhook_event(event_id)
        if seen and seen.get("processed"):
            return {"received": True, "duplicate": True}

    error_note: str | None = None
    handler = _EVENT_HANDLERS.get(event_type)
    if handler is not None:
        try:
            await handler(data, occurred_at)
        except (
            DueAPIError,
            APIError,
            httpx.HTTPError,
            KeyError,
            TypeError,
            ValueError,
            AttributeError,
            IndexError,
        ) as exc:
            error_note = str(exc)

    event_row = {
        "kind": event_type,
        "provider_event_id": event_id,
        "payload": event,
        "occurred_at": occurred_at,
        "attempted_at": attempted_at,
        "processed": error_note is None,
        "processing_error": error_note,
    }
    await save_webhook_event(event_row, provider_event_id=event_id)

    if error_note:
        raise DueAPIError(500, "webhook_processing_failed", error_note)
    return {"received": True}
