from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from app.clients.due import DueClient, extract_items, get_due_client, require_field
from app.clients.supabase import get_supabase_client
from app.clients.vault import VaultClient
from app.config import Settings, get_settings
from app.core.auth import CurrentUser, require_due_account, require_verified_user
from app.core.errors import DueAPIError
from app.schemas.transfers import CreateTransferRequest, TransferQuoteRequest
from app.services.fees import resolve_user_app_fee
from app.services.wallets import get_owned_wallet
from app.utils.jwt import decode_jwt_payload as _decode_jwt_payload
from app.utils.money import extract_leg_fee as _extract_leg_fee
from app.utils.money import format_decimal, parse_amount
from app.utils.price import build_quote_body as _build_quote_body
from app.utils.price import build_quote_side as _build_quote_side  # noqa: F401
from app.utils.price import compute_usd_amount as _compute_usd_amount


async def _enforce_limits(user_id: str, usd_amount: Decimal, settings: Settings) -> None:
    if settings.max_transfer_usd > 0:
        max_usd = Decimal(str(settings.max_transfer_usd))
        if usd_amount > max_usd:
            raise DueAPIError(
                400,
                "transfer_exceeds_per_tx_limit",
                f"Transfer exceeds per-transfer limit of USD {settings.max_transfer_usd:.2f}.",
            )

    if settings.daily_transfer_limit_usd > 0:
        since = (datetime.now(UTC) - timedelta(hours=24)).isoformat()
        rows = await get_supabase_client().fetch_many(
            "transfers",
            {"user_id": user_id, "direction": "out"},
            columns="usd_equivalent,status",
            gte_filters={"created_at": since},
        )
        excluded = {"failed", "canceled", "expired", "refund_processed"}
        used_usd = sum(
            (parse_amount(r.get("usd_equivalent")) for r in rows if r.get("status") not in excluded),
            Decimal(0),
        )
        daily_usd = Decimal(str(settings.daily_transfer_limit_usd))
        if used_usd + usd_amount > daily_usd:
            raise DueAPIError(
                429,
                "daily_transfer_limit_exceeded",
                f"24h outbound limit of USD {settings.daily_transfer_limit_usd:.2f} exceeded.",
            )


async def _precheck_transfer_limits(user_id: str, quote_token: str, due: DueClient, settings: Settings) -> Decimal | None:
    claims = _decode_jwt_payload(quote_token)
    if not isinstance(claims, dict):
        return None
    for leg_key in ("source", "destination"):
        leg = claims.get(leg_key)
        if isinstance(leg, dict) and leg.get("amount") and leg.get("currency"):
            usd_amount = await _compute_usd_amount(leg["amount"], leg["currency"], due)
            await _enforce_limits(user_id, usd_amount, settings)
            return usd_amount
    return None


async def _create_or_recover_due_transfer(due: DueClient, due_account_id: str, body: dict[str, Any], external_id: str) -> dict[str, Any]:
    try:
        return await due.post("/v1/transfers", account_id=due_account_id, json_body=body)
    except DueAPIError as exc:
        is_conflict = (
            exc.status_code == 409
            or exc.code == "err_transfer_external_id_exists"
            or "already" in exc.message.lower()
        )
        if not is_conflict:
            raise
        items = extract_items(
            await due.get(
                "/v1/transfers",
                params={"externalId": external_id},
                account_id=due_account_id,
            )
        )
        recovered = next((t for t in items if t.get("externalId") == external_id), None)
        if not recovered:
            raise
        return recovered


async def _submit_vault_intent(due: DueClient, vault_client: VaultClient, due_account_id: str, due_tf_id: str, key_id: str) -> str | None:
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
        "/v1/transfer_intents/submit",
        account_id=due_account_id,
        json_body=intent,
    )
    return submitted.get("status") if isinstance(submitted, dict) else None


async def _execute_transfer_funding(*, user_id: str, due: DueClient, vault_client: VaultClient, due_account_id: str, transfer: dict[str, Any], tx_row: dict[str, Any], wallet: dict[str, Any] | None, recipient_id: str, external_id: str, usd_amount: Decimal | None) -> tuple[dict[str, Any], str, dict[str, Any] | None]:
    due_tf_id = str(transfer["id"])
    execution_mode = "fiat_instructions"
    funding_address: dict[str, Any] | None = None

    if wallet and wallet.get("kind") == "due_vault":
        key_id = wallet["due_vault_key_id"]
        new_status = await _submit_vault_intent(
            due, vault_client, due_account_id, due_tf_id, str(key_id)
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
        execution_mode = "vault_submitted"
    elif wallet and wallet.get("kind") == "external":
        funding_address = await due.post(
            f"/v1/transfers/{due_tf_id}/funding_address",
            account_id=due_account_id,
            json_body={},
        )
        execution_mode = "funding_address"

    return tx_row, execution_mode, funding_address


async def resolve_inbound_sweep(supabase: Any, va_id: str | None, direction: str) -> tuple[str | None, str]:
    """Resolve destination wallet_id and external_sweep category for inbound VA transfers."""
    if not va_id or direction != "in":
        return None, ""
    va_row = await supabase.fetch_one(
        "virtual_accounts",
        {"due_va_id": va_id},
        columns="wallet_id",
    )
    wallet_id = va_row.get("wallet_id") if va_row else None
    if not wallet_id:
        return None, ""
    wallet_row = await supabase.fetch_one("wallets", {"id": wallet_id}, columns="kind")
    category = "external_sweep" if (wallet_row and wallet_row.get("kind") == "external") else ""
    return wallet_id, category


async def upsert_transfer(user_id: str, transfer: dict[str, Any], *, direction: str, wallet_id: str | None = None, recipient_id: str | None = None, external_id: str | None = None, usd_equivalent: Decimal | str | float | None = None, category: str | None = None, last_event_at: str | None = None) -> dict[str, Any]:
    """Upsert a Due transfer record into Supabase without overwriting unset metadata."""
    due_transfer_id = str(require_field(transfer, "id", context="transfer"))
    src = transfer.get("source") or {}
    dst = transfer.get("destination") or {}

    if src.get("amount") not in (None, "", "0", 0):
        currency = str(src.get("currency") or dst.get("currency") or "USD").upper()
        raw_amount = src["amount"]
    elif dst.get("amount") not in (None, "", "0", 0):
        currency = str(dst.get("currency") or src.get("currency") or "USD").upper()
        raw_amount = dst["amount"]
    else:
        currency = str(src.get("currency") or dst.get("currency") or "USD").upper()
        raw_amount = "0"

    amount = format_decimal(parse_amount(raw_amount))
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
        "fee": _extract_leg_fee(src, dst, "fee"),
        "app_fee": _extract_leg_fee(src, dst, "applicationFee"),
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
    if last_event_at is not None:
        row["last_event_at"] = last_event_at

    return await get_supabase_client().upsert_one(
        "transfers",
        row,
        on_conflict="due_transfer_id",
    )


async def estimate_transfer(user: CurrentUser, payload: TransferQuoteRequest, *, due: DueClient | None = None, settings: Settings | None = None) -> dict[str, Any]:
    """Request an indicative transfer cost estimate from Due."""
    due = due or get_due_client()
    settings = settings or get_settings()
    _, due_account_id = await require_due_account(user)
    fee_bps, fee_amount = await resolve_user_app_fee(user.id, settings)
    body = _build_quote_body(payload, settings, fee_bps=fee_bps, fee_amount=fee_amount)
    return await due.post("/v1/transfers/estimate", account_id=due_account_id, json_body=body)


async def quote_transfer(user: CurrentUser, payload: TransferQuoteRequest, *, due: DueClient | None = None, settings: Settings | None = None) -> dict[str, Any]:
    """Request a short-lived executable transfer quote token from Due."""
    due = due or get_due_client()
    settings = settings or get_settings()
    _, due_account_id = await require_verified_user(user)
    fee_bps, fee_amount = await resolve_user_app_fee(user.id, settings)
    body = _build_quote_body(payload, settings, fee_bps=fee_bps, fee_amount=fee_amount)
    return await due.post("/v1/transfers/quote", account_id=due_account_id, json_body=body)


async def create_transfer(user: CurrentUser, payload: CreateTransferRequest, *, due: DueClient | None = None, vault_client: VaultClient | None = None, settings: Settings | None = None) -> dict[str, Any]:
    """Create and fund an outbound transfer idempotently using external_id."""
    due = due or get_due_client()
    settings = settings or get_settings()
    vault_client = vault_client or VaultClient(due=due, settings=settings)
    supabase = get_supabase_client()
    _, due_account_id = await require_verified_user(user)

    wallet = (
        await get_owned_wallet(user.id, payload.source_wallet_id)
        if payload.source_wallet_id
        else None
    )
    if wallet and wallet.get("kind") == "due_vault" and not wallet.get("due_vault_key_id"):
        raise DueAPIError(409, "vault_key_missing", "Vault key ID missing for source wallet.")

    existing_tx = await supabase.fetch_one(
        "transfers",
        {"user_id": user.id, "external_id": payload.external_id},
    )
    if existing_tx:
        if (
            existing_tx.get("status") == "awaiting_funds"
            and wallet
            and wallet.get("kind") in {"due_vault", "external"}
            and existing_tx.get("due_transfer_id")
        ):
            due_transfer = await due.get(
                f"/v1/transfers/{existing_tx['due_transfer_id']}",
                account_id=due_account_id,
            )
            tx_row, execution_mode, funding_address = await _execute_transfer_funding(
                user_id=user.id,
                due=due,
                vault_client=vault_client,
                due_account_id=due_account_id,
                transfer=due_transfer,
                tx_row=existing_tx,
                wallet=wallet,
                recipient_id=existing_tx.get("recipient_id") or payload.recipient_id,
                external_id=payload.external_id,
                usd_amount=parse_amount(existing_tx.get("usd_equivalent")) if existing_tx.get("usd_equivalent") is not None else None,
            )
            return {
                "transfer": tx_row,
                "execution_mode": execution_mode,
                "funding_address": funding_address,
                "transfer_instructions": due_transfer.get("transferInstructions"),
            }
        return {
            "transfer": existing_tx,
            "execution_mode": "idempotent_replay",
            "funding_address": None,
            "transfer_instructions": None,
        }

    recipient = await supabase.fetch_one(
        "recipients",
        {"id": payload.recipient_id, "user_id": user.id, "is_active": True},
    )
    if not recipient:
        raise DueAPIError(404, "recipient_not_found", "Recipient not found or inactive.")

    usd_amount = await _precheck_transfer_limits(user.id, payload.quote_token, due, settings)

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

    transfer = await _create_or_recover_due_transfer(due, due_account_id, body, payload.external_id)
    require_field(transfer, "id", context="create transfer")

    was_prechecked = usd_amount is not None
    if usd_amount is None:
        src = transfer.get("source") or {}
        if src.get("amount") and src.get("currency"):
            usd_amount = await _compute_usd_amount(src["amount"], src["currency"], due)
    if not was_prechecked and usd_amount is not None:
        await _enforce_limits(user.id, usd_amount, settings)

    # Persist immediately so a failure in vault signing or funding_address
    # never orphans the transfer out of Supabase.
    tx_row = await upsert_transfer(
        user.id,
        transfer,
        direction="out",
        wallet_id=wallet["id"] if wallet else None,
        recipient_id=recipient["id"],
        external_id=payload.external_id,
        usd_equivalent=usd_amount,
    )

    tx_row, execution_mode, funding_address = await _execute_transfer_funding(
        user_id=user.id,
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
    return {
        "transfer": tx_row,
        "execution_mode": execution_mode,
        "funding_address": funding_address,
        "transfer_instructions": transfer.get("transferInstructions"),
    }


async def list_transfers(user: CurrentUser, *, sync: bool = False, due: DueClient | None = None) -> list[dict[str, Any]]:
    """List transfers for the user, optionally syncing latest states from Due."""
    due = due or get_due_client()
    supabase = get_supabase_client()
    _, due_account_id = await require_due_account(user)

    if sync:
        synced_at = datetime.now(UTC).isoformat()
        for transfer in await due.paginate_items("/v1/transfers", account_id=due_account_id):
            if not transfer.get("id"):
                continue
            src = transfer.get("source") or {}
            va_id = src.get("virtualAccountId")
            direction = "in" if va_id else "out"
            wallet_id, category = await resolve_inbound_sweep(supabase, va_id, direction)
            await upsert_transfer(
                user.id,
                transfer,
                direction=direction,
                wallet_id=wallet_id,
                category=category or None,
                last_event_at=synced_at,
            )

    return await supabase.fetch_many(
        "transfers",
        {"user_id": user.id},
        order_by="created_at",
        desc=True,
        limit=200,
    )


async def get_transfer(user: CurrentUser, transfer_id: str, *, sync: bool = False, due: DueClient | None = None) -> dict[str, Any]:
    """Fetch a single transfer by ID, optionally refreshing from Due."""
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    row = await get_supabase_client().fetch_one(
        "transfers",
        {"id": transfer_id, "user_id": user.id},
    )
    if not row:
        raise DueAPIError(404, "transfer_not_found", "Transfer not found.")
    if sync and row.get("due_transfer_id"):
        transfer = await due.get(
            f"/v1/transfers/{row['due_transfer_id']}",
            account_id=due_account_id,
        )
        row = await upsert_transfer(
            user.id,
            transfer,
            direction=row["direction"],
            last_event_at=datetime.now(UTC).isoformat(),
        )
    return row


async def get_funding_address(user: CurrentUser, transfer_id: str, *, due: DueClient | None = None) -> dict[str, Any]:
    """Request a one-time crypto funding address for an external-wallet transfer."""
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    row = await get_transfer(user, transfer_id, sync=False, due=due)
    due_tf_id = row.get("due_transfer_id")
    if not due_tf_id:
        raise DueAPIError(409, "missing_due_transfer_id", "Transfer has no Due ID.")
    return await due.post(
        f"/v1/transfers/{due_tf_id}/funding_address",
        account_id=due_account_id,
        json_body={},
    )
