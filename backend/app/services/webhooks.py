import json
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any
from uuid import UUID

import httpx

from app.config import Settings, get_settings
from app.core.auth import map_due_kyc_status
from app.core.enums import EndorsementStatus, TosStatus, TransferDirection, UserStatus
from app.core.errors import (
    AppError,
    AuthenticationError,
    DueUpstreamError,
    InvalidInputError,
    ServiceUnavailableError,
)
from app.core.security import verify_due_webhook_signature
from app.db.compliance import save_endorsement
from app.db.profiles import get_profile, get_profile_by_due_account, update_profile
from app.db.webhooks import get_webhook_event, save_webhook_event
from app.services.compliance import ComplianceService
from app.services.transfers import TransferService
from app.services.virtual_accounts import VirtualAccountService
from app.utils.datetime import is_older_event, parse_iso_datetime

logger = logging.getLogger(__name__)

_EventHandler = Callable[[dict[str, Any], datetime | None], Awaitable[None]]


class WebhookService:
    """Verify, deduplicate, and process inbound Due Network webhooks."""

    def __init__(
        self,
        settings: Settings | None = None,
        compliance: ComplianceService | None = None,
        virtual_accounts: VirtualAccountService | None = None,
        transfers: TransferService | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._compliance = compliance or ComplianceService(settings=self._settings)
        self._virtual_accounts = virtual_accounts or VirtualAccountService(
            settings=self._settings, compliance=self._compliance
        )
        self._transfers = transfers or TransferService(
            settings=self._settings, compliance=self._compliance
        )
        self._handlers: dict[str, _EventHandler] = {
            "tos.accepted": self._handle_tos_accepted,
            "kyc.status_changed": self._handle_kyc_status_changed,
            "transfers.kyc.submission.created": self._handle_submission_event,
            "transfers.kyc.submission.status_changed": self._handle_submission_event,
            "information_request.updated": self._handle_rfi_updated,
            "endorsement.status_changed": self._handle_endorsement_changed,
            "virtual_account.updated": self._handle_virtual_account_updated,
            "transfer.status_changed": self._handle_transfer_status_changed,
            "transaction.confirmed": self._handle_transaction_confirmed,
        }

    # --- Internal Helpers ---

    @staticmethod
    async def _resolve_user_id(due_account_id: object) -> UUID | None:
        if not due_account_id:
            return None
        profile = await get_profile_by_due_account(str(due_account_id))
        return profile.id if profile is not None else None

    @staticmethod
    def _extract_account_status(data: dict[str, Any]) -> str | None:
        raw = data.get("status")
        if raw == UserStatus.DEACTIVATED:
            return UserStatus.DEACTIVATED.value
        if raw in (UserStatus.ACTIVE, "onboarding"):
            return UserStatus.ACTIVE.value
        return None

    # --- Event Handlers ---

    async def _handle_tos_accepted(
        self, data: dict[str, Any], occurred_at: datetime | None
    ) -> None:
        user_id = await self._resolve_user_id(data.get("id"))
        if user_id is None:
            return
        existing = await get_profile(user_id)
        if existing is not None and is_older_event(occurred_at, existing.last_tos_event_at):
            return
        raw_tos = data.get("tos")
        tos_obj: dict[str, Any] = raw_tos if isinstance(raw_tos, dict) else {}
        updates: dict[str, Any] = {
            "tos_status": TosStatus.ACCEPTED.value
            if tos_obj.get("status") != TosStatus.PENDING
            else TosStatus.PENDING.value,
        }
        accepted_at = parse_iso_datetime(tos_obj.get("acceptedAt"))
        if accepted_at is not None:
            updates["tos_accepted_at"] = accepted_at
        if occurred_at is not None:
            updates["last_tos_event_at"] = occurred_at
        acct_status = self._extract_account_status(data)
        if acct_status is not None:
            updates["status"] = acct_status
        await update_profile(user_id, **updates)

    async def _handle_kyc_status_changed(
        self, data: dict[str, Any], occurred_at: datetime | None
    ) -> None:
        user_id = await self._resolve_user_id(data.get("id"))
        if user_id is None:
            return
        existing = await get_profile(user_id)
        if existing is not None and is_older_event(occurred_at, existing.last_kyc_event_at):
            return
        updates: dict[str, Any] = {}
        raw_kyc_obj = data.get("kyc")
        kyc_obj: dict[str, Any] = raw_kyc_obj if isinstance(raw_kyc_obj, dict) else {}
        raw_kyc = kyc_obj.get("status")
        if raw_kyc:
            updates["kyc_status"] = map_due_kyc_status(str(raw_kyc)).value
        if occurred_at is not None:
            updates["last_kyc_event_at"] = occurred_at
        acct_status = self._extract_account_status(data)
        if acct_status is not None:
            updates["status"] = acct_status
        if updates:
            await update_profile(user_id, **updates)

    async def _handle_submission_event(
        self, data: dict[str, Any], occurred_at: datetime | None
    ) -> None:
        user_id = await self._resolve_user_id(data.get("ownerId"))
        if user_id is not None:
            await self._compliance.upsert_submission(user_id, data, source_updated_at=occurred_at)

    async def _handle_rfi_updated(self, data: dict[str, Any], occurred_at: datetime | None) -> None:
        user_id = await self._resolve_user_id(data.get("ownerId"))
        if user_id is not None and data.get("id"):
            await self._compliance.upsert_rfi(user_id, data, source_updated_at=occurred_at)

    async def _handle_endorsement_changed(
        self, data: dict[str, Any], occurred_at: datetime | None
    ) -> None:
        raw_end = data.get("endorsement")
        endorsement: dict[str, Any] = raw_end if isinstance(raw_end, dict) else data
        code = str(endorsement.get("code") or "")
        raw_status = endorsement.get("status")
        user_id = await self._resolve_user_id(endorsement.get("ownerId") or data.get("ownerId"))
        if not (user_id and code and raw_status):
            return
        valid_statuses = {member.value for member in EndorsementStatus}
        status_str = str(raw_status).strip().lower()
        normalized = (
            status_str if status_str in valid_statuses else EndorsementStatus.REQUESTED.value
        )
        await save_endorsement(
            user_id=user_id,
            code=code,
            status=normalized,
            source_updated_at=occurred_at,
        )

    async def _handle_virtual_account_updated(
        self, data: dict[str, Any], occurred_at: datetime | None
    ) -> None:
        user_id = await self._resolve_user_id(data.get("ownerId"))
        if user_id is not None and data.get("key"):
            await self._virtual_accounts.upsert_virtual_account(
                user_id, data, source_updated_at=occurred_at
            )

    async def _handle_transfer_status_changed(
        self, data: dict[str, Any], occurred_at: datetime | None
    ) -> None:
        user_id = await self._resolve_user_id(data.get("ownerId"))
        if user_id is None or not data.get("id"):
            return
        raw_src = data.get("source")
        raw_dst = data.get("destination")
        src = raw_src if isinstance(raw_src, dict) else {}
        dst = raw_dst if isinstance(raw_dst, dict) else {}
        va_id = src.get("virtualAccountId") or dst.get("virtualAccountId")
        direction = TransferDirection.IN if va_id else TransferDirection.OUT
        await self._transfers.upsert_transfer(
            user_id,
            data,
            direction=direction,
            source_updated_at=occurred_at,
        )

    async def _handle_transaction_confirmed(
        self, data: dict[str, Any], occurred_at: datetime | None
    ) -> None:
        raw_transfer = data.get("transfer")
        if isinstance(raw_transfer, dict):
            await self._handle_transfer_status_changed(raw_transfer, occurred_at)

    # --- Public Webhook API ---

    async def process_due_webhook(
        self,
        raw_body: bytes,
        signature_hex: str,
    ) -> dict[str, Any]:
        """Verify Ed25519 signature, deduplicate event ID, and persist newer Due state."""
        pem = self._settings.due_webhook_public_key_pem
        if not pem.strip():
            raise ServiceUnavailableError(
                "webhook_key_not_configured",
                "Webhook public key is not configured on this server.",
            )

        if not verify_due_webhook_signature(raw_body, signature_hex, pem):
            raise AuthenticationError(
                "invalid_webhook_signature",
                "Invalid X-Webhook-Signature.",
            )

        try:
            event = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise InvalidInputError(
                "invalid_webhook_payload",
                "Invalid webhook JSON payload.",
                status_code=400,
            ) from exc

        if not isinstance(event, dict):
            raise InvalidInputError(
                "invalid_webhook_payload",
                "Webhook payload must be a JSON object.",
                status_code=400,
            )

        raw_event_id = event.get("id")
        event_id = str(raw_event_id) if raw_event_id else None
        event_type = str(event.get("type") or "unknown")
        raw_data = event.get("data")
        data = raw_data if isinstance(raw_data, dict) else {}
        occurred_at = parse_iso_datetime(event.get("occurredAt"))
        attempted_at = parse_iso_datetime(event.get("attemptedAt"))

        if event_id:
            seen = await get_webhook_event(event_id)
            if seen is not None and seen.processed:
                return {"received": True, "duplicate": True}

        error_note: str | None = None
        handler = self._handlers.get(event_type)
        if handler is not None:
            try:
                await handler(data, occurred_at)
            except (AppError, httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
                error_note = str(exc)
                logger.warning("Webhook handler failed for %s (%s): %s", event_type, event_id, exc)

        await save_webhook_event(
            kind=event_type,
            payload=event,
            provider_event_id=event_id,
            occurred_at=occurred_at,
            attempted_at=attempted_at,
            processed=error_note is None,
            processing_error=error_note,
        )

        if error_note is not None:
            raise DueUpstreamError(500, "webhook_processing_failed", error_note)

        return {"received": True}


def get_webhook_service() -> WebhookService:
    """FastAPI dependency provider for WebhookService."""
    return WebhookService()
