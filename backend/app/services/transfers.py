from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from app.clients.due import DueClient, extract_items, get_due_client, require_field
from app.clients.vault import VaultClient
from app.config import Settings, get_settings
from app.core.auth import CurrentUser, require_due_account, require_verified_user
from app.core.due_errors import DueErrorCode, is_due_conflict
from app.core.errors import DueAPIError
from app.db.recipients import get_user_recipient
from app.db.transfers import (
    get_transfer_by_external_id,
    get_user_transfer,
    list_outbound_transfers_since,
    list_user_transfers,
    save_transfer,
)
from app.db.virtual_accounts import list_user_virtual_accounts
from app.db.wallets import list_user_wallets
from app.schemas.transfers import CreateTransferRequest, TransferQuoteRequest
from app.services.compliance import upsert_rfi
from app.services.fees import get_user_fee
from app.services.pricing import build_quote_body, compute_usd_amount
from app.services.wallets import get_owned_wallet
from app.utils.jwt import decode_jwt_payload
from app.utils.money import format_decimal, get_transfer_fee, parse_amount

# --- Validation & Limit Helpers ---


async def _check_transfer_limits(user_id: str, usd_amount: Decimal, settings: Settings) -> None:
    """Enforce per-transfer and 24-hour rolling USD outbound limits."""
    if settings.max_transfer_usd > 0 and usd_amount > Decimal(str(settings.max_transfer_usd)):
        raise DueAPIError(
            400,
            "transfer_exceeds_per_tx_limit",
            f"Transfer exceeds per-transfer limit of USD {settings.max_transfer_usd:.2f}.",
        )

    if settings.daily_transfer_limit_usd <= 0:
        return

    since = (datetime.now(UTC) - timedelta(hours=24)).isoformat()
    rows = await list_outbound_transfers_since(user_id, since)
    excluded = {"failed", "canceled", "expired", "refund_processed"}
    used_usd = sum(
        (parse_amount(r.get("usd_equivalent")) for r in rows if r.get("status") not in excluded),
        Decimal(0),
    )
    if used_usd + usd_amount > Decimal(str(settings.daily_transfer_limit_usd)):
        raise DueAPIError(
            429,
            "daily_transfer_limit_exceeded",
            f"24h outbound limit of USD {settings.daily_transfer_limit_usd:.2f} exceeded.",
        )


async def _check_quote_limits(
    user_id: str, quote_token: str, due: DueClient, settings: Settings
) -> Decimal | None:
    """Decode quote JWT claims and enforce USD limits before creating a transfer."""
    claims = decode_jwt_payload(quote_token)
    for leg_key in ("source", "destination"):
        leg = claims.get(leg_key)
        if isinstance(leg, dict) and leg.get("currency") and parse_amount(leg.get("amount")) > 0:
            usd_amount = await compute_usd_amount(leg["amount"], leg["currency"], due)
            await _check_transfer_limits(user_id, usd_amount, settings)
            return usd_amount
    return None


def _pick_transfer_amount(src: dict[str, Any], dst: dict[str, Any]) -> tuple[str, str]:
    """Return (currency, formatted_amount) from the populated transfer leg."""
    for primary, fallback in ((src, dst), (dst, src)):
        if primary.get("amount") not in (None, "", "0", 0):
            currency = str(primary.get("currency") or fallback.get("currency") or "USD").upper()
            return currency, format_decimal(parse_amount(primary["amount"]))
    currency = str(src.get("currency") or dst.get("currency") or "USD").upper()
    return currency, "0"


def _transfer_response(
    tx_row: dict[str, Any],
    execution_mode: str,
    *,
    funding_address: dict[str, Any] | None = None,
    transfer_instructions: Any = None,
) -> dict[str, Any]:
    return {
        "transfer": tx_row,
        "execution_mode": execution_mode,
        "funding_address": funding_address,
        "transfer_instructions": transfer_instructions,
    }


# --- Due API & Funding Helpers ---


async def _create_due_transfer(
    due: DueClient, due_account_id: str, body: dict[str, Any], external_id: str
) -> dict[str, Any]:
    """Create a transfer on Due, recovering an existing one on duplicate externalId."""
    try:
        return await due.post("/v1/transfers", account_id=due_account_id, json_body=body)
    except DueAPIError as exc:
        if not is_due_conflict(exc, DueErrorCode.TRANSFER_EXTERNAL_ID_EXISTS):
            raise
        items = extract_items(
            await due.get(
                "/v1/transfers", params={"externalId": external_id}, account_id=due_account_id
            )
        )
        recovered = next((t for t in items if t.get("externalId") == external_id), None)
        if not recovered:
            raise
        return recovered


async def _sign_and_submit_vault(
    due: DueClient, vault_client: VaultClient, due_account_id: str, due_tf_id: str, key_id: str
) -> str | None:
    """Fetch transfer_intent, sign all signables with the MPC vault key, and submit."""
    intent = await due.post(
        f"/v1/transfers/{due_tf_id}/transfer_intent",
        account_id=due_account_id,
        json_body={},
    )
    for signable in intent.get("signables") or []:
        signable["signature"] = await vault_client.sign_hash(
            vault_key_id=key_id,
            hash_hex=str(signable["hash"]),
        )
    submitted = await due.post(
        "/v1/transfer_intents/submit", account_id=due_account_id, json_body=intent
    )
    return submitted.get("status") if isinstance(submitted, dict) else None


async def _fund_transfer(
    *,
    user_id: str,
    due: DueClient,
    vault_client: VaultClient,
    due_account_id: str,
    transfer: dict[str, Any],
    tx_row: dict[str, Any],
    wallet: dict[str, Any] | None,
    recipient_id: str,
    external_id: str,
    usd_amount: Decimal | None,
) -> tuple[dict[str, Any], str, dict[str, Any] | None]:
    """Execute wallet-specific funding (MPC vault intent, external address, or fiat)."""
    due_tf_id = str(transfer["id"])

    if wallet and wallet.get("kind") == "due_vault":
        new_status = await _sign_and_submit_vault(
            due, vault_client, due_account_id, due_tf_id, str(wallet["due_vault_key_id"])
        )
        if new_status:
            transfer["status"] = new_status
            tx_row = await upsert_transfer(
                user_id,
                transfer,
                direction="out",
                wallet_id=wallet["id"],
                recipient_id=recipient_id,
                external_id=external_id,
                usd_equivalent=usd_amount,
            )
        return tx_row, "vault_submitted", None

    if wallet and wallet.get("kind") == "external":
        funding_address = await due.post(
            f"/v1/transfers/{due_tf_id}/funding_address",
            account_id=due_account_id,
            json_body={},
        )
        return tx_row, "funding_address", funding_address

    return tx_row, "fiat_instructions", None


async def _replay_existing_transfer(
    *,
    user_id: str,
    due: DueClient,
    vault_client: VaultClient,
    due_account_id: str,
    existing_tx: dict[str, Any],
    wallet: dict[str, Any] | None,
    fallback_recipient_id: str,
    external_id: str,
) -> dict[str, Any]:
    """Retry funding if an existing transfer is still awaiting_funds, else return replay."""
    can_retry_funding = (
        existing_tx.get("status") == "awaiting_funds"
        and wallet
        and wallet.get("kind") in {"due_vault", "external"}
        and existing_tx.get("due_transfer_id")
    )
    if not can_retry_funding:
        return _transfer_response(existing_tx, "idempotent_replay")

    due_transfer = await due.get(
        f"/v1/transfers/{existing_tx['due_transfer_id']}", account_id=due_account_id
    )
    if due_transfer.get("status") != "awaiting_funds":
        tx_row = await upsert_transfer(
            user_id,
            due_transfer,
            direction=existing_tx.get("direction") or "out",
            wallet_id=existing_tx.get("wallet_id"),
            recipient_id=existing_tx.get("recipient_id") or fallback_recipient_id,
            external_id=external_id,
        )
        return _transfer_response(tx_row, "idempotent_replay")

    stored_wallet_id = existing_tx.get("wallet_id")
    funding_wallet = (
        await get_owned_wallet(user_id, str(stored_wallet_id)) if stored_wallet_id else wallet
    )
    raw_usd = existing_tx.get("usd_equivalent")
    tx_row, execution_mode, funding_address = await _fund_transfer(
        user_id=user_id,
        due=due,
        vault_client=vault_client,
        due_account_id=due_account_id,
        transfer=due_transfer,
        tx_row=existing_tx,
        wallet=funding_wallet,
        recipient_id=existing_tx.get("recipient_id") or fallback_recipient_id,
        external_id=external_id,
        usd_amount=parse_amount(raw_usd) if raw_usd is not None else None,
    )
    return _transfer_response(
        tx_row,
        execution_mode,
        funding_address=funding_address,
        transfer_instructions=due_transfer.get("transferInstructions"),
    )


# --- Persistence & Sweep Helpers ---


async def _load_va_sweep_map(user_id: str) -> dict[str, tuple[str, str]]:
    """Build a lookup of due_va_id -> (wallet_id, category) for user inbound sweeps."""
    vas = await list_user_virtual_accounts(user_id)
    wallets = await list_user_wallets(user_id, columns="id,kind")
    wallet_kinds = {str(w["id"]): w.get("kind") for w in wallets if w.get("id")}
    sweep_map: dict[str, tuple[str, str]] = {}
    for va in vas:
        due_va_id = va.get("due_va_id")
        wallet_id = va.get("wallet_id")
        if not due_va_id or not wallet_id:
            continue
        category = "external_sweep" if wallet_kinds.get(str(wallet_id)) == "external" else ""
        sweep_map[str(due_va_id)] = (str(wallet_id), category)
    return sweep_map


async def upsert_transfer(
    user_id: str,
    transfer: dict[str, Any],
    *,
    direction: str,
    wallet_id: str | None = None,
    recipient_id: str | None = None,
    external_id: str | None = None,
    usd_equivalent: Decimal | str | float | None = None,
    category: str | None = None,
) -> dict[str, Any]:
    """Upsert a Due transfer record into Supabase without overwriting unset metadata."""
    due_transfer_id = str(require_field(transfer, "id", context="transfer"))
    src = transfer.get("source") or {}
    dst = transfer.get("destination") or {}
    currency, amount = _pick_transfer_amount(src, dst)
    rail = src.get("rail") or dst.get("rail")

    row: dict[str, Any] = {
        "user_id": user_id,
        "due_transfer_id": due_transfer_id,
        "direction": direction,
        "amount": amount,
        "currency": currency,
        "rail": rail,
        "status": transfer.get("status") or "awaiting_funds",
        "description": str(src.get("memo") or dst.get("memo") or rail or ""),
        "counterparty": str(dst.get("label") or ""),
        "source_currency": src.get("currency"),
        "destination_currency": dst.get("currency"),
        "fx_rate": transfer.get("fxRate"),
        "fee": get_transfer_fee(src, dst, "fee"),
        "app_fee": get_transfer_fee(src, dst, "applicationFee"),
        "expires_at": transfer.get("expiresAt"),
    }
    if category is not None:
        row["category"] = category
    if wallet_id is not None:
        row["wallet_id"] = wallet_id
    if recipient_id is not None:
        row["recipient_id"] = recipient_id
    if external_id or transfer.get("externalId"):
        row["external_id"] = external_id or transfer.get("externalId")
    if usd_equivalent is not None:
        row["usd_equivalent"] = format_decimal(parse_amount(usd_equivalent))

    return await save_transfer(row)


# --- Public Transfer Service ---


async def _request_transfer_pricing(
    user: CurrentUser,
    payload: TransferQuoteRequest,
    endpoint: str,
    *,
    require_verified: bool,
    due: DueClient | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    due = due or get_due_client()
    settings = settings or get_settings()
    guard = require_verified_user if require_verified else require_due_account
    _, due_account_id = await guard(user)
    fee_bps, fee_amount = await get_user_fee(user.id, settings)
    body = build_quote_body(payload, settings, fee_bps=fee_bps, fee_amount=fee_amount)
    return await due.post(endpoint, account_id=due_account_id, json_body=body)


async def estimate_transfer(
    user: CurrentUser,
    payload: TransferQuoteRequest,
    *,
    due: DueClient | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Request an indicative transfer cost estimate from Due."""
    return await _request_transfer_pricing(
        user,
        payload,
        "/v1/transfers/estimate",
        require_verified=False,
        due=due,
        settings=settings,
    )


async def quote_transfer(
    user: CurrentUser,
    payload: TransferQuoteRequest,
    *,
    due: DueClient | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Request a short-lived executable transfer quote token from Due."""
    return await _request_transfer_pricing(
        user,
        payload,
        "/v1/transfers/quote",
        require_verified=True,
        due=due,
        settings=settings,
    )


async def _create_and_persist_transfer(
    *,
    user_id: str,
    payload: CreateTransferRequest,
    due: DueClient,
    vault_client: VaultClient,
    settings: Settings,
    due_account_id: str,
    wallet: dict[str, Any] | None,
    recipient: dict[str, Any],
) -> dict[str, Any]:
    """Validate USD limits, create transfer on Due, persist locally, and fund it."""
    usd_amount = await _check_quote_limits(user_id, payload.quote_token, due, settings)

    body: dict[str, Any] = {
        "quote": payload.quote_token,
        "recipient": recipient["due_recipient_id"],
        "externalId": payload.external_id,
    }
    if wallet and wallet.get("due_wallet_id"):
        body["sender"] = wallet["due_wallet_id"]
    if payload.memo:
        body["memo"] = payload.memo
    if payload.purpose_code:
        body["purposeCode"] = payload.purpose_code

    transfer = await _create_due_transfer(due, due_account_id, body, payload.external_id)
    require_field(transfer, "id", context="create transfer")

    was_prechecked = usd_amount is not None
    if not was_prechecked:
        src = transfer.get("source") or {}
        if src.get("amount") and src.get("currency"):
            usd_amount = await compute_usd_amount(src["amount"], src["currency"], due)

    # Persist immediately so a failure in limits, vault signing, or funding_address never orphans the transfer.
    tx_row = await upsert_transfer(
        user_id,
        transfer,
        direction="out",
        wallet_id=wallet["id"] if wallet else None,
        recipient_id=recipient["id"],
        external_id=payload.external_id,
        usd_equivalent=usd_amount,
    )

    if not was_prechecked and usd_amount is not None:
        await _check_transfer_limits(user_id, usd_amount, settings)

    tx_row, execution_mode, funding_address = await _fund_transfer(
        user_id=user_id,
        due=due,
        vault_client=vault_client,
        due_account_id=due_account_id,
        transfer=transfer,
        tx_row=tx_row,
        wallet=wallet,
        recipient_id=recipient["id"],
        external_id=payload.external_id,
        usd_amount=usd_amount,
    )
    return _transfer_response(
        tx_row,
        execution_mode,
        funding_address=funding_address,
        transfer_instructions=transfer.get("transferInstructions"),
    )


async def create_transfer(
    user: CurrentUser,
    payload: CreateTransferRequest,
    *,
    due: DueClient | None = None,
    vault_client: VaultClient | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Create and fund an outbound transfer idempotently using external_id."""
    due = due or get_due_client()
    settings = settings or get_settings()
    vault_client = vault_client or VaultClient(due=due, settings=settings)
    _, due_account_id = await require_verified_user(user)

    wallet = (
        await get_owned_wallet(user.id, payload.source_wallet_id)
        if payload.source_wallet_id
        else None
    )
    if wallet and wallet.get("kind") == "due_vault" and not wallet.get("due_vault_key_id"):
        raise DueAPIError(409, "vault_key_missing", "Vault key ID missing for source wallet.")

    existing_tx = await get_transfer_by_external_id(user.id, payload.external_id)
    if existing_tx:
        return await _replay_existing_transfer(
            user_id=user.id,
            due=due,
            vault_client=vault_client,
            due_account_id=due_account_id,
            existing_tx=existing_tx,
            wallet=wallet,
            fallback_recipient_id=payload.recipient_id,
            external_id=payload.external_id,
        )

    recipient = await get_user_recipient(user.id, payload.recipient_id, active_only=True)
    if not recipient:
        raise DueAPIError(404, "recipient_not_found", "Recipient not found or inactive.")

    return await _create_and_persist_transfer(
        user_id=user.id,
        payload=payload,
        due=due,
        vault_client=vault_client,
        settings=settings,
        due_account_id=due_account_id,
        wallet=wallet,
        recipient=recipient,
    )


async def list_transfers(
    user: CurrentUser, *, sync: bool = False, due: DueClient | None = None
) -> list[dict[str, Any]]:
    """List transfers for the user, optionally syncing latest states from Due."""
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)

    if sync:
        sweep_map: dict[str, tuple[str, str]] | None = None
        for transfer in await due.paginate_items("/v1/transfers", account_id=due_account_id):
            if not transfer.get("id"):
                continue
            src = transfer.get("source") or {}
            dst = transfer.get("destination") or {}
            va_id = src.get("virtualAccountId") or dst.get("virtualAccountId")
            direction = "in" if va_id else "out"
            wallet_id: str | None = None
            category = ""
            if va_id:
                if sweep_map is None:
                    sweep_map = await _load_va_sweep_map(user.id)
                wallet_id, category = sweep_map.get(str(va_id), (None, ""))
            await upsert_transfer(
                user.id,
                transfer,
                direction=direction,
                wallet_id=wallet_id,
                category=category or None,
            )

    return await list_user_transfers(user.id)


async def get_transfer(
    user: CurrentUser, transfer_id: str, *, sync: bool = False, due: DueClient | None = None
) -> dict[str, Any]:
    """Fetch a single transfer by ID, optionally refreshing from Due."""
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    row = await get_user_transfer(user.id, transfer_id)
    if not row:
        raise DueAPIError(404, "transfer_not_found", "Transfer not found.")
    due_tf_id = row.get("due_transfer_id")
    if sync and due_tf_id and not str(due_tf_id).startswith("txn_"):
        transfer = await due.get(f"/v1/transfers/{due_tf_id}", account_id=due_account_id)
        row = await upsert_transfer(
            user.id,
            transfer,
            direction=row["direction"],
        )
    return row


async def get_funding_address(
    user: CurrentUser, transfer_id: str, *, due: DueClient | None = None
) -> dict[str, Any]:
    """Request a one-time crypto funding address for an external-wallet transfer."""
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    row = await get_user_transfer(user.id, transfer_id)
    if not row:
        raise DueAPIError(404, "transfer_not_found", "Transfer not found.")
    due_tf_id = row.get("due_transfer_id")
    if not due_tf_id:
        raise DueAPIError(409, "missing_due_transfer_id", "Transfer has no Due ID.")
    funding = await due.post(
        f"/v1/transfers/{due_tf_id}/funding_address", account_id=due_account_id, json_body={}
    )
    transfer = await due.get(f"/v1/transfers/{due_tf_id}", account_id=due_account_id)
    if isinstance(funding, dict) and isinstance(transfer, dict):
        src = transfer.get("source") if isinstance(transfer.get("source"), dict) else {}
        dst = transfer.get("destination") if isinstance(transfer.get("destination"), dict) else {}
        return {
            **funding,
            "source_amount": src.get("amount"),
            "destination_amount": dst.get("amount"),
        }
    return funding


async def get_transfer_information_requests(
    user: CurrentUser, transfer_id: str, *, due: DueClient | None = None
) -> dict[str, Any]:
    """Fetch compliance information requests (RFIs) attached to a specific transfer."""
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    row = await get_user_transfer(user.id, transfer_id)
    if not row:
        raise DueAPIError(404, "transfer_not_found", "Transfer not found.")
    due_tf_id = row.get("due_transfer_id")
    if not due_tf_id or str(due_tf_id).startswith("txn_"):
        return {"information_requests": []}

    raw = await due.get(
        f"/v1/transfers/{due_tf_id}/information_requests",
        account_id=due_account_id,
    )
    items: list[dict[str, Any]] = []
    for rfi in extract_items(raw):
        await upsert_rfi(user.id, rfi)
        sub = rfi.get("submission") if isinstance(rfi.get("submission"), dict) else {}
        sub_id = rfi.get("submissionId") or sub.get("id")
        items.append(
            {
                "id": rfi.get("id"),
                "kind": rfi.get("kind") or "due_diligence",
                "status": rfi.get("status") or "requested",
                "reason": rfi.get("reason") or rfi.get("description"),
                "preset_code": rfi.get("presetCode"),
                "submission_id": sub_id,
                "submission_status": sub.get("status"),
                "created_at": rfi.get("createdAt"),
            }
        )
    return {"information_requests": items}
