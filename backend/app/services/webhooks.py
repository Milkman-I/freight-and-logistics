import json
from datetime import datetime
from typing import Any

import httpx
from postgrest.exceptions import APIError

from app.clients.supabase import get_supabase_client
from app.config import Settings, get_settings
from app.core.errors import DueAPIError
from app.core.security import verify_due_webhook_signature
from app.services.compliance import persist_rfi_record, persist_submission_record
from app.services.onboarding import map_due_kyc_status
from app.services.transfers import amount_to_minor, upsert_transfer_row
from app.services.virtual_accounts import upsert_va_for_user


async def _resolve_user_id_by_account(due_account_id: str | None) -> str | None:
    if not due_account_id:
        return None
    row = await get_supabase_client().fetch_one(
        "profiles",
        {"due_account_id": due_account_id},
        columns="id",
    )
    return str(row["id"]) if row else None


def _is_older_event(occurred_at: str | None, last_event_at: str | None) -> bool:
    if not occurred_at or not last_event_at:
        return False
    try:
        occ = datetime.fromisoformat(occurred_at)
        prev = datetime.fromisoformat(last_event_at)
        return occ < prev
    except (ValueError, TypeError):
        return False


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
        raise DueAPIError(503, "webhook_key_not_configured", "Webhook public key is not configured.")

    if not verify_due_webhook_signature(raw_body, signature_hex, pem):
        raise DueAPIError(401, "invalid_webhook_signature", "Invalid X-Webhook-Signature.")

    event = json.loads(raw_body.decode("utf-8"))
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
    try:
        if event_type == "bp.tos_accepted":
            uid = await _resolve_user_id_by_account(data.get("id"))
            tos_obj = data.get("tos") or {}
            if uid:
                await sb.update(
                    "profiles",
                    {
                        "tos_status": tos_obj.get("status") or "accepted",
                        "tos_accepted_at": tos_obj.get("acceptedAt"),
                    },
                    {"id": uid},
                )

        elif event_type in ("bp.kyc.status_changed", "transfers.kyc.sumsub.status_changed"):
            uid = await _resolve_user_id_by_account(data.get("id"))
            kyc_obj = data.get("kyc") or {}
            if uid and kyc_obj.get("status"):
                await sb.update(
                    "profiles",
                    {"kyc_status": map_due_kyc_status(kyc_obj.get("status"))},
                    {"id": uid},
                )

        elif event_type in (
            "transfers.kyc.submission.status_changed",
            "transfers.kyc.submission.created",
        ):
            uid = await _resolve_user_id_by_account(data.get("ownerId"))
            if uid:
                await persist_submission_record(uid, data)

        elif event_type == "information_request.updated":
            uid = await _resolve_user_id_by_account(data.get("ownerId"))
            if uid:
                rfi_id = data.get("id")
                existing = await sb.fetch_one(
                    "information_requests",
                    {"due_rfi_id": rfi_id},
                    columns="last_event_at",
                )
                last_at = existing.get("last_event_at") if existing else None
                if not _is_older_event(occurred_at, last_at):
                    await persist_rfi_record(uid, data)
                    if rfi_id and occurred_at:
                        await sb.update(
                            "information_requests",
                            {"last_event_at": occurred_at},
                            {"due_rfi_id": rfi_id},
                        )

        elif event_type == "endorsement.status_changed":
            end_obj = data.get("endorsement") or data
            owner_id = end_obj.get("ownerId")
            code = end_obj.get("code")
            st = end_obj.get("status")
            uid = await _resolve_user_id_by_account(owner_id)
            if uid and code and st:
                existing = await sb.fetch_one(
                    "endorsements",
                    {"user_id": uid, "code": code},
                    columns="last_event_at",
                )
                last_at = existing.get("last_event_at") if existing else None
                if not _is_older_event(occurred_at, last_at):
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

        elif event_type == "virtual_account.updated":
            uid = await _resolve_user_id_by_account(data.get("ownerId"))
            if uid and data.get("key"):
                await upsert_va_for_user(uid, data)

        elif event_type == "transfer.status_changed":
            uid = await _resolve_user_id_by_account(data.get("ownerId"))
            tf_id = data.get("id")
            if uid and tf_id:
                existing = await sb.fetch_one(
                    "transfers",
                    {"due_transfer_id": tf_id},
                    columns="last_event_at,direction,wallet_id",
                )
                last_at = existing.get("last_event_at") if existing else None
                if not _is_older_event(occurred_at, last_at):
                    src = data.get("source") or {}
                    va_id = src.get("virtualAccountId")
                    direction = (
                        existing["direction"]
                        if existing
                        else ("in" if va_id else "out")
                    )
                    category = ""
                    wallet_id: str | None = None
                    if va_id and direction == "in":
                        va_row = await sb.fetch_one(
                            "virtual_accounts",
                            {"due_va_id": va_id},
                            columns="wallet_id",
                        )
                        if va_row and va_row.get("wallet_id"):
                            wallet_id = va_row["wallet_id"]
                            w_row = await sb.fetch_one(
                                "wallets",
                                {"id": wallet_id},
                                columns="kind",
                            )
                            if w_row and w_row.get("kind") == "external":
                                category = "external_sweep"

                    row = await upsert_transfer_row(
                        uid,
                        data,
                        direction=direction,
                        wallet_id=wallet_id,
                        category=category,
                    )
                    if occurred_at:
                        await sb.update(
                            "transfers",
                            {"last_event_at": occurred_at},
                            {"id": row["id"]},
                        )

        elif event_type == "transaction.confirmed":
            uid = await _resolve_user_id_by_account(data.get("ownerId"))
            tx_id = data.get("id")
            if uid and tx_id and not data.get("transferId"):
                currency = str(data.get("currency") or "USD").upper()
                amt = amount_to_minor(data.get("amount"), currency)
                await sb.upsert_one(
                    "transfers",
                    {
                        "user_id": uid,
                        "due_transfer_id": f"txn_{tx_id}",
                        "direction": "in",
                        "amount_minor": amt,
                        "currency": currency,
                        "rail": data.get("rail"),
                        "status": "settled",
                        "description": data.get("reference") or str(data.get("rail") or "deposit"),
                    },
                    on_conflict="due_transfer_id",
                )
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
