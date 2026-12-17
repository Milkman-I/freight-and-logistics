from typing import Any

from app.banks import BaseBankRail, get_bank_rail
from app.clients.due import DueClient, extract_items, get_due_client
from app.config import Settings, get_settings
from app.core.auth import CurrentUser, require_due_account, require_verified_user
from app.core.due_errors import DueErrorCode, is_due_conflict
from app.core.errors import DueAPIError
from app.db.compliance import list_user_endorsements
from app.db.virtual_accounts import (
    find_active_virtual_account,
    get_user_virtual_account,
    list_user_virtual_accounts,
    save_virtual_account,
)
from app.db.wallets import get_user_wallet_by_due_id
from app.schemas.virtual_accounts import CreateVirtualAccountRequest
from app.services.compliance import list_endorsements
from app.services.fees import get_user_fee
from app.services.wallets import get_owned_wallet
from app.utils.due_mappers import extract_va_fields


def _extract_matching_channels(
    channels_raw: Any, schema_in: str, currency_in: str, account_type: str | None
) -> list[dict[str, Any]]:
    channels = extract_items(channels_raw, key="channels")
    return [
        channel
        for channel in channels
        if channel.get("type") == "static_deposit"
        and str(channel.get("currencyCode", "")).upper() == currency_in
        and schema_in in (channel.get("railSettings") or {}).get("schemas", [])
        and (not account_type or channel.get("accountType") in (None, "any", account_type))
    ]


async def _check_channel_available(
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


async def _check_endorsements_approved(
    user: CurrentUser, due_account_id: str, required_codes: set[str], due: DueClient
) -> None:
    """Verify all required endorsements are approved, syncing from Due if missing locally."""
    if not required_codes:
        return
    endorsement_rows = await list_user_endorsements(user.id, codes=list(required_codes))
    approved = {row["code"] for row in endorsement_rows if row.get("status") == "approved"}
    missing = sorted(required_codes - approved)
    if missing:
        synced = await list_endorsements(user, due=due, due_account_id=due_account_id)
        approved |= {e.code for e in synced if e.status == "approved"}
        missing = sorted(required_codes - approved)
    if missing:
        raise DueAPIError(
            400,
            "endorsement_required",
            f"Required endorsements not approved yet: {', '.join(missing)}",
            fields={"missing_endorsements": missing},
        )


async def _ensure_va_prerequisites(
    user: CurrentUser,
    profile: dict[str, Any],
    due_account_id: str,
    bank_rail: BaseBankRail,
    schema_in: str,
    currency_in: str,
    due: DueClient,
) -> None:
    """Verify rail eligibility, channel availability, and required endorsements."""
    eligibility = bank_rail.check_eligibility(profile)
    if not eligibility.eligible:
        raise DueAPIError(
            403,
            "rail_ineligible",
            eligibility.reason or "Your account is not eligible for this bank rail.",
            fields={"requirements": list(eligibility.requirements)},
        )

    required_codes = await _check_channel_available(
        due_account_id,
        schema_in,
        currency_in,
        due,
        account_type=profile.get("account_type"),
    )
    # Enforce named EUR IBANs for business accounts before opening a SEPA VA.
    if (
        schema_in == "bank_sepa"
        and currency_in == "EUR"
        and profile.get("account_type") == "business"
    ):
        required_codes.add("eur_va_named_v1")
    await _check_endorsements_approved(user, due_account_id, required_codes, due)


async def _recover_existing_va(
    due: DueClient,
    due_account_id: str,
    *,
    due_wallet_id: str,
    schema_in: str,
    currency_in: str,
    rail_out: str,
    currency_out: str,
) -> dict[str, Any] | None:
    """Recover an existing matching virtual account on Due after a 409 conflict."""
    items = await due.paginate_items("/v1/virtual_accounts/list", account_id=due_account_id)
    return next(
        (
            va
            for va in items
            if va.get("destination") == due_wallet_id
            and va.get("schemaIn") == schema_in
            and str(va.get("currencyIn") or "").upper() == currency_in
            and va.get("railOut") == rail_out
            and str(va.get("currencyOut") or "").upper() == currency_out
        ),
        None,
    )


async def upsert_virtual_account(
    user_id: str, virtual_account: dict[str, Any], *, wallet_row: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Upsert a Due virtual account into Supabase."""
    row = {"user_id": user_id, **extract_va_fields(virtual_account, wallet_row=wallet_row)}
    if not row.get("wallet_id") and virtual_account.get("destination"):
        wallet = await get_user_wallet_by_due_id(user_id, str(virtual_account["destination"]))
        if wallet:
            row["wallet_id"] = wallet["id"]

    return await save_virtual_account(row)


async def list_virtual_accounts(
    user: CurrentUser, *, sync: bool = False, due: DueClient | None = None
) -> list[dict[str, Any]]:
    """List the user's virtual accounts, optionally syncing from Due."""
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)

    if sync:
        for virtual_account in await due.paginate_items(
            "/v1/virtual_accounts/list", account_id=due_account_id
        ):
            if virtual_account.get("key"):
                await upsert_virtual_account(user.id, virtual_account)

    return await list_user_virtual_accounts(user.id)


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
    profile, due_account_id = await require_verified_user(user)
    wallet = await get_owned_wallet(user.id, payload.wallet_id)
    due_wallet_id = wallet.get("due_wallet_id")
    if not due_wallet_id:
        raise DueAPIError(409, "wallet_not_linked", "Wallet is not linked to Due.")

    rail_out = payload.rail_out or settings.default_settlement_rail
    currency_in = payload.currency_in.upper()
    currency_out = (payload.currency_out or settings.default_settlement_currency).upper()
    bank_rail = get_bank_rail(payload.schema_in)

    existing_va = await find_active_virtual_account(
        {
            "user_id": user.id,
            "wallet_id": wallet["id"],
            "schema_in": payload.schema_in,
            "currency_in": currency_in,
            "rail_out": rail_out,
            "currency_out": currency_out,
        }
    )
    if existing_va:
        return existing_va

    await _ensure_va_prerequisites(
        user,
        profile,
        due_account_id,
        bank_rail,
        payload.schema_in,
        currency_in,
        due,
    )

    fee_bps, fee_amount = await get_user_fee(user.id, settings)
    body = bank_rail.build_va_payload(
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
        if not is_due_conflict(exc, DueErrorCode.VIRTUAL_ACCOUNT_ALREADY_EXISTS):
            raise
        recovered = await _recover_existing_va(
            due,
            due_account_id,
            due_wallet_id=due_wallet_id,
            schema_in=payload.schema_in,
            currency_in=currency_in,
            rail_out=rail_out,
            currency_out=currency_out,
        )
        if not recovered:
            raise
        virtual_account = recovered
    return await upsert_virtual_account(user.id, virtual_account, wallet_row=wallet)


async def _get_virtual_account_with_due_id(
    user: CurrentUser,
    virtual_account_id: str,
    *,
    refresh: bool = False,
    due: DueClient | None = None,
) -> tuple[dict[str, Any], str]:
    """Fetch a virtual account (auto-refreshing pending ones) along with the user's Due ID."""
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    row = await get_user_virtual_account(user.id, virtual_account_id)
    if not row:
        raise DueAPIError(404, "virtual_account_not_found", "Virtual account not found.")

    if (refresh or row.get("status") == "pending" or not row.get("details")) and row.get(
        "due_va_key"
    ):
        virtual_account = await due.get(
            f"/v1/virtual_accounts/{row['due_va_key']}",
            account_id=due_account_id,
        )
        row = await upsert_virtual_account(user.id, virtual_account)
    return row, due_account_id


async def get_virtual_account(
    user: CurrentUser,
    virtual_account_id: str,
    *,
    refresh: bool = False,
    due: DueClient | None = None,
) -> dict[str, Any]:
    """Fetch a virtual account by ID, refreshing from Due when pending or requested."""
    row, _ = await _get_virtual_account_with_due_id(
        user, virtual_account_id, refresh=refresh, due=due
    )
    return row


async def get_micro_deposits(
    user: CurrentUser, virtual_account_id: str, *, due: DueClient | None = None
) -> dict[str, Any]:
    """Fetch micro-deposit verification transactions for a virtual account."""
    due = due or get_due_client()
    row, due_account_id = await _get_virtual_account_with_due_id(
        user, virtual_account_id, refresh=False, due=due
    )
    due_va_id = row.get("due_va_id")
    if not due_va_id:
        return {"items": []}
    return await due.get(
        "/v1/transactions",
        params={"virtualAccountId": due_va_id},
        account_id=due_account_id,
    )
