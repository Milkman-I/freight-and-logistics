from __future__ import annotations

import logging
from typing import Any

import httpx
import pytest
import respx

from app.db.compliance import (
    get_user_rfi,
    get_user_submission,
    list_user_endorsements,
)
from app.db.profiles import get_profile
from app.db.recipients import list_user_active_recipients, list_user_recipients
from app.db.transfers import list_user_transfers
from app.db.virtual_accounts import list_user_virtual_accounts
from app.db.wallets import list_user_wallets
from app.services.drift_check import DriftCheckService
from tests.conftest import DUE_SANDBOX_URL, TestEnv


def _mock_user_due_state(
    mock: respx.MockRouter,
    due_account_id: str,
    *,
    account: dict[str, Any],
    endorsements: list[dict[str, Any]] | None = None,
    rfis: list[dict[str, Any]] | None = None,
    submissions: list[dict[str, Any]] | None = None,
    wallets: list[dict[str, Any]] | None = None,
    virtual_accounts: list[dict[str, Any]] | None = None,
    recipients: list[dict[str, Any]] | None = None,
    transfers: list[dict[str, Any]] | None = None,
) -> None:
    hdr = {"Due-Account-Id": due_account_id}
    mock.get(f"/v1/accounts/{due_account_id}").mock(return_value=httpx.Response(200, json=account))
    mock.get("/v1/kyc/endorsements", headers__contains=hdr).mock(
        return_value=httpx.Response(200, json={"items": endorsements or []})
    )
    mock.get("/v1/information_requests", headers__contains=hdr).mock(
        return_value=httpx.Response(200, json={"items": rfis or []})
    )
    mock.get("/v1/kyc/submissions", headers__contains=hdr).mock(
        return_value=httpx.Response(200, json={"items": submissions or []})
    )
    mock.get("/v1/wallets", headers__contains=hdr).mock(
        return_value=httpx.Response(200, json={"items": wallets or []})
    )
    mock.get("/v1/virtual_accounts/list", headers__contains=hdr).mock(
        return_value=httpx.Response(200, json={"items": virtual_accounts or []})
    )
    mock.get("/v1/recipients", headers__contains=hdr).mock(
        return_value=httpx.Response(200, json={"items": recipients or []})
    )
    mock.get("/v1/transfers", headers__contains=hdr).mock(
        return_value=httpx.Response(200, json={"items": transfers or []})
    )


async def test_drift_check_detects_and_heals_all_entities_and_logs_summary(
    env: TestEnv,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="app.services.drift_check")

    user = await env.seed_profile(
        email="drift@example.com",
        due_account_id="acct_drift_1",
        kyc_status="not_started",
        tos_status="pending",
    )
    wallet = await env.seed_wallet(
        user.id,
        due_wallet_id="wlt_existing",
        address="0x" + "1" * 40,
        is_primary=True,
    )
    await env.seed_endorsement(user.id, "usd_pr_bank_v1", status="requested")
    await env.seed_rfi(user.id, "rfi_1", status="requested")
    await env.seed_submission(user.id, "sub_1", status="open")
    await env.seed_virtual_account(
        user.id,
        wallet_id=wallet.id,
        due_va_id="va_1",
        due_va_key="va_key_1",
        status="pending",
    )
    await env.seed_recipient(
        user.id,
        due_recipient_id="rcp_deleted",
        label="Old Bank",
        is_active=True,
    )
    await env.seed_transfer(user.id, due_transfer_id="tf_limit_rej", status="limit_rejected")

    with respx.mock(base_url=DUE_SANDBOX_URL, assert_all_called=True) as mock:
        _mock_user_due_state(
            mock,
            "acct_drift_1",
            account={
                "id": "acct_drift_1",
                "status": "active",
                "kyc": {"status": "passed"},
                "tos": {"status": "accepted"},
            },
            endorsements=[{"code": "usd_pr_bank_v1", "status": "approved"}],
            rfis=[{"id": "rfi_1", "kind": "due_diligence", "status": "approved"}],
            submissions=[{"id": "sub_1", "status": "completed"}],
            wallets=[
                {"id": "wlt_existing", "address": "evm:0x" + "1" * 40},
                {"id": "wlt_missing", "address": "evm:0x" + "2" * 40},
            ],
            virtual_accounts=[
                {
                    "id": "va_1",
                    "key": "va_key_1",
                    "destination": "wlt_existing",
                    "schemaIn": "bank_us",
                    "currencyIn": "USD",
                    "railOut": "base-sepolia",
                    "currencyOut": "USDC",
                    "isActive": True,
                    "issuedAt": "2026-12-20T00:00:00Z",
                    "details": {
                        "accountName": "Jane Doe",
                        "routingNumber": "110000000",
                        "accountNumber": "123456789",
                        "bankName": "Lead Bank",
                    },
                }
            ],
            recipients=[
                {
                    "id": "rcp_deleted",
                    "name": "Old Bank",
                    "isActive": False,
                    "details": {"schema": "bank_sepa"},
                }
            ],
            transfers=[
                {
                    "id": "tf_limit_rej",
                    "status": "awaiting_funds",
                    "source": {"currency": "USDC", "amount": "100"},
                    "destination": {"currency": "USD", "amount": "100"},
                },
                {
                    "id": "tf_inbound_missed",
                    "status": "completed",
                    "source": {
                        "currency": "USD",
                        "amount": "500.00",
                        "virtualAccountId": "va_1",
                    },
                    "destination": {"currency": "USDC", "amount": "498.00", "rail": "base-sepolia"},
                },
            ],
        )

        svc = DriftCheckService(due=env.due_client, settings=env.settings)
        summary = await svc.run_once(pace_seconds=0)

    assert summary["accounts_checked"] == 1
    assert summary["errors"] == 0
    # 2 profile fields + endorsement + rfi + submission + wallet + va + recipient + inbound transfer
    assert summary["mismatches_healed"] == 9

    prof = await get_profile(user.id)
    assert prof is not None and prof.kyc_status == "approved" and prof.tos_status == "accepted"
    assert (await list_user_endorsements(user.id))[0].status == "approved"
    assert (await get_user_rfi(user.id, "rfi_1")).status == "approved"  # type: ignore[union-attr]
    assert (await get_user_submission(user.id, "sub_1")).status == "completed"  # type: ignore[union-attr]
    assert {w.due_wallet_id for w in await list_user_wallets(user.id)} == {
        "wlt_existing",
        "wlt_missing",
    }
    assert (await list_user_virtual_accounts(user.id))[0].status == "active"
    assert await list_user_active_recipients(user.id) == []
    assert len(await list_user_recipients(user.id)) == 1

    tfs = {t.due_transfer_id: t for t in await list_user_transfers(user.id)}
    assert tfs["tf_limit_rej"].status == "limit_rejected"
    assert tfs["tf_inbound_missed"].direction == "in"
    assert tfs["tf_inbound_missed"].wallet_id == wallet.id
    assert tfs["tf_inbound_missed"].category == "external_sweep"

    assert "Drift healed:" in caplog.text
    assert "Drift check complete: accounts_checked=1 mismatches_healed=9 errors=0" in caplog.text


async def test_drift_check_isolates_per_user_errors_and_reports_zero_when_synced(
    env: TestEnv,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.WARNING, logger="app.services.drift_check")

    await env.seed_profile(
        email="failing@example.com",
        due_account_id="acct_fail",
        kyc_status="approved",
        tos_status="accepted",
    )
    ok_user = await env.seed_profile(
        email="synced@example.com",
        due_account_id="acct_ok",
        kyc_status="approved",
        tos_status="accepted",
    )

    with respx.mock(base_url=DUE_SANDBOX_URL, assert_all_called=True) as mock:
        mock.get("/v1/accounts/acct_fail").mock(
            return_value=httpx.Response(500, json={"message": "upstream boom"})
        )
        _mock_user_due_state(
            mock,
            "acct_ok",
            account={
                "id": "acct_ok",
                "status": "active",
                "kyc": {"status": "passed"},
                "tos": {"status": "accepted"},
            },
        )
        svc = DriftCheckService(due=env.due_client, settings=env.settings)
        summary = await svc.run_once(pace_seconds=0)

    assert summary == {"accounts_checked": 1, "mismatches_healed": 0, "errors": 1}
    prof = await get_profile(ok_user.id)
    assert prof is not None and prof.kyc_status == "approved"
    assert "Drift check failed for user=" in caplog.text
    assert "Drift healed:" not in caplog.text


async def test_drift_check_does_not_overwrite_newer_webhook_state(env: TestEnv) -> None:
    from datetime import UTC, datetime, timedelta
    from decimal import Decimal

    from app.db.transfers import save_transfer

    user = await env.seed_profile(
        email="newer-wh@example.com",
        due_account_id="acct_newer_wh",
        kyc_status="approved",
        tos_status="accepted",
    )
    future_ts = datetime.now(UTC) + timedelta(minutes=10)
    await save_transfer(
        user_id=user.id,
        due_transfer_id="tf_newer_1",
        direction="out",
        amount=Decimal("200"),
        currency="USDC",
        status="completed",
        fee=Decimal("0"),
        app_fee=Decimal("0"),
        source_updated_at=future_ts,
    )

    with respx.mock(base_url=DUE_SANDBOX_URL, assert_all_called=True) as mock:
        _mock_user_due_state(
            mock,
            "acct_newer_wh",
            account={
                "id": "acct_newer_wh",
                "status": "active",
                "kyc": {"status": "passed"},
                "tos": {"status": "accepted"},
            },
            transfers=[
                {
                    "id": "tf_newer_1",
                    "status": "awaiting_funds",
                    "updatedAt": (datetime.now(UTC) - timedelta(minutes=5)).isoformat(),
                    "source": {"currency": "USDC", "amount": "200"},
                    "destination": {"currency": "USD", "amount": "200"},
                }
            ],
        )
        svc = DriftCheckService(due=env.due_client, settings=env.settings)
        summary = await svc.run_once(pace_seconds=0)

    assert summary["mismatches_healed"] == 0
    tfs = {t.due_transfer_id: t for t in await list_user_transfers(user.id)}
    assert tfs["tf_newer_1"].status == "completed"
