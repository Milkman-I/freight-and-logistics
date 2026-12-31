import asyncio
import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import httpx

from app.clients.due import DueClient, get_due_client
from app.config import Settings, get_settings
from app.core.auth import extract_account_updates
from app.core.enums import TransferStatus, WalletKind
from app.core.errors import AppError, InvalidInputError
from app.db.compliance import (
    list_user_endorsements,
    list_user_rfis,
    list_user_submissions,
    save_endorsement,
)
from app.db.models import Profile
from app.db.profiles import (
    list_profiles_with_due_account,
    update_profile,
    update_profile_if_newer,
)
from app.db.recipients import list_user_recipients, save_recipient
from app.db.transfers import list_user_transfers_by_due_ids
from app.db.virtual_accounts import list_user_virtual_accounts
from app.db.wallets import list_user_wallets, save_wallet
from app.services.compliance import SUBMISSION_STATUS_ORDER, ComplianceService
from app.services.transfers import TransferService
from app.services.virtual_accounts import VirtualAccountService
from app.utils.datetime import is_older_event, parse_iso_datetime
from app.utils.validation import normalize_wallet_address

logger = logging.getLogger(__name__)


def _source_ts(item: dict[str, Any], fallback: datetime) -> datetime:
    """Resolve an item's upstream timestamp, falling back to fetch start time."""
    return parse_iso_datetime(item.get("updatedAt") or item.get("createdAt")) or fallback


class DriftCheckService:
    """Periodically compare PostgreSQL rows against Due and auto-heal any drift."""

    def __init__(
        self,
        due: DueClient | None = None,
        settings: Settings | None = None,
        compliance: ComplianceService | None = None,
        virtual_accounts: VirtualAccountService | None = None,
        transfers: TransferService | None = None,
    ) -> None:
        self._due = due or get_due_client()
        self._settings = settings or get_settings()
        self._compliance = compliance or ComplianceService(due=self._due, settings=self._settings)
        self._virtual_accounts = virtual_accounts or VirtualAccountService(
            due=self._due, settings=self._settings, compliance=self._compliance
        )
        self._transfers = transfers or TransferService(
            due=self._due, settings=self._settings, compliance=self._compliance
        )

    # --- Per-Entity Drift Checks ---

    @staticmethod
    def _partition_profile_drift(
        profile: Profile,
        updates: dict[str, Any],
        fetch_started_at: datetime,
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        kyc_updates: dict[str, Any] = {}
        tos_updates: dict[str, Any] = {}
        other_updates: dict[str, Any] = {}

        for field, new_val in updates.items():
            if getattr(profile, field, None) == new_val:
                continue
            if field == "kyc_status":
                if not is_older_event(fetch_started_at, profile.last_kyc_event_at):
                    kyc_updates[field] = new_val
            elif field in {"tos_status", "tos_token", "tos_link", "tos_accepted_at"}:
                if not is_older_event(fetch_started_at, profile.last_tos_event_at):
                    tos_updates[field] = new_val
            else:
                other_updates[field] = new_val
        return kyc_updates, tos_updates, other_updates

    async def _check_profile(self, profile: Profile, due_account_id: str) -> int:
        fetch_started_at = datetime.now(UTC)
        account = await self._due.accounts.get(due_account_id)
        updates = extract_account_updates(account)
        if not updates:
            return 0

        kyc_updates, tos_updates, other_updates = self._partition_profile_drift(
            profile, updates, fetch_started_at
        )
        changed_all = {**kyc_updates, **tos_updates, **other_updates}
        if not changed_all:
            return 0

        for field, new_val in changed_all.items():
            logger.warning(
                "Drift healed: user=%s entity=profile field=%s old=%r new=%r",
                profile.id,
                field,
                getattr(profile, field, None),
                new_val,
            )

        if kyc_updates:
            await update_profile_if_newer(
                profile.id,
                event_field="last_kyc_event_at",
                event_at=fetch_started_at,
                **kyc_updates,
            )
        if tos_updates:
            await update_profile_if_newer(
                profile.id,
                event_field="last_tos_event_at",
                event_at=fetch_started_at,
                **tos_updates,
            )
        if other_updates:
            await update_profile(profile.id, **other_updates)
        return len(changed_all)

    async def _check_endorsements(self, user_id: UUID, due_account_id: str) -> int:
        fetch_started_at = datetime.now(UTC)
        local = {row.code: row for row in await list_user_endorsements(user_id)}
        remote_items = await self._due.kyc.list_endorsements(due_account_id)
        healed = 0
        for item in remote_items:
            code = str(item.get("code") or "").strip()
            if not code:
                continue
            normalized = ComplianceService.normalize_endorsement_status(item.get("status")).value
            existing = local.get(code)
            ts = _source_ts(item, fetch_started_at)
            if existing is not None and is_older_event(ts, existing.source_updated_at):
                continue
            old_status = existing.status if existing is not None else None
            if old_status != normalized:
                logger.warning(
                    "Drift healed: user=%s entity=endorsement code=%s old=%r new=%r",
                    user_id,
                    code,
                    old_status,
                    normalized,
                )
                await save_endorsement(
                    user_id=user_id,
                    code=code,
                    status=normalized,
                    source_updated_at=ts,
                )
                healed += 1
        return healed

    async def _check_rfis(self, user_id: UUID, due_account_id: str) -> int:
        fetch_started_at = datetime.now(UTC)
        local = {row.due_rfi_id: row for row in await list_user_rfis(user_id)}
        remote_items = await self._due.kyc.list_rfis(due_account_id)
        healed = 0
        for rfi in remote_items:
            raw_id = rfi.get("id")
            if not raw_id:
                continue
            rfi_id = str(raw_id)
            remote_status = str(rfi.get("status") or "requested")
            existing = local.get(rfi_id)
            ts = _source_ts(rfi, fetch_started_at)
            if existing is not None and is_older_event(ts, existing.source_updated_at):
                continue
            if existing is None or existing.status != remote_status:
                logger.warning(
                    "Drift healed: user=%s entity=information_request id=%s old=%r new=%r",
                    user_id,
                    rfi_id,
                    existing.status if existing is not None else None,
                    remote_status,
                )
                await self._compliance.upsert_rfi(user_id, rfi, source_updated_at=ts)
                healed += 1
        return healed

    async def _check_submissions(self, user_id: UUID, due_account_id: str) -> int:
        fetch_started_at = datetime.now(UTC)
        local = {row.due_submission_id: row for row in await list_user_submissions(user_id)}
        remote_items = await self._due.kyc.list_submissions(due_account_id)
        healed = 0
        for sub in remote_items:
            raw_id = sub.get("id")
            if not raw_id:
                continue
            sub_id = str(raw_id)
            existing = local.get(sub_id)
            remote_status = ComplianceService.normalize_submission_status(sub.get("status"))
            ts = _source_ts(sub, fetch_started_at)
            if existing is None:
                logger.warning(
                    "Drift healed: user=%s entity=compliance_submission id=%s old=None new=%r",
                    user_id,
                    sub_id,
                    remote_status.value,
                )
                await self._compliance.upsert_submission(user_id, sub, source_updated_at=ts)
                healed += 1
            else:
                if is_older_event(ts, existing.source_updated_at):
                    continue
                current_status = ComplianceService.normalize_submission_status(existing.status)
                if SUBMISSION_STATUS_ORDER[remote_status] > SUBMISSION_STATUS_ORDER[current_status]:
                    logger.warning(
                        "Drift healed: user=%s entity=compliance_submission id=%s old=%r new=%r",
                        user_id,
                        sub_id,
                        current_status.value,
                        remote_status.value,
                    )
                    await self._compliance.upsert_submission(user_id, sub, source_updated_at=ts)
                    healed += 1
        return healed

    async def _check_wallets(self, user_id: UUID, due_account_id: str) -> int:
        existing_rows = await list_user_wallets(user_id)
        known_due_ids = {r.due_wallet_id for r in existing_rows if r.due_wallet_id}
        known_addrs = {r.address.lower() for r in existing_rows if r.address}
        healed = 0

        for item in await self._due.wallets.list(due_account_id):
            raw_id = item.get("id")
            raw_addr = item.get("address")
            if not raw_id or not raw_addr:
                continue
            due_wallet_id = str(raw_id)
            try:
                network_family, bare_addr = normalize_wallet_address(str(raw_addr))
            except InvalidInputError:
                continue
            if due_wallet_id in known_due_ids or bare_addr in known_addrs:
                continue
            logger.warning(
                "Drift healed: user=%s entity=wallet due_wallet_id=%s address=%s "
                "old=None new=linked",
                user_id,
                due_wallet_id,
                bare_addr,
            )
            await save_wallet(
                user_id=user_id,
                kind=WalletKind.EXTERNAL,
                due_wallet_id=due_wallet_id,
                address=bare_addr,
                network_family=network_family,
            )
            known_due_ids.add(due_wallet_id)
            known_addrs.add(bare_addr)
            healed += 1
        return healed

    async def _check_virtual_accounts(self, user_id: UUID, due_account_id: str) -> int:
        fetch_started_at = datetime.now(UTC)
        local = {row.due_va_key: row for row in await list_user_virtual_accounts(user_id)}
        remote_items = await self._due.virtual_accounts.list(due_account_id)
        healed = 0
        for va in remote_items:
            raw_key = va.get("key")
            if not raw_key:
                continue
            va_key = str(raw_key)
            fields = self._virtual_accounts.extract_va_fields(va)
            existing = local.get(va_key)
            ts = _source_ts(va, fetch_started_at)
            if existing is not None and is_older_event(ts, existing.source_updated_at):
                continue
            needs_heal = (
                existing is None
                or existing.status != str(fields["status"])
                or existing.due_va_id != fields["due_va_id"]
                or existing.details != fields["details"]
            )
            if needs_heal:
                logger.warning(
                    "Drift healed: user=%s entity=virtual_account key=%s "
                    "old_status=%r new_status=%r",
                    user_id,
                    va_key,
                    existing.status if existing is not None else None,
                    str(fields["status"]),
                )
                await self._virtual_accounts.upsert_virtual_account(
                    user_id, va, source_updated_at=ts
                )
                healed += 1
        return healed

    async def _check_recipients(self, user_id: UUID, due_account_id: str) -> int:
        local = {row.due_recipient_id: row for row in await list_user_recipients(user_id)}
        remote_items = await self._due.recipients.list(due_account_id, with_deleted=True)
        healed = 0
        for rcp in remote_items:
            raw_id = rcp.get("id")
            if not raw_id:
                continue
            due_rcp_id = str(raw_id)
            raw_details = rcp.get("details")
            details = raw_details if isinstance(raw_details, dict) else {}
            label = str(rcp.get("label") or rcp.get("name") or "")
            schema = str(details.get("schema") or "").strip().lower()
            is_active = bool(rcp.get("isActive", True))
            existing = local.get(due_rcp_id)
            if (
                existing is None
                or existing.is_active != is_active
                or existing.label != label
                or existing.schema != schema
            ):
                logger.warning(
                    "Drift healed: user=%s entity=recipient id=%s old_active=%r new_active=%r",
                    user_id,
                    due_rcp_id,
                    existing.is_active if existing is not None else None,
                    is_active,
                )
                await save_recipient(
                    user_id=user_id,
                    due_recipient_id=due_rcp_id,
                    label=label,
                    schema=schema,
                    is_external=bool(rcp.get("isExternal", True)),
                    is_active=is_active,
                    details=details,
                )
                healed += 1
        return healed

    async def _check_transfers(self, user_id: UUID, due_account_id: str) -> int:
        fetch_started_at = datetime.now(UTC)
        remote_items = await self._due.transfers.list(due_account_id)
        remote_ids = [str(tf["id"]) for tf in remote_items if tf.get("id")]
        local = await list_user_transfers_by_due_ids(user_id, remote_ids)
        healed = 0
        for tf in remote_items:
            raw_id = tf.get("id")
            if not raw_id:
                continue
            due_tf_id = str(raw_id)
            remote_status = str(tf.get("status") or TransferStatus.AWAITING_FUNDS)
            existing = local.get(due_tf_id)
            ts = _source_ts(tf, fetch_started_at)
            if existing is not None and is_older_event(ts, existing.source_updated_at):
                continue
            effective_status = (
                TransferStatus.LIMIT_REJECTED.value
                if existing is not None
                and existing.status == TransferStatus.LIMIT_REJECTED
                and remote_status == TransferStatus.AWAITING_FUNDS
                else remote_status
            )
            if existing is None or existing.status != effective_status:
                logger.warning(
                    "Drift healed: user=%s entity=transfer id=%s old_status=%r new_status=%r",
                    user_id,
                    due_tf_id,
                    existing.status if existing is not None else None,
                    effective_status,
                )
                await self._transfers.upsert_webhook_transfer(user_id, tf, source_updated_at=ts)
                healed += 1
        return healed

    # --- Public Entrypoints ---

    async def check_and_heal_user(self, profile: Profile) -> int:
        """Compare all Due-backed entities for one user and auto-heal any drift."""
        due_account_id = profile.due_account_id
        if not due_account_id:
            return 0
        healed = 0
        healed += await self._check_profile(profile, due_account_id)
        healed += await self._check_endorsements(profile.id, due_account_id)
        healed += await self._check_rfis(profile.id, due_account_id)
        healed += await self._check_submissions(profile.id, due_account_id)
        healed += await self._check_wallets(profile.id, due_account_id)
        healed += await self._check_virtual_accounts(profile.id, due_account_id)
        healed += await self._check_recipients(profile.id, due_account_id)
        healed += await self._check_transfers(profile.id, due_account_id)
        return healed

    async def run_once(
        self,
        *,
        pace_seconds: float | None = None,
        batch_size: int | None = None,
    ) -> dict[str, int]:
        """Scan Due-linked profiles in batches, heal drift, and log a structured summary."""
        eff_pace = (
            pace_seconds if pace_seconds is not None else self._settings.drift_check_pace_seconds
        )
        eff_batch = batch_size if batch_size is not None else self._settings.drift_check_batch_size
        accounts_checked = 0
        mismatches_healed = 0
        errors = 0
        offset = 0
        total_processed = 0

        while True:
            profiles = await list_profiles_with_due_account(limit=eff_batch, offset=offset)
            if not profiles:
                break
            for profile in profiles:
                if total_processed > 0 and eff_pace > 0:
                    await asyncio.sleep(eff_pace)
                total_processed += 1
                try:
                    mismatches_healed += await self.check_and_heal_user(profile)
                    accounts_checked += 1
                except (AppError, httpx.HTTPError) as exc:
                    errors += 1
                    logger.warning(
                        "Drift check failed for user=%s due_account_id=%s: %s",
                        profile.id,
                        profile.due_account_id,
                        exc,
                    )
            if len(profiles) < eff_batch:
                break
            offset += len(profiles)

        logger.info(
            "Drift check complete: accounts_checked=%d mismatches_healed=%d errors=%d",
            accounts_checked,
            mismatches_healed,
            errors,
        )
        return {
            "accounts_checked": accounts_checked,
            "mismatches_healed": mismatches_healed,
            "errors": errors,
        }


async def run_drift_check_loop(interval_seconds: int) -> None:
    """Periodically run DriftCheckService until cancelled."""
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            await DriftCheckService().run_once()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Unexpected error in drift check loop")
