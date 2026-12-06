from typing import Any

from app.clients.due import DueClient, extract_items, get_due_client
from app.clients.supabase import get_supabase_client
from app.config import Settings, get_settings
from app.core.auth import CurrentUser, require_due_account, require_verified_user
from app.core.errors import DueAPIError
from app.schemas.virtual_accounts import CreateVirtualAccountRequest
from app.services.wallets import get_owned_wallet


def _extract_va_fields(
    va: dict[str, Any],
    *,
    wallet_row: dict[str, Any] | None = None,
) -> dict[str, Any]:
    schema_in = str(va.get("schemaIn") or "")
    currency_in = str(va.get("currencyIn") or "").upper()
    details = va.get("details")
    is_active = va.get("isActive", True)

    routing_number = details.get("routingNumber") if isinstance(details, dict) else None
    account_number = details.get("accountNumber") if isinstance(details, dict) else None
    iban = (details.get("IBAN") or details.get("iban")) if isinstance(details, dict) else None
    bank_name = details.get("bankName") if isinstance(details, dict) else None
    beneficiary = None
    if isinstance(details, dict):
        beneficiary = (
            details.get("accountName")
            or details.get("companyName")
            or details.get("beneficiaryName")
        )
        if not beneficiary and details.get("firstName"):
            beneficiary = f"{details.get('firstName', '')} {details.get('lastName', '')}".strip()

    status = "failed" if is_active is False else ("pending" if details is None else "active")
    is_named = bool(beneficiary and beneficiary != "Due Network S.L.")

    row: dict[str, Any] = {
        "due_va_id": va.get("id"),
        "due_va_key": va.get("key"),
        "schema_in": schema_in,
        "currency_in": currency_in,
        "rail_out": va.get("railOut"),
        "currency_out": va.get("currencyOut"),
        "reference": va.get("reference"),
        "routing_number": routing_number,
        "account_number": account_number,
        "iban": iban,
        "bank_name": bank_name,
        "beneficiary_name": beneficiary,
        "details": details,
        "is_named": is_named,
        "status": status,
    }
    if wallet_row:
        row["wallet_id"] = wallet_row["id"]
    return row


async def upsert_va_for_user(
    user_id: str,
    va: dict[str, Any],
    *,
    wallet_row: dict[str, Any] | None = None,
) -> dict[str, Any]:
    sb = get_supabase_client()
    row = {"user_id": user_id, **_extract_va_fields(va, wallet_row=wallet_row)}
    if not row.get("wallet_id") and va.get("destination"):
        w = await sb.fetch_one(
            "wallets",
            {"user_id": user_id, "due_wallet_id": va["destination"]},
            columns="id",
        )
        if w:
            row["wallet_id"] = w["id"]

    return await sb.upsert_one("virtual_accounts", row, on_conflict="due_va_key")


async def list_virtual_accounts(
    user: CurrentUser,
    *,
    sync: bool = False,
    due: DueClient | None = None,
) -> list[dict[str, Any]]:
    due = due or get_due_client()
    sb = get_supabase_client()
    _, due_account_id = await require_due_account(user)

    if sync:
        raw = await due.get("/v1/virtual_accounts/list", account_id=due_account_id)
        for va in extract_items(raw):
            if va.get("key"):
                await upsert_va_for_user(user.id, va)

    return await sb.fetch_many(
        "virtual_accounts",
        {"user_id": user.id},
        order_by="created_at",
    )


async def _validate_channel_and_endorsements(
    user_id: str,
    due_account_id: str,
    schema_in: str,
    currency_in: str,
    due: DueClient,
) -> None:
    """Ensure the requested static_deposit channel is available and endorsements are approved."""
    channels_raw = await due.get(
        "/v1/channels",
        params={"onlyAvailable": "true"},
        account_id=due_account_id,
    )
    channels = extract_items(channels_raw, key="channels")
    matching = [
        c
        for c in channels
        if c.get("type") == "static_deposit"
        and str(c.get("currencyCode", "")).upper() == currency_in
        and schema_in in (c.get("railSettings") or {}).get("schemas", [])
    ]
    if not matching:
        raise DueAPIError(
            400,
            "channel_not_available",
            f"{currency_in} bank accounts ({schema_in}) are not available "
            "for your account country.",
        )

    required_codes = {
        str(code) for ch in matching for code in (ch.get("endorsementsRequired") or [])
    }
    if not required_codes:
        return

    end_rows = await get_supabase_client().fetch_many(
        "endorsements",
        {"user_id": user_id},
        columns="code,status",
        in_filters={"code": list(required_codes)},
    )
    approved = {r["code"] for r in end_rows if r.get("status") == "approved"}
    missing = sorted(required_codes - approved)
    if missing:
        raise DueAPIError(
            400,
            "endorsement_required",
            f"Required endorsements not approved yet: {', '.join(missing)}",
            fields={"missing_endorsements": missing},
        )


def _build_va_payload(
    user_id: str,
    due_wallet_id: str,
    payload: CreateVirtualAccountRequest,
    *,
    rail_out: str,
    currency_in: str,
    currency_out: str,
    settings: Settings,
) -> dict[str, Any]:
    reference = payload.reference or f"fl-{user_id[:8]}-{currency_in.lower()}-{rail_out}"
    body: dict[str, Any] = {
        "destination": due_wallet_id,
        "schemaIn": payload.schema_in,
        "currencyIn": currency_in,
        "railOut": rail_out,
        "currencyOut": currency_out,
        "reference": reference,
    }
    if settings.default_app_fee_bps != 0:
        body["applicationFeeBps"] = settings.default_app_fee_bps
    if settings.default_app_fee_amount != 0:
        body["applicationFeeAmount"] = str(settings.default_app_fee_amount)
    if payload.destination_purpose_code:
        body["destinationPurposeCode"] = payload.destination_purpose_code
    if payload.destination_memo:
        body["destinationMemo"] = payload.destination_memo
    return body


async def create_virtual_account(
    user: CurrentUser,
    payload: CreateVirtualAccountRequest,
    *,
    due: DueClient | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    due = due or get_due_client()
    settings = settings or get_settings()
    sb = get_supabase_client()
    _, due_account_id = await require_verified_user(user)
    wallet = await get_owned_wallet(user.id, payload.wallet_id)
    due_wallet_id = wallet.get("due_wallet_id")
    if not due_wallet_id:
        raise DueAPIError(409, "wallet_not_linked", "Wallet is not linked to Due.")

    rail_out = payload.rail_out or settings.default_settlement_rail
    currency_in = payload.currency_in.upper()
    currency_out = payload.currency_out.upper()

    existing = await sb.fetch_one(
        "virtual_accounts",
        {
            "user_id": user.id,
            "wallet_id": wallet["id"],
            "schema_in": payload.schema_in,
            "currency_in": currency_in,
            "rail_out": rail_out,
            "currency_out": currency_out,
        },
        neq={"status": "failed"},
    )
    if existing:
        return existing

    await _validate_channel_and_endorsements(
        user.id,
        due_account_id,
        payload.schema_in,
        currency_in,
        due,
    )
    body = _build_va_payload(
        user.id,
        due_wallet_id,
        payload,
        rail_out=rail_out,
        currency_in=currency_in,
        currency_out=currency_out,
        settings=settings,
    )
    va = await due.post("/v1/virtual_accounts", account_id=due_account_id, json_body=body)
    return await upsert_va_for_user(user.id, va, wallet_row=wallet)


async def get_virtual_account(
    user: CurrentUser,
    account_row_id: str,
    *,
    refresh: bool = False,
    due: DueClient | None = None,
) -> dict[str, Any]:
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    row = await get_supabase_client().fetch_one(
        "virtual_accounts",
        {"id": account_row_id, "user_id": user.id},
    )
    if not row:
        raise DueAPIError(404, "virtual_account_not_found", "Virtual account not found.")

    if (refresh or row.get("details") is None) and row.get("due_va_key"):
        va = await due.get(f"/v1/virtual_accounts/{row['due_va_key']}", account_id=due_account_id)
        row = await upsert_va_for_user(user.id, va)
    return row


async def delete_virtual_account(
    user: CurrentUser,
    account_row_id: str,
    *,
    due: DueClient | None = None,
) -> dict[str, Any]:
    due = due or get_due_client()
    sb = get_supabase_client()
    _, due_account_id = await require_due_account(user)
    row = await get_virtual_account(user, account_row_id, refresh=False, due=due)
    if not row.get("due_va_key"):
        raise DueAPIError(409, "missing_va_key", "Virtual account cannot be deactivated.")

    await due.delete(f"/v1/virtual_accounts/{row['due_va_key']}", account_id=due_account_id)
    updated = await sb.update(
        "virtual_accounts",
        {"status": "failed"},
        {"id": account_row_id, "user_id": user.id},
    )
    return updated[0]


async def get_micro_deposits(
    user: CurrentUser,
    account_row_id: str,
    *,
    due: DueClient | None = None,
) -> dict[str, Any]:
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    row = await get_virtual_account(user, account_row_id, refresh=False, due=due)
    due_va_id = row.get("due_va_id")
    if not due_va_id:
        return {"items": []}
    return await due.get(
        "/v1/transactions",
        params={"virtualAccountId": due_va_id},
        account_id=due_account_id,
    )
