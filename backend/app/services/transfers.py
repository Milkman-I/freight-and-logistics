import base64
import binascii
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from app.clients.due import DueClient, get_due_client
from app.clients.supabase import get_supabase_client
from app.clients.vault import VaultClient
from app.config import Settings, get_settings
from app.core.auth import CurrentUser, require_due_account, require_verified_user
from app.core.errors import DueAPIError
from app.schemas.transfers import CreateTransferRequest, TransferEstimateOrQuoteRequest
from app.services.wallets import get_owned_wallet

_CRYPTO_CURRENCIES = {"USDC", "EURC", "USDT", "BRLA", "ETH"}


def amount_to_minor(amount: str | float | None, currency: str) -> int:
    if amount is None:
        return 0
    decimals = 6 if currency.upper() in _CRYPTO_CURRENCIES else 2
    val = Decimal(str(amount)) * (Decimal(10) ** decimals)
    return max(1, int(val))


def _decode_jwt_payload(token: str) -> dict[str, Any]:
    """Decode JWT payload (unverified locally; Due validates signature) to pre-check amounts."""
    parts = token.split(".")
    if len(parts) != 3:
        return {}
    try:
        padded = parts[1] + "=" * (-len(parts[1]) % 4)
        return json.loads(base64.urlsafe_b64decode(padded))
    except (ValueError, TypeError, binascii.Error):
        return {}


def _build_quote_body(payload: TransferEstimateOrQuoteRequest, settings: Settings) -> dict[str, Any]:
    src: dict[str, Any] = {
        "rail": payload.source.rail,
        "currency": payload.source.currency.upper(),
    }
    if payload.source.amount is not None:
        src["amount"] = payload.source.amount
    if payload.source.channel_type:
        src["channelType"] = payload.source.channel_type

    dst: dict[str, Any] = {
        "rail": payload.destination.rail,
        "currency": payload.destination.currency.upper(),
    }
    if payload.destination.amount is not None:
        dst["amount"] = payload.destination.amount
    if payload.destination.channel_type:
        dst["channelType"] = payload.destination.channel_type

    # Inject configurable platform fees on the destination leg when receiving exact or payout
    if settings.default_app_fee_bps != 0 or settings.default_app_fee_amount != 0:
        dst_amt = float(payload.destination.amount or 0)
        target = dst if dst_amt > 0 or src["currency"] in _CRYPTO_CURRENCIES else src
        if settings.default_app_fee_bps != 0:
            target["applicationFeeBps"] = settings.default_app_fee_bps
        if settings.default_app_fee_amount != 0:
            target["applicationFeeAmount"] = settings.default_app_fee_amount

    return {"source": src, "destination": dst}


async def estimate_transfer(
    user: CurrentUser,
    payload: TransferEstimateOrQuoteRequest,
    *,
    due: DueClient | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    due = due or get_due_client()
    settings = settings or get_settings()
    _, due_account_id = await require_due_account(user)
    body = _build_quote_body(payload, settings)
    return await due.post("/v1/transfers/estimate", account_id=due_account_id, json_body=body)


async def quote_transfer(
    user: CurrentUser,
    payload: TransferEstimateOrQuoteRequest,
    *,
    due: DueClient | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    due = due or get_due_client()
    settings = settings or get_settings()
    _, due_account_id = await require_verified_user(user)
    body = _build_quote_body(payload, settings)
    return await due.post("/v1/transfers/quote", account_id=due_account_id, json_body=body)


async def _compute_usd_minor(
    amount: str | float,
    currency: str,
    due: DueClient,
) -> int:
    cur = currency.upper()
    if cur in {"USD", "USDC", "USDT"}:
        return max(1, int(Decimal(str(amount)) * Decimal(100)))
    fx = await due.fx_post(
        "/quote",
        json_body={"currencyIn": cur, "currencyOut": "USD", "amountIn": str(amount)},
    )
    return max(1, int(Decimal(str(fx["amountOut"])) * Decimal(100)))


async def _enforce_limits(user_id: str, usd_minor: int, settings: Settings) -> None:
    if settings.max_transfer_usd > 0:
        max_minor = int(Decimal(str(settings.max_transfer_usd)) * Decimal(100))
        if usd_minor > max_minor:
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
            columns="usd_equivalent_minor,status",
            gte_filters={"created_at": since},
        )
        excluded = {"failed", "canceled", "expired", "refund_processed"}
        used_minor = sum(
            int(r.get("usd_equivalent_minor") or 0)
            for r in rows
            if r.get("status") not in excluded
        )
        daily_minor = int(Decimal(str(settings.daily_transfer_limit_usd)) * Decimal(100))
        if used_minor + usd_minor > daily_minor:
            raise DueAPIError(
                429,
                "daily_transfer_limit_exceeded",
                f"24h outbound limit of USD {settings.daily_transfer_limit_usd:.2f} exceeded.",
            )


async def upsert_transfer_row(
    user_id: str,
    tf: dict[str, Any],
    *,
    direction: str,
    wallet_id: str | None = None,
    recipient_id: str | None = None,
    external_id: str | None = None,
    usd_equivalent_minor: int | None = None,
    category: str = "",
) -> dict[str, Any]:
    src = tf.get("source") or {}
    dst = tf.get("destination") or {}
    currency = str(src.get("currency") or dst.get("currency") or "USD").upper()
    raw_amount = src.get("amount") or dst.get("amount") or "0"
    amount_minor = amount_to_minor(raw_amount, currency)
    rail = src.get("rail") or dst.get("rail")

    row: dict[str, Any] = {
        "user_id": user_id,
        "due_transfer_id": tf["id"],
        "direction": direction,
        "amount_minor": amount_minor,
        "currency": currency,
        "rail": rail,
        "status": tf.get("status") or "awaiting_funds",
        "description": str(src.get("memo") or dst.get("memo") or rail or ""),
        "counterparty": str(dst.get("label") or ""),
        "category": category,
        "source_currency": src.get("currency"),
        "destination_currency": dst.get("currency"),
        "fx_rate": tf.get("fxRate"),
        "fee_minor": amount_to_minor(src.get("fee"), currency) if src.get("fee") else 0,
        "app_fee_minor": (
            amount_to_minor(src.get("applicationFee"), currency)
            if src.get("applicationFee")
            else 0
        ),
        "expires_at": tf.get("expiresAt"),
    }
    if wallet_id is not None:
        row["wallet_id"] = wallet_id
    if recipient_id is not None:
        row["recipient_id"] = recipient_id
    if external_id or tf.get("externalId"):
        row["external_id"] = external_id or tf.get("externalId")
    if usd_equivalent_minor is not None:
        row["usd_equivalent_minor"] = usd_equivalent_minor

    return await get_supabase_client().upsert_one(
        "transfers",
        row,
        on_conflict="due_transfer_id",
    )


async def create_transfer(
    user: CurrentUser,
    payload: CreateTransferRequest,
    *,
    due: DueClient | None = None,
    vault_client: VaultClient | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    due = due or get_due_client()
    settings = settings or get_settings()
    vault_client = vault_client or VaultClient(due=due, settings=settings)
    sb = get_supabase_client()
    _, due_account_id = await require_verified_user(user)

    # Idempotency check
    existing_tx = await sb.fetch_one(
        "transfers",
        {"user_id": user.id, "external_id": payload.external_id},
    )
    if existing_tx:
        return {"transfer": existing_tx, "execution_mode": "idempotent_replay"}

    # Validate recipient ownership
    recipient = await sb.fetch_one(
        "recipients",
        {"id": payload.recipient_id, "user_id": user.id, "is_active": True},
    )
    if not recipient:
        raise DueAPIError(404, "recipient_not_found", "Recipient not found or inactive.")

    # Validate optional source wallet ownership
    wallet: dict[str, Any] | None = None
    if payload.source_wallet_id:
        wallet = await get_owned_wallet(user.id, payload.source_wallet_id)

    # Pre-check limits if quote JWT exposes source amount & currency
    q_claims = _decode_jwt_payload(payload.quote_token)
    q_src = q_claims.get("source") if isinstance(q_claims, dict) else None
    usd_minor: int | None = None
    if isinstance(q_src, dict) and q_src.get("amount") and q_src.get("currency"):
        usd_minor = await _compute_usd_minor(q_src["amount"], q_src["currency"], due)
        await _enforce_limits(user.id, usd_minor, settings)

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

    tf = await due.post("/v1/transfers", account_id=due_account_id, json_body=body)
    due_tf_id = str(tf["id"])

    if usd_minor is None:
        src = tf.get("source") or {}
        if src.get("amount") and src.get("currency"):
            usd_minor = await _compute_usd_minor(src["amount"], src["currency"], due)
            await _enforce_limits(user.id, usd_minor, settings)

    execution_mode = "fiat_instructions"
    funding_address: dict[str, Any] | None = None

    if wallet and wallet.get("kind") == "due_vault":
        key_id = wallet.get("due_vault_key_id")
        if not key_id:
            raise DueAPIError(409, "vault_key_missing", "Vault key ID missing for source wallet.")
        intent = await due.post(
            f"/v1/transfers/{due_tf_id}/transfer_intent",
            account_id=due_account_id,
            json_body={},
        )
        for signable in intent.get("signables") or []:
            sig = await vault_client.sign_hash(
                vault_key_id=str(key_id),
                hash_hex=str(signable["hash"]),
            )
            signable["signature"] = sig
        submitted = await due.post(
            "/v1/transfer_intents/submit",
            account_id=due_account_id,
            json_body=intent,
        )
        if isinstance(submitted, dict) and submitted.get("status"):
            tf["status"] = submitted["status"]
        execution_mode = "vault_submitted"
    elif wallet and wallet.get("kind") == "external":
        funding_address = await due.post(
            f"/v1/transfers/{due_tf_id}/funding_address",
            account_id=due_account_id,
            json_body={},
        )
        execution_mode = "funding_address"

    tx_row = await upsert_transfer_row(
        user.id,
        tf,
        direction="out",
        wallet_id=wallet["id"] if wallet else None,
        recipient_id=recipient["id"],
        external_id=payload.external_id,
        usd_equivalent_minor=usd_minor,
    )
    return {
        "transfer": tx_row,
        "execution_mode": execution_mode,
        "funding_address": funding_address,
        "transfer_instructions": tf.get("transferInstructions"),
    }


async def list_transfers(
    user: CurrentUser,
    *,
    sync: bool = False,
    due: DueClient | None = None,
) -> list[dict[str, Any]]:
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)

    if sync:
        raw = await due.get("/v1/transfers", account_id=due_account_id)
        items = raw if isinstance(raw, list) else raw.get("items", [])
        for tf in items:
            if isinstance(tf, dict) and tf.get("id"):
                src = tf.get("source") or {}
                direction = "in" if src.get("virtualAccountId") else "out"
                await upsert_transfer_row(user.id, tf, direction=direction)

    return await get_supabase_client().fetch_many(
        "transfers",
        {"user_id": user.id},
        order_by="created_at",
        desc=True,
        limit=200,
    )


async def get_transfer(
    user: CurrentUser,
    transfer_id: str,
    *,
    sync: bool = False,
    due: DueClient | None = None,
) -> dict[str, Any]:
    due = due or get_due_client()
    _, due_account_id = await require_due_account(user)
    row = await get_supabase_client().fetch_one(
        "transfers",
        {"id": transfer_id, "user_id": user.id},
    )
    if not row:
        raise DueAPIError(404, "transfer_not_found", "Transfer not found.")
    if sync and row.get("due_transfer_id"):
        tf = await due.get(f"/v1/transfers/{row['due_transfer_id']}", account_id=due_account_id)
        row = await upsert_transfer_row(user.id, tf, direction=row["direction"])
    return row


async def get_funding_address(
    user: CurrentUser,
    transfer_id: str,
    *,
    due: DueClient | None = None,
) -> dict[str, Any]:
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
