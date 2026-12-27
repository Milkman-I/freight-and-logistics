from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, cast
from uuid import UUID

from app.clients.due import DueClient, extract_items, get_due_client, require_field
from app.clients.vault import VaultClient
from app.config import Settings, get_settings
from app.core.auth import require_due_account, require_verified_user
from app.core.due_errors import DueErrorCode
from app.core.enums import ExecutionMode, TransferDirection, WalletKind
from app.core.errors import ConflictError, DueUpstreamError, NotFoundError, TransferLimitError
from app.db.models import Recipient, Transfer, Wallet
from app.db.recipients import get_user_recipient
from app.db.transfers import (
    get_user_transfer,
    get_user_transfer_by_external_id,
    list_user_limit_rejected_due_ids,
    list_user_outbound_transfers_since,
    list_user_transfers,
    save_transfer,
)
from app.db.virtual_accounts import list_user_virtual_accounts
from app.db.wallets import list_user_wallets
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
    get_user_fee,
)
from app.services.wallets import WalletService
from app.utils.datetime import parse_iso_datetime
from app.utils.money import get_transfer_fee, parse_amount

_EXCLUDED_LIMIT_STATUSES: frozenset[str] = frozenset(
    {"failed", "canceled", "expired", "refund_processed", "limit_rejected"}
)


class TransferService:
    """Transfer pricing, USD rolling limits, idempotent execution, funding, and sync."""

    def __init__(
        self,
        due: DueClient | None = None,
        vault_client: VaultClient | None = None,
        settings: Settings | None = None,
        compliance: ComplianceService | None = None,
        wallets: WalletService | None = None,
    ) -> None:
        self._due = due or get_due_client()
        self._settings = settings or get_settings()
        self._vault = vault_client or VaultClient(due=self._due, settings=self._settings)
        self._compliance = compliance or ComplianceService(due=self._due, settings=self._settings)
        self._wallets = wallets or WalletService(
            due=self._due, vault_client=self._vault, settings=self._settings
        )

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
        rows = await list_user_outbound_transfers_since(
            user_id,
            since,
            exclude_transfer_id=exclude_transfer_id,
        )
        used_usd = sum(
            (
                r.usd_equivalent
                for r in rows
                if r.status not in _EXCLUDED_LIMIT_STATUSES and r.usd_equivalent is not None
            ),
            Decimal(0),
        )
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

    async def _load_va_sweep_map(self, user_id: UUID) -> dict[str, tuple[UUID, str]]:
        """Build a lookup of due_va_id -> (wallet_id, category) for user inbound sweeps."""
        vas = await list_user_virtual_accounts(user_id)
        wallets = await list_user_wallets(user_id)
        wallet_kinds = {w.id: w.kind for w in wallets}
        sweep_map: dict[str, tuple[UUID, str]] = {}
        for va in vas:
            if not va.due_va_id or va.wallet_id is None:
                continue
            category = (
                "external_sweep" if wallet_kinds.get(va.wallet_id) == WalletKind.EXTERNAL else ""
            )
            sweep_map[va.due_va_id] = (va.wallet_id, category)
        return sweep_map

    async def _upsert_transfer(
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
            status=str(transfer.get("status") or "awaiting_funds"),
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
        )

    # --- Due API, Pricing & Funding Helpers ---

    async def _request_transfer_pricing(
        self,
        user: CurrentUser,
        payload: TransferQuoteRequest,
        endpoint: str,
        *,
        require_verified: bool,
    ) -> JsonValue:
        if require_verified:
            _, due_account_id = await require_verified_user(user, due=self._due)
        else:
            _, due_account_id = await require_due_account(user)
        fee_bps, fee_amount = await get_user_fee(user.id, self._settings)
        body = build_quote_body(payload, self._settings, fee_bps=fee_bps, fee_amount=fee_amount)
        return cast(
            JsonValue,
            await self._due.post(endpoint, account_id=due_account_id, json_body=body),
        )

    async def _create_due_transfer(
        self,
        due_account_id: str,
        body: dict[str, Any],
        external_id: str,
    ) -> dict[str, Any]:
        """Create a transfer on Due, recovering an existing one on duplicate externalId."""

        async def _recover() -> dict[str, Any] | None:
            items = extract_items(
                await self._due.get(
                    "/v1/transfers",
                    params={"externalId": external_id},
                    account_id=due_account_id,
                )
            )
            return next((t for t in items if t.get("externalId") == external_id), None)

        return await self._due.post_or_recover(
            "/v1/transfers",
            json_body=body,
            conflict_codes=(DueErrorCode.TRANSFER_EXTERNAL_ID_EXISTS,),
            recover=_recover,
            account_id=due_account_id,
        )

    async def _sign_and_submit_vault(
        self,
        due_account_id: str,
        due_tf_id: str,
        key_id: str,
    ) -> str | None:
        """Fetch transfer_intent, sign all signables with the MPC vault key, and submit."""
        intent = await self._due.post(
            f"/v1/transfers/{due_tf_id}/transfer_intent",
            account_id=due_account_id,
            json_body={},
        )
        if not isinstance(intent, dict):
            raise DueUpstreamError(
                502,
                "due_malformed_response",
                "Due API returned a malformed transfer intent response.",
            )
        signables = intent.get("signables")
        if not isinstance(signables, list) or not signables:
            raise DueUpstreamError(
                502,
                "due_malformed_response",
                "Due API transfer intent missing signables.",
            )
        for signable in signables:
            if not isinstance(signable, dict) or not signable.get("hash"):
                raise DueUpstreamError(
                    502,
                    "due_malformed_response",
                    "Due API transfer intent signable missing hash.",
                )
            signable["signature"] = await self._vault.sign_hash(
                vault_key_id=key_id,
                hash_hex=str(signable["hash"]),
            )
        submitted = await self._due.post(
            "/v1/transfer_intents/submit", account_id=due_account_id, json_body=intent
        )
        if isinstance(submitted, dict) and submitted.get("status"):
            return str(submitted["status"])
        return None

    async def _fund_transfer(
        self,
        *,
        user_id: UUID,
        due_account_id: str,
        transfer: dict[str, Any],
        tx_row: Transfer,
        wallet: Wallet | None,
        recipient_id: UUID,
        external_id: str,
        usd_amount: Decimal | None,
    ) -> tuple[Transfer, ExecutionMode, dict[str, Any] | None]:
        """Execute wallet-specific funding (MPC vault intent, external address, or fiat)."""
        due_tf_id = str(transfer["id"])

        if wallet is not None and wallet.kind == WalletKind.DUE_VAULT:
            if not wallet.due_vault_key_id:
                raise ConflictError("vault_key_missing", "Vault key ID missing for source wallet.")
            new_status = await self._sign_and_submit_vault(
                due_account_id, due_tf_id, wallet.due_vault_key_id
            )
            if new_status:
                transfer["status"] = new_status
                tx_row = await self._upsert_transfer(
                    user_id,
                    transfer,
                    direction=TransferDirection.OUT,
                    wallet_id=wallet.id,
                    recipient_id=recipient_id,
                    external_id=external_id,
                    usd_equivalent=usd_amount,
                )
            return tx_row, ExecutionMode.VAULT_SUBMITTED, None

        if wallet is not None and wallet.kind == WalletKind.EXTERNAL:
            funding_address = await self._due.post(
                f"/v1/transfers/{due_tf_id}/funding_address",
                account_id=due_account_id,
                json_body={},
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
            fetched = await self._due.get(
                f"/v1/transfers/{row.due_transfer_id}",
                account_id=due_account_id,
            )
            if isinstance(fetched, dict):
                fetched_transfer = fetched
                usd_amount = await self._resolve_transfer_usd(fetched)

        if usd_amount is not None:
            await self._check_transfer_limits(
                user_id,
                usd_amount,
                exclude_transfer_id=row.id,
            )
        if row.status == "limit_rejected":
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
        if existing_tx.status == "limit_rejected":
            await self._enforce_funding_limits(
                user_id=user_id,
                row=existing_tx,
                due_account_id=due_account_id,
            )
        if existing_tx.status != "awaiting_funds":
            return self._transfer_response(existing_tx, ExecutionMode.IDEMPOTENT_REPLAY)

        can_retry_funding = (
            wallet is not None
            and wallet.kind in {WalletKind.DUE_VAULT, WalletKind.EXTERNAL}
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

        due_transfer = await self._due.get(
            f"/v1/transfers/{existing_tx.due_transfer_id}", account_id=due_account_id
        )
        if not isinstance(due_transfer, dict):
            raise DueUpstreamError(
                502,
                "due_malformed_response",
                "Due API returned a malformed transfer payload.",
            )
        if due_transfer.get("status") != "awaiting_funds":
            tx_row = await self._upsert_transfer(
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
            user_id=user_id,
            due_account_id=due_account_id,
            transfer=due_transfer,
            tx_row=existing_tx,
            wallet=funding_wallet,
            recipient_id=existing_tx.recipient_id or fallback_recipient_id,
            external_id=external_id,
            usd_amount=usd_amount,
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

        # Persist immediately so failures in limits, signing, or funding never orphan the transfer.
        tx_row = await self._upsert_transfer(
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
                await self._upsert_transfer(
                    user_id,
                    {**transfer, "status": "limit_rejected"},
                    direction=TransferDirection.OUT,
                    wallet_id=wallet.id if wallet is not None else None,
                    recipient_id=recipient.id,
                    external_id=payload.external_id,
                    usd_equivalent=usd_amount,
                )
                raise

        tx_row, execution_mode, funding_address = await self._fund_transfer(
            user_id=user_id,
            due_account_id=due_account_id,
            transfer=transfer,
            tx_row=tx_row,
            wallet=wallet,
            recipient_id=recipient.id,
            external_id=payload.external_id,
            usd_amount=usd_amount,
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
            "/v1/transfers/estimate",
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
            "/v1/transfers/quote",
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
        if (
            wallet is not None
            and wallet.kind == WalletKind.DUE_VAULT
            and not wallet.due_vault_key_id
        ):
            raise ConflictError("vault_key_missing", "Vault key ID missing for source wallet.")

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
        sync: bool = False,
    ) -> list[TransferResponse]:
        """List transfers for the user, optionally syncing latest states from Due."""
        _, due_account_id = await require_due_account(user)

        if sync:
            rejected_due_ids = await list_user_limit_rejected_due_ids(user.id)
            sweep_map: dict[str, tuple[UUID, str]] | None = None
            for transfer in await self._due.paginate_items(
                "/v1/transfers", account_id=due_account_id
            ):
                due_id = transfer.get("id")
                if not due_id:
                    continue
                if str(due_id) in rejected_due_ids and transfer.get("status") == "awaiting_funds":
                    transfer = {**transfer, "status": "limit_rejected"}
                raw_src = transfer.get("source")
                raw_dst = transfer.get("destination")
                src: dict[str, Any] = raw_src if isinstance(raw_src, dict) else {}
                dst: dict[str, Any] = raw_dst if isinstance(raw_dst, dict) else {}
                va_id = src.get("virtualAccountId") or dst.get("virtualAccountId")
                direction = TransferDirection.IN if va_id else TransferDirection.OUT
                wallet_id: UUID | None = None
                category = ""
                if va_id:
                    if sweep_map is None:
                        sweep_map = await self._load_va_sweep_map(user.id)
                    wallet_id, category = sweep_map.get(str(va_id), (None, ""))
                await self._upsert_transfer(
                    user.id,
                    transfer,
                    direction=direction,
                    wallet_id=wallet_id,
                    category=category or None,
                )

        rows = await list_user_transfers(user.id)
        return [TransferResponse.model_validate(r) for r in rows]

    async def get_transfer(
        self,
        user: CurrentUser,
        transfer_id: UUID,
        *,
        sync: bool = False,
    ) -> TransferResponse:
        """Fetch a single transfer by ID, optionally refreshing from Due."""
        _, due_account_id = await require_due_account(user)
        row = await get_user_transfer(user.id, transfer_id)
        if row is None:
            raise NotFoundError("transfer_not_found", "Transfer not found.")
        if sync and row.due_transfer_id and not row.due_transfer_id.startswith("txn_"):
            transfer = await self._due.get(
                f"/v1/transfers/{row.due_transfer_id}", account_id=due_account_id
            )
            if not isinstance(transfer, dict):
                raise DueUpstreamError(
                    502,
                    "due_malformed_response",
                    "Due API returned a malformed transfer payload.",
                )
            if row.status == "limit_rejected" and transfer.get("status") == "awaiting_funds":
                transfer = {**transfer, "status": "limit_rejected"}
            row = await self._upsert_transfer(
                user.id,
                transfer,
                direction=row.direction,
            )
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
        funding = await self._due.post(
            f"/v1/transfers/{row.due_transfer_id}/funding_address",
            account_id=due_account_id,
            json_body={},
        )
        if transfer is None:
            fetched = await self._due.get(
                f"/v1/transfers/{row.due_transfer_id}",
                account_id=due_account_id,
            )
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
        return cast(JsonValue, funding)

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

        raw = await self._due.get(
            f"/v1/transfers/{row.due_transfer_id}/information_requests",
            account_id=due_account_id,
        )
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
                    kind=str(rfi.get("kind") or "due_diligence"),
                    status=str(rfi.get("status") or "requested"),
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
