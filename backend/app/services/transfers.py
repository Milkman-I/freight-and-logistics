import asyncio
import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, cast
from uuid import UUID
from weakref import WeakValueDictionary

import httpx

from app.clients.due import DueClient, extract_items, get_due_client, require_field
from app.config import Settings, get_settings
from app.core.auth import require_due_account, require_verified_user
from app.core.enums import (
    ComplianceTaskKind,
    ExecutionMode,
    RfiStatus,
    TransferDirection,
    TransferStatus,
    WalletKind,
)
from app.core.errors import AppError, ConflictError, NotFoundError, TransferLimitError
from app.db.models import Recipient, Transfer, Wallet
from app.db.recipients import get_user_recipient
from app.db.transfers import (
    get_user_transfer,
    get_user_transfer_by_external_id,
    is_transfer_limit_rejected,
    list_user_active_outbound_amounts_since,
    list_user_transfers,
    save_transfer,
)
from app.db.virtual_accounts import get_va_wallet_sweep_info
from app.schemas.auth import CurrentUser
from app.schemas.meta import JsonValue
from app.schemas.transfers import (
    CreateTransferRequest,
    TransferExecutionResponse,
    TransferInformationRequestItem,
    TransferInformationRequestsResponse,
    TransferQuoteRequest,
    TransferResponse,
)
from app.services.compliance import ComplianceService
from app.services.pricing import (
    build_quote_body,
    compute_usd_amount,
    decode_quote_claims,
)
from app.services.wallets import WalletService
from app.utils.datetime import parse_iso_datetime
from app.utils.money import get_transfer_fee, parse_amount

logger = logging.getLogger(__name__)

_USER_TRANSFER_LOCKS: WeakValueDictionary[UUID, asyncio.Lock] = WeakValueDictionary()


def _get_user_transfer_lock(user_id: UUID) -> asyncio.Lock:
    """Return a per-user async lock that auto-evicts from memory when idle."""
    lock = _USER_TRANSFER_LOCKS.get(user_id)
    if lock is None:
        lock = asyncio.Lock()
        _USER_TRANSFER_LOCKS[user_id] = lock
    return lock


_USD_EQUIVALENT_CURRENCIES: frozenset[str] = frozenset({"USD", "USDC", "USDT"})
_EXCLUDED_LIMIT_STATUSES: frozenset[str] = frozenset(
    {
        TransferStatus.FAILED,
        TransferStatus.CANCELED,
        TransferStatus.EXPIRED,
        TransferStatus.REFUND_PROCESSED,
        TransferStatus.LIMIT_REJECTED,
    }
)


class TransferService:
    """Transfer pricing, USD rolling limits, idempotent execution, and funding."""

    def __init__(
        self,
        due: DueClient | None = None,
        settings: Settings | None = None,
        compliance: ComplianceService | None = None,
        wallets: WalletService | None = None,
    ) -> None:
        self._due = due or get_due_client()
        self._settings = settings or get_settings()
        self._compliance = compliance or ComplianceService(due=self._due, settings=self._settings)
        self._wallets = wallets or WalletService(due=self._due)

    # --- Static Parsing & Response Helpers ---

    @staticmethod
    def _parse_optional_fx_rate(raw: Any) -> Decimal | None:
        """Safely parse a finite non-negative FX rate into Decimal, or return None."""
        if raw is None or isinstance(raw, bool):
            return None
        text = str(raw).strip()
        if not text:
            return None
        try:
            dec = Decimal(text)
        except (InvalidOperation, ValueError):
            return None
        if not dec.is_finite() or dec < 0:
            return None
        return dec

    @staticmethod
    def _pick_transfer_amount(src: dict[str, Any], dst: dict[str, Any]) -> tuple[str, Decimal]:
        """Return (currency, Decimal amount) from the populated transfer leg."""
        for primary, fallback in ((src, dst), (dst, src)):
            if primary.get("amount") not in (None, "", "0", 0):
                currency = str(primary.get("currency") or fallback.get("currency") or "USD").upper()
                return currency, parse_amount(primary["amount"])
        currency = str(src.get("currency") or dst.get("currency") or "USD").upper()
        return currency, Decimal(0)

    @staticmethod
    def _transfer_response(
        tx_row: Transfer,
        execution_mode: ExecutionMode,
        *,
        funding_address: dict[str, Any] | None = None,
        transfer_instructions: JsonValue = None,
    ) -> TransferExecutionResponse:
        return TransferExecutionResponse(
            transfer=TransferResponse.model_validate(tx_row),
            execution_mode=execution_mode,
            funding_address=funding_address,
            transfer_instructions=transfer_instructions,
        )

    # --- Persistence, Limits & Sweep Helpers ---

    async def _check_transfer_limits(
        self,
        user_id: UUID,
        usd_amount: Decimal,
        *,
        exclude_transfer_id: UUID | None = None,
    ) -> None:
        """Enforce per-transfer and 24-hour rolling USD outbound limits."""
        if self._settings.max_transfer_usd > 0 and usd_amount > self._settings.max_transfer_usd:
            raise TransferLimitError(
                400,
                "transfer_exceeds_per_tx_limit",
                (
                    "Transfer exceeds per-transfer limit of "
                    f"USD {self._settings.max_transfer_usd:.2f}."
                ),
            )

        if self._settings.daily_transfer_limit_usd <= 0:
            return

        since = datetime.now(UTC) - timedelta(hours=24)
        rows = await list_user_active_outbound_amounts_since(
            user_id,
            since,
            excluded_statuses=_EXCLUDED_LIMIT_STATUSES,
            exclude_transfer_id=exclude_transfer_id,
        )
        used_usd = Decimal(0)
        for amount, currency, usd_eq in rows:
            if usd_eq is not None:
                used_usd += usd_eq
            elif currency.upper() in _USD_EQUIVALENT_CURRENCIES:
                used_usd += amount
            elif amount > 0:
                used_usd += await compute_usd_amount(amount, currency, self._due)

        if used_usd + usd_amount > self._settings.daily_transfer_limit_usd:
            raise TransferLimitError(
                429,
                "daily_transfer_limit_exceeded",
                (
                    "24h outbound limit of "
                    f"USD {self._settings.daily_transfer_limit_usd:.2f} exceeded."
                ),
            )

    async def _precheck_and_resolve_quote_usd(
        self,
        user_id: UUID,
        quote_token: str,
    ) -> Decimal | None:
        """Decode quote JWT claims and enforce USD limits before creating a transfer."""
        claims = decode_quote_claims(quote_token)
        for leg_key in ("source", "destination"):
            leg = claims.get(leg_key)
            if (
                isinstance(leg, dict)
                and leg.get("currency")
                and parse_amount(leg.get("amount")) > 0
            ):
                usd_amount = await compute_usd_amount(leg["amount"], leg["currency"], self._due)
                await self._check_transfer_limits(user_id, usd_amount)
                return usd_amount
        return None

    async def upsert_transfer(
        self,
        user_id: UUID,
        transfer: dict[str, Any],
        *,
        direction: str,
        wallet_id: UUID | None = None,
        recipient_id: UUID | None = None,
        external_id: str | None = None,
        usd_equivalent: Decimal | str | None = None,
        category: str | None = None,
        source_updated_at: datetime | None = None,
    ) -> Transfer:
        """Upsert a Due transfer record into PostgreSQL without overwriting unset metadata."""
        due_transfer_id = str(require_field(transfer, "id", context="transfer"))
        raw_src = transfer.get("source")
        raw_dst = transfer.get("destination")
        src = raw_src if isinstance(raw_src, dict) else {}
        dst = raw_dst if isinstance(raw_dst, dict) else {}

        currency, amount = self._pick_transfer_amount(src, dst)
        rail_raw = src.get("rail") or dst.get("rail")
        resolved_external_id = external_id or (
            str(transfer["externalId"]) if transfer.get("externalId") else None
        )
        resolved_usd = parse_amount(usd_equivalent) if usd_equivalent is not None else None

        return await save_transfer(
            user_id=user_id,
            due_transfer_id=due_transfer_id,
            direction=direction,
            amount=amount,
            currency=currency,
            status=str(transfer.get("status") or TransferStatus.AWAITING_FUNDS),
            fee=get_transfer_fee(src, dst, "fee"),
            app_fee=get_transfer_fee(src, dst, "applicationFee"),
            description=str(src.get("memo") or dst.get("memo") or rail_raw or ""),
            counterparty=str(dst.get("label") or ""),
            rail=str(rail_raw) if rail_raw is not None else None,
            source_currency=str(src["currency"]) if src.get("currency") else None,
            destination_currency=str(dst["currency"]) if dst.get("currency") else None,
            fx_rate=self._parse_optional_fx_rate(transfer.get("fxRate")),
            expires_at=parse_iso_datetime(transfer.get("expiresAt")),
            wallet_id=wallet_id,
            recipient_id=recipient_id,
            external_id=resolved_external_id,
            usd_equivalent=resolved_usd,
            category=category,
            source_updated_at=source_updated_at,
        )

    async def upsert_webhook_transfer(
        self,
        user_id: UUID,
        transfer: dict[str, Any],
        *,
        source_updated_at: datetime | None = None,
    ) -> Transfer:
        """Upsert a transfer from a Due webhook, preserving LIMIT_REJECTED and VA sweeps."""
        due_id = str(require_field(transfer, "id", context="webhook transfer"))
        if transfer.get("status") == TransferStatus.AWAITING_FUNDS and (
            await is_transfer_limit_rejected(user_id, due_id)
        ):
            transfer = {**transfer, "status": TransferStatus.LIMIT_REJECTED}

        raw_src = transfer.get("source")
        raw_dst = transfer.get("destination")
        src: dict[str, Any] = raw_src if isinstance(raw_src, dict) else {}
        dst: dict[str, Any] = raw_dst if isinstance(raw_dst, dict) else {}
        va_id = src.get("virtualAccountId") or dst.get("virtualAccountId")
        direction = TransferDirection.IN if va_id else TransferDirection.OUT
        wallet_id: UUID | None = None
        category = ""
        if va_id:
            sweep_info = await get_va_wallet_sweep_info(user_id, str(va_id))
            if sweep_info is not None:
                wallet_id, wallet_kind = sweep_info
                category = "external_sweep" if wallet_kind == WalletKind.EXTERNAL else ""

        usd_equivalent: Decimal | None = None
        status = str(transfer.get("status") or TransferStatus.AWAITING_FUNDS)
        if direction == TransferDirection.OUT and status not in _EXCLUDED_LIMIT_STATUSES:
            currency, amount = self._pick_transfer_amount(src, dst)
            if currency in _USD_EQUIVALENT_CURRENCIES and amount > 0:
                usd_equivalent = amount
            elif amount > 0:
                try:
                    usd_equivalent = await self._resolve_transfer_usd(transfer)
                except (AppError, httpx.HTTPError) as exc:
                    logger.warning(
                        "Could not compute USD equivalent for webhook transfer %s: %s",
                        due_id,
                        exc,
                    )

        return await self.upsert_transfer(
            user_id,
            transfer,
            direction=direction,
            wallet_id=wallet_id,
            usd_equivalent=usd_equivalent,
            category=category or None,
            source_updated_at=source_updated_at,
        )

    # --- Due API, Pricing & Funding Helpers ---

    async def _request_transfer_pricing(
        self,
        user: CurrentUser,
        payload: TransferQuoteRequest,
        *,
        is_quote: bool,
        require_verified: bool,
    ) -> JsonValue:
        if require_verified:
            profile, due_account_id = await require_verified_user(user, due=self._due)
        else:
            profile, due_account_id = await require_due_account(user)
        body = build_quote_body(payload, self._settings, fee_bps=profile.app_fee_bps)
        if is_quote:
            return await self._due.transfers.quote(due_account_id, body)
        return await self._due.transfers.estimate(due_account_id, body)

    async def _create_due_transfer(
        self,
        due_account_id: str,
        body: dict[str, Any],
        external_id: str,
    ) -> dict[str, Any]:
        """Create a transfer on Due, recovering an existing one on duplicate externalId."""

        async def _recover() -> dict[str, Any] | None:
            items = await self._due.transfers.list(due_account_id, external_id=external_id)
            return next((t for t in items if t.get("externalId") == external_id), None)

        return await self._due.transfers.create_or_recover(
            due_account_id,
            body,
            recover=_recover,
        )

    async def _fund_transfer(
        self,
        *,
        due_account_id: str,
        transfer: dict[str, Any],
        tx_row: Transfer,
        wallet: Wallet | None,
    ) -> tuple[Transfer, ExecutionMode, dict[str, Any] | None]:
        """Execute wallet-specific funding (external address or fiat instructions)."""
        due_tf_id = str(transfer["id"])

        if wallet is not None and wallet.kind == WalletKind.EXTERNAL:
            funding_address = await self._due.transfers.create_funding_address(
                due_account_id, due_tf_id
            )
            funding_dict = funding_address if isinstance(funding_address, dict) else None
            return tx_row, ExecutionMode.FUNDING_ADDRESS, funding_dict

        return tx_row, ExecutionMode.FIAT_INSTRUCTIONS, None

    async def _resolve_transfer_usd(self, due_transfer: dict[str, Any]) -> Decimal | None:
        """Resolve USD equivalent from a Due transfer's source or destination leg."""
        for leg_key in ("source", "destination"):
            leg = due_transfer.get(leg_key)
            if isinstance(leg, dict) and leg.get("amount") and leg.get("currency"):
                return await compute_usd_amount(leg["amount"], leg["currency"], self._due)
        return None

    async def _enforce_funding_limits(
        self,
        *,
        user_id: UUID,
        row: Transfer,
        due_account_id: str,
    ) -> dict[str, Any] | None:
        """Enforce transfer limits before funding or replaying limit-rejected transfers."""
        limits_enabled = (
            self._settings.max_transfer_usd > 0 or self._settings.daily_transfer_limit_usd > 0
        )
        fetched_transfer: dict[str, Any] | None = None
        usd_amount = row.usd_equivalent
        if usd_amount is None and limits_enabled and row.due_transfer_id:
            fetched = await self._due.transfers.get_raw(due_account_id, row.due_transfer_id)
            if isinstance(fetched, dict):
                fetched_transfer = fetched
                usd_amount = await self._resolve_transfer_usd(fetched)

        if usd_amount is not None:
            await self._check_transfer_limits(
                user_id,
                usd_amount,
                exclude_transfer_id=row.id,
            )
        if row.status == TransferStatus.LIMIT_REJECTED:
            raise TransferLimitError(
                429,
                "daily_transfer_limit_exceeded",
                "Transfer was previously rejected for exceeding transfer limits.",
            )
        return fetched_transfer

    async def _replay_existing_transfer(
        self,
        *,
        user_id: UUID,
        due_account_id: str,
        existing_tx: Transfer,
        wallet: Wallet | None,
        fallback_recipient_id: UUID,
        external_id: str,
    ) -> TransferExecutionResponse:
        """Re-enforce limits and retry funding if still awaiting_funds, else return replay."""
        if existing_tx.status == TransferStatus.LIMIT_REJECTED:
            await self._enforce_funding_limits(
                user_id=user_id,
                row=existing_tx,
                due_account_id=due_account_id,
            )
        if existing_tx.status != TransferStatus.AWAITING_FUNDS:
            return self._transfer_response(existing_tx, ExecutionMode.IDEMPOTENT_REPLAY)

        can_retry_funding = (
            wallet is not None
            and wallet.kind == WalletKind.EXTERNAL
            and bool(existing_tx.due_transfer_id)
        )
        if not can_retry_funding:
            if existing_tx.usd_equivalent is not None:
                await self._check_transfer_limits(
                    user_id,
                    existing_tx.usd_equivalent,
                    exclude_transfer_id=existing_tx.id,
                )
            return self._transfer_response(existing_tx, ExecutionMode.IDEMPOTENT_REPLAY)

        due_transfer = await self._due.transfers.get(due_account_id, existing_tx.due_transfer_id)
        if due_transfer.get("status") != TransferStatus.AWAITING_FUNDS:
            tx_row = await self.upsert_transfer(
                user_id,
                due_transfer,
                direction=existing_tx.direction or TransferDirection.OUT,
                wallet_id=existing_tx.wallet_id,
                recipient_id=existing_tx.recipient_id or fallback_recipient_id,
                external_id=external_id,
            )
            return self._transfer_response(tx_row, ExecutionMode.IDEMPOTENT_REPLAY)

        usd_amount = existing_tx.usd_equivalent
        if usd_amount is None:
            usd_amount = await self._resolve_transfer_usd(due_transfer)
        if usd_amount is not None:
            await self._check_transfer_limits(
                user_id,
                usd_amount,
                exclude_transfer_id=existing_tx.id,
            )

        funding_wallet = (
            await self._wallets.get_owned_wallet(user_id, existing_tx.wallet_id)
            if existing_tx.wallet_id is not None
            else wallet
        )
        tx_row, execution_mode, funding_address = await self._fund_transfer(
            due_account_id=due_account_id,
            transfer=due_transfer,
            tx_row=existing_tx,
            wallet=funding_wallet,
        )
        return self._transfer_response(
            tx_row,
            execution_mode,
            funding_address=funding_address,
            transfer_instructions=cast(JsonValue, due_transfer.get("transferInstructions")),
        )

    async def _create_and_persist_transfer(
        self,
        *,
        user_id: UUID,
        payload: CreateTransferRequest,
        due_account_id: str,
        wallet: Wallet | None,
        recipient: Recipient,
    ) -> TransferExecutionResponse:
        """Validate USD limits, create transfer on Due, persist locally, and fund it."""
        usd_amount = await self._precheck_and_resolve_quote_usd(user_id, payload.quote_token)

        body: dict[str, Any] = {
            "quote": payload.quote_token,
            "recipient": recipient.due_recipient_id,
            "externalId": payload.external_id,
        }
        if wallet is not None and wallet.due_wallet_id:
            body["sender"] = wallet.due_wallet_id
        if payload.memo:
            body["memo"] = payload.memo
        if payload.purpose_code:
            body["purposeCode"] = payload.purpose_code

        transfer = await self._create_due_transfer(due_account_id, body, payload.external_id)
        require_field(transfer, "id", context="create transfer")

        was_prechecked = usd_amount is not None
        if not was_prechecked:
            usd_amount = await self._resolve_transfer_usd(transfer)

        # Persist immediately so limit or funding failures never orphan the transfer.
        tx_row = await self.upsert_transfer(
            user_id,
            transfer,
            direction=TransferDirection.OUT,
            wallet_id=wallet.id if wallet is not None else None,
            recipient_id=recipient.id,
            external_id=payload.external_id,
            usd_equivalent=usd_amount,
        )

        if not was_prechecked and usd_amount is not None:
            try:
                await self._check_transfer_limits(
                    user_id,
                    usd_amount,
                    exclude_transfer_id=tx_row.id,
                )
            except TransferLimitError:
                await self.upsert_transfer(
                    user_id,
                    {**transfer, "status": TransferStatus.LIMIT_REJECTED},
                    direction=TransferDirection.OUT,
                    wallet_id=wallet.id if wallet is not None else None,
                    recipient_id=recipient.id,
                    external_id=payload.external_id,
                    usd_equivalent=usd_amount,
                )
                raise

        tx_row, execution_mode, funding_address = await self._fund_transfer(
            due_account_id=due_account_id,
            transfer=transfer,
            tx_row=tx_row,
            wallet=wallet,
        )
        return self._transfer_response(
            tx_row,
            execution_mode,
            funding_address=funding_address,
            transfer_instructions=cast(JsonValue, transfer.get("transferInstructions")),
        )

    # --- Public Transfer Service ---

    async def estimate_transfer(
        self,
        user: CurrentUser,
        payload: TransferQuoteRequest,
    ) -> JsonValue:
        """Request an indicative transfer cost estimate from Due."""
        return await self._request_transfer_pricing(
            user,
            payload,
            is_quote=False,
            require_verified=False,
        )

    async def quote_transfer(
        self,
        user: CurrentUser,
        payload: TransferQuoteRequest,
    ) -> JsonValue:
        """Request a short-lived executable transfer quote token from Due."""
        return await self._request_transfer_pricing(
            user,
            payload,
            is_quote=True,
            require_verified=True,
        )

    async def create_transfer(
        self,
        user: CurrentUser,
        payload: CreateTransferRequest,
    ) -> TransferExecutionResponse:
        """Create and fund an outbound transfer idempotently using external_id."""
        _, due_account_id = await require_verified_user(user, due=self._due)

        wallet = (
            await self._wallets.get_owned_wallet(user.id, payload.source_wallet_id)
            if payload.source_wallet_id is not None
            else None
        )

        async with _get_user_transfer_lock(user.id):
            existing_tx = await get_user_transfer_by_external_id(user.id, payload.external_id)
            if existing_tx is not None:
                return await self._replay_existing_transfer(
                    user_id=user.id,
                    due_account_id=due_account_id,
                    existing_tx=existing_tx,
                    wallet=wallet,
                    fallback_recipient_id=payload.recipient_id,
                    external_id=payload.external_id,
                )

            recipient = await get_user_recipient(user.id, payload.recipient_id, active_only=True)
            if recipient is None:
                raise NotFoundError("recipient_not_found", "Recipient not found or inactive.")

            return await self._create_and_persist_transfer(
                user_id=user.id,
                payload=payload,
                due_account_id=due_account_id,
                wallet=wallet,
                recipient=recipient,
            )

    async def list_transfers(
        self,
        user: CurrentUser,
        *,
        limit: int = 200,
        offset: int = 0,
        direction: TransferDirection | None = None,
        status: str | None = None,
    ) -> list[TransferResponse]:
        """List stored transfers for the user from PostgreSQL with optional filters."""
        await require_due_account(user)
        rows = await list_user_transfers(
            user.id,
            limit=limit,
            offset=offset,
            direction=direction.value if direction is not None else None,
            status=status.strip() if status and status.strip() else None,
        )
        return [TransferResponse.model_validate(r) for r in rows]

    async def get_transfer(
        self,
        user: CurrentUser,
        transfer_id: UUID,
    ) -> TransferResponse:
        """Fetch a single stored transfer by ID from PostgreSQL."""
        await require_due_account(user)
        row = await get_user_transfer(user.id, transfer_id)
        if row is None:
            raise NotFoundError("transfer_not_found", "Transfer not found.")
        return TransferResponse.model_validate(row)

    async def create_funding_address(
        self,
        user: CurrentUser,
        transfer_id: UUID,
    ) -> JsonValue:
        """Fetch a one-time funding address for an external-wallet transfer."""
        _, due_account_id = await require_due_account(user)
        row = await get_user_transfer(user.id, transfer_id)
        if row is None:
            raise NotFoundError("transfer_not_found", "Transfer not found.")
        if not row.due_transfer_id:
            raise ConflictError("missing_due_transfer_id", "Transfer has no Due ID.")

        transfer = await self._enforce_funding_limits(
            user_id=user.id,
            row=row,
            due_account_id=due_account_id,
        )
        funding = await self._due.transfers.create_funding_address(
            due_account_id, row.due_transfer_id
        )
        if transfer is None:
            fetched = await self._due.transfers.get_raw(due_account_id, row.due_transfer_id)
            transfer = fetched if isinstance(fetched, dict) else None
        if isinstance(funding, dict) and transfer is not None:
            raw_src = transfer.get("source")
            raw_dst = transfer.get("destination")
            src: dict[str, Any] = raw_src if isinstance(raw_src, dict) else {}
            dst: dict[str, Any] = raw_dst if isinstance(raw_dst, dict) else {}
            return {
                **funding,
                "source_amount": src.get("amount"),
                "destination_amount": dst.get("amount"),
            }
        return funding

    async def list_transfer_information_requests(
        self,
        user: CurrentUser,
        transfer_id: UUID,
    ) -> TransferInformationRequestsResponse:
        """Fetch compliance information requests (RFIs) attached to a specific transfer."""
        _, due_account_id = await require_due_account(user)
        row = await get_user_transfer(user.id, transfer_id)
        if row is None:
            raise NotFoundError("transfer_not_found", "Transfer not found.")
        if not row.due_transfer_id or row.due_transfer_id.startswith("txn_"):
            return TransferInformationRequestsResponse(information_requests=[])

        raw = await self._due.transfers.list_rfis(due_account_id, row.due_transfer_id)
        items: list[TransferInformationRequestItem] = []
        for rfi in extract_items(raw):
            await self._compliance.upsert_rfi(user.id, rfi)
            raw_sub = rfi.get("submission")
            sub: dict[str, Any] = raw_sub if isinstance(raw_sub, dict) else {}
            raw_sub_id = rfi.get("submissionId") or sub.get("id")
            raw_reason = rfi.get("reason") or rfi.get("description")
            raw_sub_status = sub.get("status")
            items.append(
                TransferInformationRequestItem(
                    id=str(rfi["id"]) if rfi.get("id") is not None else None,
                    kind=str(rfi.get("kind") or ComplianceTaskKind.DUE_DILIGENCE),
                    status=str(rfi.get("status") or RfiStatus.REQUESTED),
                    reason=str(raw_reason) if raw_reason is not None else None,
                    preset_code=str(rfi["presetCode"])
                    if rfi.get("presetCode") is not None
                    else None,
                    submission_id=str(raw_sub_id) if raw_sub_id is not None else None,
                    submission_status=str(raw_sub_status) if raw_sub_status is not None else None,
                    created_at=str(rfi["createdAt"]) if rfi.get("createdAt") is not None else None,
                )
            )
        return TransferInformationRequestsResponse(information_requests=items)


def get_transfer_service() -> TransferService:
    """FastAPI dependency provider for TransferService."""
    return TransferService()
