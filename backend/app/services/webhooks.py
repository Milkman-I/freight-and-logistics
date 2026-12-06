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
from app.services.compliance import persist_rfi_record, persist_submission_record
from app.services.onboarding import map_due_kyc_status
from app.services.transfers import amount_to_minor, upsert_transfer_row
from app.services.virtual_accounts import upsert_va_for_user

EventHandler = Callable[[SupabaseClient, dict[str, Any], str | None], Awaitable[None]]


async def _resolve_user_id_by_account(
    sb: SupabaseClient,
    due_account_id: str | None,
) -> str | None:
    if not due_account_id:
        return None
    row = await sb.fetch_one("profiles", {"due_account_id": due_account_id}, columns="id")
    return str(row["id"]) if row else None


def _is_older_event(occurred_at: str | None, last_event_at: str | None) -> bool:
    if not occurred_at or not last_event_at:
        return False
    try:
        return datetime.fromisoformat(occurred_at) < datetime.fromisoformat(last_event_at)
    except (ValueError, TypeError):
        return False


async def _handle_tos_accepted(
    sb: SupabaseClient,
    data: dict[str, Any],
    _occurred_at: str | None,
) -> None:
    uid = await _resolve_user_id_by_account(sb, data.get("id"))
    if not uid:
        return
    tos_obj = data.get("tos") or {}
    await sb.update(
        "profiles",
        {
            "tos_status": tos_obj.get("status") or "accepted",
            "tos_accepted_at": tos_obj.get("acceptedAt"),
        },
        {"id": uid},
    )


async def _handle_kyc_status_changed(
    sb: SupabaseClient,
    data: dict[str, Any],
    _occurred_at: str | None,
) -> None:
    uid = await _resolve_user_id_by_account(sb, data.get("id"))
    kyc_status = (data.get("kyc") or {}).get("status")
    if uid and kyc_status:
        await sb.update("profiles", {"kyc_status": map_due_kyc_status(kyc_status)}, {"id": uid})


async def _handle_submission_event(
    sb: SupabaseClient,
    data: dict[str, Any],
    _occurred_at: str | None,
) -> None:
    uid = await _resolve_user_id_by_account(sb, data.get("ownerId"))
    if uid:
        await persist_submission_record(uid, data)


async def _handle_rfi_updated(
    sb: SupabaseClient,
    data: dict[str, Any],
    occurred_at: str | None,
) -> None:
    uid = await _resolve_user_id_by_account(sb, data.get("ownerId"))
    if not uid:
        return
    rfi_id = data.get("id")
    existing = await sb.fetch_one(
        "information_requests",
        {"due_rfi_id": rfi_id},
        columns="last_event_at",
    )
    if _is_older_event(occurred_at, existing.get("last_event_at") if existing else None):
        return
    await persist_rfi_record(uid, data)
    if rfi_id and occurred_at:
        await sb.update(
            "information_requests",
            {"last_event_at": occurred_at},
            {"due_rfi_id": rfi_id},
        )


async def _handle_endorsement_changed(
    sb: SupabaseClient,
    data: dict[str, Any],
    occurred_at: str | None,
) -> None:
    end_obj = data.get("endorsement") or data
    code = end_obj.get("code")
    st = end_obj.get("status")
    uid = await _resolve_user_id_by_account(sb, end_obj.get("ownerId"))
    if not (uid and code and st):
        return
    existing = await sb.fetch_one(
        "endorsements",
        {"user_id": uid, "code": code},
        columns="last_event_at",
    )
    if _is_older_event(occurred_at, existing.get("last_event_at") if existing else None):
        return
    await sb.upsert_one(
        "endorsements",
        {
            "user_id": uid,
            "code": code,
            "status": st,
            "last_event_at": occurred_at,
        },
        on_conflict="user_id,code",
    )


async def _handle_va_updated(
    sb: SupabaseClient,
    data: dict[str, Any],
    _occurred_at: str | None,
) -> None:
    uid = await _resolve_user_id_by_account(sb, data.get("ownerId"))
    if uid and data.get("key"):
        await upsert_va_for_user(uid, data)


async def _resolve_inbound_sweep(
    sb: SupabaseClient,
    va_id: str | None,
    direction: str,
) -> tuple[str | None, str]:
    if not va_id or direction != "in":
        return None, ""
    va_row = await sb.fetch_one("virtual_accounts", {"due_va_id": va_id}, columns="wallet_id")
    wallet_id = va_row.get("wallet_id") if va_row else None
    if not wallet_id:
        return None, ""
    w_row = await sb.fetch_one("wallets", {"id": wallet_id}, columns="kind")
    category = "external_sweep" if (w_row and w_row.get("kind") == "external") else ""
    return wallet_id, category


async def _handle_transfer_status_changed(
    sb: SupabaseClient,
    data: dict[str, Any],
    occurred_at: str | None,
) -> None:
    uid = await _resolve_user_id_by_account(sb, data.get("ownerId"))
    tf_id = data.get("id")
    if not (uid and tf_id):
        return
    existing = await sb.fetch_one(
        "transfers",
        {"due_transfer_id": tf_id},
        columns="last_event_at,direction,wallet_id",
    )
    if _is_older_event(occurred_at, existing.get("last_event_at") if existing else None):
        return

    va_id = (data.get("source") or {}).get("virtualAccountId")
    direction = existing["direction"] if existing else ("in" if va_id else "out")
    wallet_id, category = await _resolve_inbound_sweep(sb, va_id, direction)
    row = await upsert_transfer_row(
        uid,
        data,
        direction=direction,
        wallet_id=wallet_id,
        category=category,
    )
    if occurred_at:
        await sb.update("transfers", {"last_event_at": occurred_at}, {"id": row["id"]})


async def _handle_transaction_confirmed(
    sb: SupabaseClient,
    data: dict[str, Any],
    _occurred_at: str | None,
) -> None:
    uid = await _resolve_user_id_by_account(sb, data.get("ownerId"))
    tx_id = data.get("id")
    if not (uid and tx_id) or data.get("transferId"):
        return
    currency = str(data.get("currency") or "USD").upper()
    await sb.upsert_one(
        "transfers",
        {
            "user_id": uid,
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
    pem = settings.webhook_public_key_pem_normalized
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

    sb = get_supabase_client()
    if event_id:
        seen = await sb.fetch_one(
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
            await handler(sb, data, occurred_at)
        except (DueAPIError, APIError, httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            error_note = str(exc)

    await sb.upsert_one(
        "webhook_events",
        {
            "kind": event_type,
            "provider_event_id": event_id,
            "payload": event,
            "occurred_at": occurred_at,
            "attempted_at": attempted_at,
            "processed": error_note is None,
            "processing_error": error_note,
        },
        on_conflict="provider_event_id",
    )

    if error_note:
        raise DueAPIError(500, "webhook_processing_failed", error_note)
    return {"received": True}
