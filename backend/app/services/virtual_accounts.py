from typing import Any

from app.clients.due import DueClient, extract_items, get_due_client
from app.clients.supabase import get_supabase_client
from app.config import Settings, get_settings
from app.core.auth import CurrentUser, require_due_account, require_verified_user
from app.core.errors import DueAPIError
from app.schemas.virtual_accounts import CreateVirtualAccountRequest
from app.services.fees import resolve_user_app_fee
from app.services.wallets import get_owned_wallet


def _extract_va_fields(
    virtual_account: dict[str, Any],
    *,
    wallet_row: dict[str, Any] | None = None,
) -> dict[str, Any]:
    schema_in = str(virtual_account.get("schemaIn") or "")
    currency_in = str(virtual_account.get("currencyIn") or "").upper()
    raw_details = virtual_account.get("details")
    details = raw_details if isinstance(raw_details, dict) else {}
    is_active = virtual_account.get("isActive", True)
    due_status = str(virtual_account.get("status") or "").strip().lower()
    deactivated_at = virtual_account.get("deactivatedAt")
    has_issued_at = "issuedAt" not in virtual_account or bool(virtual_account.get("issuedAt"))

    beneficiary = (
        details.get("accountName") or details.get("companyName") or details.get("beneficiaryName")
    )
    if not beneficiary and details.get("firstName"):
        beneficiary = f"{details.get('firstName', '')} {details.get('lastName', '')}".strip()

    has_bank_details = bool(
        details
        and any(
            details.get(k)
            for k in (
                "accountNumber",
                "IBAN",
                "iban",
                "routingNumber",
                "sortCode",
                "bsb",
                "clabe",
                "CLABE",
                "pixKey",
                "key",
                "bankName",
                "accountName",
            )
        )
    )

    if deactivated_at or due_status in {"deactivated", "inactive", "closed"} or (
        is_active is False and virtual_account.get("issuedAt")
    ):
        status = "deactivated"
    elif is_active is False or not has_issued_at or not has_bank_details or due_status in {"pending", "in_review", "processing"}:
        status = "pending"
    else:
        status = "active"

    is_named = bool(beneficiary and beneficiary != "Due Network S.L.")

    row: dict[str, Any] = {
        "due_va_id": virtual_account.get("id"),
        "due_va_key": virtual_account.get("key"),
        "schema_in": schema_in,
        "currency_in": currency_in,
        "rail_out": virtual_account.get("railOut"),
        "currency_out": virtual_account.get("currencyOut"),
        "reference": virtual_account.get("reference"),
        "routing_number": details.get("routingNumber"),
        "account_number": details.get("accountNumber"),
        "iban": details.get("IBAN") or details.get("iban"),
        "bank_name": details.get("bankName"),
        "beneficiary_name": beneficiary,
        "details": raw_details,
        "is_named": is_named,
        "status": status,
    }
    if wallet_row:
        row["wallet_id"] = wallet_row["id"]
    return row


async def upsert_virtual_account(
    user_id: str,
    virtual_account: dict[str, Any],
    *,
    wallet_row: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Upsert a Due virtual account into Supabase."""
    supabase = get_supabase_client()
    row = {"user_id": user_id, **_extract_va_fields(virtual_account, wallet_row=wallet_row)}
    if not row.get("wallet_id") and virtual_account.get("destination"):
        wallet = await supabase.fetch_one(
            "wallets",
            {"user_id": user_id, "due_wallet_id": virtual_account["destination"]},
            columns="id",
        )
        if wallet:
            row["wallet_id"] = wallet["id"]

    return await supabase.upsert_one("virtual_accounts", row, on_conflict="due_va_key")


async def list_virtual_accounts(
    user: CurrentUser,
    *,
    sync: bool = False,
    due: DueClient | None = None,
) -> list[dict[str, Any]]:
    """List the user's virtual accounts, optionally syncing from Due."""
    due = due or get_due_client()
    supabase = get_supabase_client()
    _, due_account_id = await require_due_account(user)

    if sync:
        for virtual_account in await due.paginate_items(
            "/v1/virtual_accounts/list",
            account_id=due_account_id,
        ):
            if virtual_account.get("key"):
                await upsert_virtual_account(user.id, virtual_account)

    return await supabase.fetch_many(
        "virtual_accounts",
        {"user_id": user.id},
        order_by="created_at",
    )


def _extract_matching_channels(
    channels_raw: Any,
    schema_in: str,
    currency_in: str,
    account_type: str | None,
) -> list[dict[str, Any]]:
    channels = extract_items(channels_raw, key="channels")
    return [
        channel
        for channel in channels
        if channel.get("type") == "static_deposit"
        and str(channel.get("currencyCode", "")).upper() == currency_in
        and schema_in in (channel.get("railSettings") or {}).get("schemas", [])
        and (
            not account_type
            or channel.get("accountType") in (None, "any", account_type)
        )
    ]


async def _assert_channel_available(
    due_account_id: str,
    schema_in: str,
    currency_in: str,
    due: DueClient,
    *,
    account_type: str | None = None,
) -> set[str]:
    """Ensure the requested static_deposit channel exists and return required endorsements."""
    avail_raw = await due.get(
        "/v1/channels",
        params={"onlyAvailable": "true"},
        account_id=due_account_id,
    )
    matching = _extract_matching_channels(avail_raw, schema_in, currency_in, account_type)
    if not matching:
        # Fallback to full channel catalog so endorsement-gated rails trigger
        # endorsement_required instead of failing as unavailable before endorsement approval.
        all_raw = await due.get("/v1/channels", account_id=due_account_id)
        matching = _extract_matching_channels(all_raw, schema_in, currency_in, account_type)

    if not matching:
        raise DueAPIError(
            400,
            "channel_not_available",
            f"{currency_in} bank accounts ({schema_in}) are not available "
            "for your account country.",
        )

    return {
        str(code) for channel in matching for code in (channel.get("endorsementsRequired") or [])
    }


async def _assert_endorsements_approved(
    user_id: str,
    required_codes: set[str],
) -> None:
    """Verify all required endorsements are approved for the user."""
    if not required_codes:
        return
    endorsement_rows = await get_supabase_client().fetch_many(
        "endorsements",
        {"user_id": user_id},
        columns="code,status",
        in_filters={"code": list(required_codes)},
    )
    approved = {row["code"] for row in endorsement_rows if row.get("status") == "approved"}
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
    fee_bps: int | None = None,
    fee_amount: float | None = None,
) -> dict[str, Any]:
    reference = payload.reference or f"fl-{user_id[:8]}-{currency_in.lower()}-{rail_out}"
    eff_bps = settings.default_app_fee_bps if fee_bps is None else fee_bps
    eff_amt = settings.default_app_fee_amount if fee_amount is None else fee_amount
    body: dict[str, Any] = {
        "destination": due_wallet_id,
        "schemaIn": payload.schema_in,
        "currencyIn": currency_in,
        "railOut": rail_out,
        "currencyOut": currency_out,
        "reference": reference,
    }
    if eff_bps != 0:
        body["applicationFeeBps"] = eff_bps
    if eff_amt != 0:
        body["applicationFeeAmount"] = str(eff_amt)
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
    """Create (or return existing) static virtual account linked to a wallet."""
    due = due or get_due_client()
    settings = settings or get_settings()
    supabase = get_supabase_client()
    profile, due_account_id = await require_verified_user(user)
    account_type = profile.get("account_type")
    wallet = await get_owned_wallet(user.id, payload.wallet_id)
    due_wallet_id = wallet.get("due_wallet_id")
    if not due_wallet_id:
        raise DueAPIError(409, "wallet_not_linked", "Wallet is not linked to Due.")

    rail_out = payload.rail_out or settings.default_settlement_rail
    currency_in = payload.currency_in.upper()
    currency_out = payload.currency_out.upper()

    existing_rows = await supabase.fetch_many(
        "virtual_accounts",
        {
            "user_id": user.id,
            "wallet_id": wallet["id"],
            "schema_in": payload.schema_in,
            "currency_in": currency_in,
            "rail_out": rail_out,
            "currency_out": currency_out,
        },
        in_filters={"status": ["pending", "active"]},
        order_by="created_at",
        limit=1,
    )
    if existing_rows:
        return existing_rows[0]

    required_codes = await _assert_channel_available(
        due_account_id,
        payload.schema_in,
        currency_in,
        due,
        account_type=account_type,
    )
    await _assert_endorsements_approved(user.id, required_codes)

    fee_bps, fee_amount = await resolve_user_app_fee(user.id, settings)
    body = _build_va_payload(
        user.id,
        due_wallet_id,
        payload,
        rail_out=rail_out,
        currency_in=currency_in,
        currency_out=currency_out,
        settings=settings,
        fee_bps=fee_bps,
        fee_amount=fee_amount,
    )
    try:
        virtual_account = await due.post(
            "/v1/virtual_accounts",
            account_id=due_account_id,
            json_body=body,
        )
    except DueAPIError as exc:
        if exc.status_code != 409 and "already" not in exc.message.lower():
            raise
        items = await due.paginate_items(
            "/v1/virtual_accounts/list",
            account_id=due_account_id,
        )
        recovered = next(
            (
                va
                for va in items
                if va.get("destination") == due_wallet_id
                and va.get("schemaIn") == payload.schema_in
                and str(va.get("currencyIn") or "").upper() == currency_in
                and va.get("railOut") == rail_out
                and str(va.get("currencyOut") or "").upper() == currency_out
            ),
            None,
        )
        if not recovered:
            raise
        virtual_account = recovered
    return await upsert_virtual_account(user.id, virtual_account, wallet_row=wallet)


async def get_virtual_account(
    user: CurrentUser,
    virtual_account_id: str,
    *,
    refresh: bool = False,
    due: DueClient | None = None,
) -> dict[str, Any]:
    """Fetch a virtual account by ID, refreshing from Due when pending or requested."""
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    row = await get_supabase_client().fetch_one(
        "virtual_accounts",
        {"id": virtual_account_id, "user_id": user.id},
    )
    if not row:
        raise DueAPIError(404, "virtual_account_not_found", "Virtual account not found.")

    if (refresh or row.get("status") == "pending" or not row.get("details")) and row.get("due_va_key"):
        virtual_account = await due.get(
            f"/v1/virtual_accounts/{row['due_va_key']}",
            account_id=due_account_id,
        )
        row = await upsert_virtual_account(user.id, virtual_account)
    return row


async def delete_virtual_account(
    user: CurrentUser,
    virtual_account_id: str,
    *,
    due: DueClient | None = None,
) -> dict[str, Any]:
    """Deactivate a virtual account on Due and mark it deactivated locally."""
    due = due or get_due_client()
    supabase = get_supabase_client()
    _, due_account_id = await require_due_account(user)
    row = await supabase.fetch_one(
        "virtual_accounts",
        {"id": virtual_account_id, "user_id": user.id},
    )
    if not row:
        raise DueAPIError(404, "virtual_account_not_found", "Virtual account not found.")
    if not row.get("due_va_key"):
        raise DueAPIError(409, "missing_va_key", "Virtual account cannot be deactivated.")

    await due.delete(f"/v1/virtual_accounts/{row['due_va_key']}", account_id=due_account_id)
    updated = await supabase.update(
        "virtual_accounts",
        {"status": "deactivated"},
        {"id": virtual_account_id, "user_id": user.id},
    )
    if not updated:
        raise DueAPIError(404, "virtual_account_not_found", "Virtual account not found.")
    return updated[0]


async def get_micro_deposits(
    user: CurrentUser,
    virtual_account_id: str,
    *,
    due: DueClient | None = None,
) -> dict[str, Any]:
    """Fetch micro-deposit verification transactions for a virtual account."""
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    row = await get_virtual_account(user, virtual_account_id, refresh=False, due=due)
    due_va_id = row.get("due_va_id")
    if not due_va_id:
        return {"items": []}
    return await due.get(
        "/v1/transactions",
        params={"virtualAccountId": due_va_id},
        account_id=due_account_id,
    )
