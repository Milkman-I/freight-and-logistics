import base64
import binascii
import json
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.clients.due import DueClient, extract_items, get_due_client, require_field
from app.clients.supabase import get_supabase_client
from app.clients.vault import VaultClient
from app.config import Settings, get_settings
from app.core.auth import CurrentUser, require_due_account, require_verified_user
from app.core.errors import DueAPIError
from app.schemas.transfers import (
    CreateTransferRequest,
    QuoteSideInput,
    TransferQuoteRequest,
)
from app.services.fees import resolve_user_app_fee
from app.services.wallets import get_owned_wallet

_STABLECOIN_CURRENCIES = {"USDC", "EURC", "USDT", "BRLA"}
_ZERO_DECIMAL_CURRENCIES = {
    "BIF",
    "CLP",
    "GNF",
    "JPY",
    "KRW",
    "PYG",
    "RWF",
    "TZS",
    "UGX",
    "VND",
    "XAF",
    "XOF",
    "XPF",
}


def _currency_decimals(currency: str) -> int:
    code = currency.upper()
    if code == "ETH":
        return 18
    if code in _STABLECOIN_CURRENCIES:
        return 6
    if code in _ZERO_DECIMAL_CURRENCIES:
        return 0
    return 2


def amount_to_minor(amount: str | float | Decimal | None, currency: str) -> int:
    """Convert a decimal amount string/float into integer minor units (0 if <= 0)."""
    if amount is None:
        return 0
    try:
        dec = Decimal(str(amount))
    except (InvalidOperation, ValueError) as exc:
        raise DueAPIError(400, "invalid_amount", f"Invalid amount '{amount}'.") from exc
    if not dec.is_finite():
        raise DueAPIError(400, "invalid_amount", f"Invalid non-finite amount '{amount}'.")
    if dec <= 0:
        return 0

    decimals = _currency_decimals(currency)
    scaled = (dec * (Decimal(10) ** decimals)).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return max(1, int(scaled))


def _decode_jwt_payload(token: str) -> dict[str, Any]:
    """Decode JWT payload (unverified locally; Due validates signature) to pre-check amounts."""
    parts = token.split(".")
    if len(parts) != 3:
        return {}
    try:
        padded = parts[1] + "=" * (-len(parts[1]) % 4)
        decoded = json.loads(base64.urlsafe_b64decode(padded))
        return decoded if isinstance(decoded, dict) else {}
    except (ValueError, TypeError, binascii.Error):
        return {}


def _build_quote_side(side: QuoteSideInput) -> dict[str, Any]:
    data: dict[str, Any] = {
        "rail": side.rail,
        "currency": side.currency.upper(),
    }
    if side.amount is not None:
        data["amount"] = side.amount
    if side.channel_type:
        data["channelType"] = side.channel_type
    return data


def _build_quote_body(
    payload: TransferQuoteRequest,
    settings: Settings,
    *,
    fee_bps: int | None = None,
    fee_amount: float | None = None,
) -> dict[str, Any]:
    src = _build_quote_side(payload.source)
    dst = _build_quote_side(payload.destination)

    eff_bps = settings.default_app_fee_bps if fee_bps is None else fee_bps
    eff_amt = settings.default_app_fee_amount if fee_amount is None else fee_amount

    # Inject configurable platform fees on the destination leg when receiving exact or payout
    if eff_bps != 0 or eff_amt != 0:
        dst_amt = Decimal(payload.destination.amount or "0")
        target = dst if dst_amt > 0 or src["currency"] in _STABLECOIN_CURRENCIES else src
        if eff_bps != 0:
            target["applicationFeeBps"] = eff_bps
        if eff_amt != 0:
            target["applicationFeeAmount"] = str(eff_amt)

    return {"source": src, "destination": dst}


async def estimate_transfer(
    user: CurrentUser,
    payload: TransferQuoteRequest,
    *,
    due: DueClient | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Request an indicative transfer cost estimate from Due."""
    due = due or get_due_client()
    settings = settings or get_settings()
    _, due_account_id = await require_due_account(user)
    fee_bps, fee_amount = await resolve_user_app_fee(user.id, settings)
    body = _build_quote_body(payload, settings, fee_bps=fee_bps, fee_amount=fee_amount)
    return await due.post("/v1/transfers/estimate", account_id=due_account_id, json_body=body)


async def quote_transfer(
    user: CurrentUser,
    payload: TransferQuoteRequest,
    *,
    due: DueClient | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Request a short-lived executable transfer quote token from Due."""
    due = due or get_due_client()
    settings = settings or get_settings()
    _, due_account_id = await require_verified_user(user)
    fee_bps, fee_amount = await resolve_user_app_fee(user.id, settings)
    body = _build_quote_body(payload, settings, fee_bps=fee_bps, fee_amount=fee_amount)
    return await due.post("/v1/transfers/quote", account_id=due_account_id, json_body=body)


async def _compute_usd_minor(
    amount: str | float,
    currency: str,
    due: DueClient,
) -> int:
    cur = currency.upper()
    if cur in {"USD", "USDC", "USDT"}:
        return max(
            1,
            int((Decimal(str(amount)) * Decimal(100)).quantize(Decimal(1), rounding=ROUND_HALF_UP)),
        )
    fx = await due.fx_post(
        "/quote",
        json_body={"currencyIn": cur, "currencyOut": "USD", "amountIn": str(amount)},
    )
    amount_out = require_field(fx, "amountOut", context="fx quote")
    return max(
        1,
        int((Decimal(str(amount_out)) * Decimal(100)).quantize(Decimal(1), rounding=ROUND_HALF_UP)),
    )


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
            int(r.get("usd_equivalent_minor") or 0) for r in rows if r.get("status") not in excluded
        )
        daily_minor = int(Decimal(str(settings.daily_transfer_limit_usd)) * Decimal(100))
        if used_minor + usd_minor > daily_minor:
            raise DueAPIError(
                429,
                "daily_transfer_limit_exceeded",
                f"24h outbound limit of USD {settings.daily_transfer_limit_usd:.2f} exceeded.",
            )


def _extract_leg_fee_minor(
    src: dict[str, Any],
    dst: dict[str, Any],
    field: str,
    default_currency: str,
) -> int:
    if src.get(field):
        return amount_to_minor(src[field], str(src.get("currency") or default_currency))
    if dst.get(field):
        return amount_to_minor(dst[field], str(dst.get("currency") or default_currency))
    return 0


async def upsert_transfer(
    user_id: str,
    transfer: dict[str, Any],
    *,
    direction: str,
    wallet_id: str | None = None,
    recipient_id: str | None = None,
    external_id: str | None = None,
    usd_equivalent_minor: int | None = None,
    category: str | None = None,
    last_event_at: str | None = None,
) -> dict[str, Any]:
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

    amount_minor = amount_to_minor(raw_amount, currency)
    rail = src.get("rail") or dst.get("rail")

    row: dict[str, Any] = {
        "user_id": user_id,
        "due_transfer_id": due_transfer_id,
        "direction": direction,
        "amount_minor": amount_minor,
        "currency": currency,
        "rail": rail,
        "status": transfer.get("status") or "awaiting_funds",
        "description": str(src.get("memo") or dst.get("memo") or rail or ""),
        "counterparty": str(dst.get("label") or ""),
        "source_currency": src.get("currency"),
        "destination_currency": dst.get("currency"),
        "fx_rate": transfer.get("fxRate"),
        "fee_minor": _extract_leg_fee_minor(src, dst, "fee", currency),
        "app_fee_minor": _extract_leg_fee_minor(src, dst, "applicationFee", currency),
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
    if usd_equivalent_minor is not None:
        row["usd_equivalent_minor"] = usd_equivalent_minor
    if last_event_at is not None:
        row["last_event_at"] = last_event_at

    return await get_supabase_client().upsert_one(
        "transfers",
        row,
        on_conflict="due_transfer_id",
    )


async def _submit_vault_intent(
    due: DueClient,
    vault_client: VaultClient,
    due_account_id: str,
    due_tf_id: str,
    key_id: str,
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
        "/v1/transfer_intents/submit",
        account_id=due_account_id,
        json_body=intent,
    )
    return submitted.get("status") if isinstance(submitted, dict) else None


async def _precheck_transfer_limits(
    user_id: str,
    quote_token: str,
    due: DueClient,
    settings: Settings,
) -> int | None:
    claims = _decode_jwt_payload(quote_token)
    if not isinstance(claims, dict):
        return None
    for leg_key in ("source", "destination"):
        leg = claims.get(leg_key)
        if isinstance(leg, dict) and leg.get("amount") and leg.get("currency"):
            usd_minor = await _compute_usd_minor(leg["amount"], leg["currency"], due)
            await _enforce_limits(user_id, usd_minor, settings)
            return usd_minor
    return None


async def _create_or_recover_due_transfer(
    due: DueClient,
    due_account_id: str,
    body: dict[str, Any],
    external_id: str,
) -> dict[str, Any]:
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


async def _execute_transfer_funding(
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
    usd_minor: int | None,
) -> tuple[dict[str, Any], str, dict[str, Any] | None]:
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
                usd_equivalent_minor=usd_minor,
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
                usd_minor=existing_tx.get("usd_equivalent_minor"),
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

    usd_minor = await _precheck_transfer_limits(user.id, payload.quote_token, due, settings)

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

    was_prechecked = usd_minor is not None
    if usd_minor is None:
        src = transfer.get("source") or {}
        if src.get("amount") and src.get("currency"):
            usd_minor = await _compute_usd_minor(src["amount"], src["currency"], due)
    if not was_prechecked and usd_minor is not None:
        await _enforce_limits(user.id, usd_minor, settings)

    # Persist immediately so a failure in vault signing or funding_address
    # never orphans the transfer out of Supabase.
    tx_row = await upsert_transfer(
        user.id,
        transfer,
        direction="out",
        wallet_id=wallet["id"] if wallet else None,
        recipient_id=recipient["id"],
        external_id=payload.external_id,
        usd_equivalent_minor=usd_minor,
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
        usd_minor=usd_minor,
    )
    return {
        "transfer": tx_row,
        "execution_mode": execution_mode,
        "funding_address": funding_address,
        "transfer_instructions": transfer.get("transferInstructions"),
    }


async def resolve_inbound_sweep(
    supabase: Any,
    va_id: str | None,
    direction: str,
) -> tuple[str | None, str]:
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


async def list_transfers(
    user: CurrentUser,
    *,
    sync: bool = False,
    due: DueClient | None = None,
) -> list[dict[str, Any]]:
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


async def get_transfer(
    user: CurrentUser,
    transfer_id: str,
    *,
    sync: bool = False,
    due: DueClient | None = None,
) -> dict[str, Any]:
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


async def get_funding_address(
    user: CurrentUser,
    transfer_id: str,
    *,
    due: DueClient | None = None,
) -> dict[str, Any]:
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
