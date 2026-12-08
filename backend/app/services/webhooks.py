import json
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

import httpx
from postgrest.exceptions import APIError

from app.clients.supabase import SupabaseClient, get_supabase_client
from app.config import Settings, get_settings
from app.core.errors import DueAPIError
from app.core.security import verify_due_webhook_signature
from app.services.compliance import upsert_rfi, upsert_submission
from app.services.onboarding import map_due_kyc_status
from app.services.transfers import amount_to_minor, resolve_inbound_sweep, upsert_transfer
from app.services.virtual_accounts import upsert_virtual_account

EventHandler = Callable[[SupabaseClient, dict[str, Any], str | None], Awaitable[None]]


async def _resolve_user_id_by_account(
    supabase: SupabaseClient,
    due_account_id: str | None,
) -> str | None:
    if not due_account_id:
        return None
    row = await supabase.fetch_one("profiles", {"due_account_id": due_account_id}, columns="id")
    return str(row["id"]) if row else None


def _is_older_event(occurred_at: str | None, last_event_at: str | None) -> bool:
    if not occurred_at or not last_event_at:
        return False
    try:
        return datetime.fromisoformat(occurred_at) < datetime.fromisoformat(last_event_at)
    except (ValueError, TypeError):
        return False


async def _handle_tos_accepted(
    supabase: SupabaseClient,
    data: dict[str, Any],
    occurred_at: str | None,
) -> None:
    user_id = await _resolve_user_id_by_account(supabase, data.get("id"))
    if not user_id:
        return
    existing = await supabase.fetch_one("profiles", {"id": user_id}, columns="updated_at")
    if _is_older_event(occurred_at, existing.get("updated_at") if existing else None):
        return
    tos_obj = data.get("tos") or {}
    updates: dict[str, Any] = {
        "tos_status": tos_obj.get("status") or "accepted",
        "tos_accepted_at": tos_obj.get("acceptedAt"),
    }
    if data.get("status") == "deactivated":
        updates["status"] = "deactivated"
    elif data.get("status") in ("active", "onboarding"):
        updates["status"] = "active"
    await supabase.update("profiles", updates, {"id": user_id})


async def _handle_kyc_status_changed(
    supabase: SupabaseClient,
    data: dict[str, Any],
    occurred_at: str | None,
) -> None:
    user_id = await _resolve_user_id_by_account(supabase, data.get("id"))
    if not user_id:
        return
    existing = await supabase.fetch_one("profiles", {"id": user_id}, columns="updated_at")
    if _is_older_event(occurred_at, existing.get("updated_at") if existing else None):
        return
    updates: dict[str, Any] = {}
    kyc_status = (data.get("kyc") or {}).get("status")
    if kyc_status:
        updates["kyc_status"] = map_due_kyc_status(kyc_status)
    if data.get("status") == "deactivated":
        updates["status"] = "deactivated"
    elif data.get("status") in ("active", "onboarding"):
        updates["status"] = "active"
    if updates:
        await supabase.update("profiles", updates, {"id": user_id})


async def _handle_submission_event(
    supabase: SupabaseClient,
    data: dict[str, Any],
    _occurred_at: str | None,
) -> None:
    user_id = await _resolve_user_id_by_account(supabase, data.get("ownerId"))
    if user_id:
        await upsert_submission(user_id, data)


async def _handle_rfi_updated(
    supabase: SupabaseClient,
    data: dict[str, Any],
    occurred_at: str | None,
) -> None:
    user_id = await _resolve_user_id_by_account(supabase, data.get("ownerId"))
    rfi_id = data.get("id")
    if not (user_id and rfi_id):
        return
    existing = await supabase.fetch_one(
        "information_requests",
        {"due_rfi_id": rfi_id},
        columns="last_event_at",
    )
    if _is_older_event(occurred_at, existing.get("last_event_at") if existing else None):
        return
    await upsert_rfi(user_id, data)
    if occurred_at:
        await supabase.update(
            "information_requests",
            {"last_event_at": occurred_at},
            {"due_rfi_id": rfi_id},
        )


async def _handle_endorsement_changed(
    supabase: SupabaseClient,
    data: dict[str, Any],
    occurred_at: str | None,
) -> None:
    endorsement = data.get("endorsement") or data
    code = endorsement.get("code")
    status = endorsement.get("status")
    user_id = await _resolve_user_id_by_account(supabase, endorsement.get("ownerId"))
    if not (user_id and code and status):
        return
    existing = await supabase.fetch_one(
        "endorsements",
        {"user_id": user_id, "code": code},
        columns="last_event_at",
    )
    if _is_older_event(occurred_at, existing.get("last_event_at") if existing else None):
        return
    await supabase.upsert_one(
        "endorsements",
        {
            "user_id": user_id,
            "code": code,
            "status": status,
            "last_event_at": occurred_at,
        },
        on_conflict="user_id,code",
    )


async def _handle_va_updated(
    supabase: SupabaseClient,
    data: dict[str, Any],
    _occurred_at: str | None,
) -> None:
    user_id = await _resolve_user_id_by_account(supabase, data.get("ownerId"))
    if user_id and data.get("key"):
        await upsert_virtual_account(user_id, data)


async def _handle_transfer_status_changed(
    supabase: SupabaseClient,
    data: dict[str, Any],
    occurred_at: str | None,
) -> None:
    user_id = await _resolve_user_id_by_account(supabase, data.get("ownerId"))
    transfer_id = data.get("id")
    if not (user_id and transfer_id):
        return
    existing = await supabase.fetch_one(
        "transfers",
        {"due_transfer_id": transfer_id},
        columns="last_event_at,direction,wallet_id",
    )
    if _is_older_event(occurred_at, existing.get("last_event_at") if existing else None):
        return

    va_id = (data.get("source") or {}).get("virtualAccountId")
    direction = existing["direction"] if existing else ("in" if va_id else "out")
    wallet_id, category = await resolve_inbound_sweep(supabase, va_id, direction)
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
        await supabase.update("transfers", {"last_event_at": occurred_at}, {"id": row["id"]})


async def _handle_transaction_confirmed(
    supabase: SupabaseClient,
    data: dict[str, Any],
    _occurred_at: str | None,
) -> None:
    user_id = await _resolve_user_id_by_account(supabase, data.get("ownerId"))
    tx_id = data.get("id")
    if not (user_id and tx_id) or data.get("transferId"):
        return
    currency = str(data.get("currency") or "USD").upper()
    await supabase.upsert_one(
        "transfers",
        {
            "user_id": user_id,
            "due_transfer_id": f"txn_{tx_id}",
            "direction": "in",
            "amount_minor": amount_to_minor(data.get("amount"), currency),
            "currency": currency,
            "rail": data.get("rail"),
            "status": "settled",
            "description": data.get("reference") or str(data.get("rail") or "deposit"),
        },
        on_conflict="due_transfer_id",
    )


_EVENT_HANDLERS: dict[str, EventHandler] = {
    "bp.tos_accepted": _handle_tos_accepted,
    "bp.kyc.status_changed": _handle_kyc_status_changed,
    "transfers.kyc.sumsub.status_changed": _handle_kyc_status_changed,
    "transfers.kyc.submission.status_changed": _handle_submission_event,
    "transfers.kyc.submission.created": _handle_submission_event,
    "information_request.updated": _handle_rfi_updated,
    "endorsement.status_changed": _handle_endorsement_changed,
    "virtual_account.updated": _handle_va_updated,
    "transfer.status_changed": _handle_transfer_status_changed,
    "transaction.confirmed": _handle_transaction_confirmed,
}


async def process_due_webhook(
    raw_body: bytes,
    signature_hex: str,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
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

    supabase = get_supabase_client()
    if event_id:
        seen = await supabase.fetch_one(
            "webhook_events",
            {"provider_event_id": event_id},
            columns="processed",
        )
        if seen and seen.get("processed"):
            return {"received": True, "duplicate": True}

    error_note: str | None = None
    handler = _EVENT_HANDLERS.get(event_type)
    if handler is not None:
        try:
            await handler(supabase, data, occurred_at)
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
    if event_id:
        await supabase.upsert_one("webhook_events", event_row, on_conflict="provider_event_id")
    else:
        await supabase.insert_one("webhook_events", event_row)

    if error_note:
        raise DueAPIError(500, "webhook_processing_failed", error_note)
    return {"received": True}
