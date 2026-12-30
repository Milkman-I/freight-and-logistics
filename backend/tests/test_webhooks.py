from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from app.db.compliance import (
    get_user_rfi,
    get_user_submission,
    list_user_endorsements,
)
from app.db.profiles import get_profile
from app.db.transfers import list_user_transfers
from app.db.virtual_accounts import list_user_virtual_accounts
from app.db.webhooks import get_webhook_event, save_webhook_event
from tests.conftest import TestEnv


def _make_ed25519_keypair() -> tuple[Ed25519PrivateKey, str]:
    private_key = Ed25519PrivateKey.generate()
    public_pem = (
        private_key.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("utf-8")
    )
    return private_key, public_pem


def _post_signed(
    client: TestClient,
    private_key: Ed25519PrivateKey,
    payload: dict[str, Any],
) -> Any:
    raw = json.dumps(payload).encode("utf-8")
    sig = private_key.sign(raw).hex()
    return client.post(
        "/api/webhooks/due",
        content=raw,
        headers={
            "Content-Type": "application/json",
            "X-Webhook-Signature": sig,
        },
    )


async def test_webhook_signature_validation_and_missing_key(
    env: TestEnv, client: TestClient
) -> None:
    private_key, public_pem = _make_ed25519_keypair()
    payload = {"id": "whe_unconfigured", "type": "bp.kyc.status_changed", "data": {}}

    # Missing server PEM -> 503
    res_503 = _post_signed(client, private_key, payload)
    assert res_503.status_code == 503

    env.patch_settings(due_webhook_public_key_pem=public_pem)

    # Missing or invalid signature -> 401
    res_missing = client.post("/api/webhooks/due", json=payload)
    assert res_missing.status_code == 401

    res_bad = client.post(
        "/api/webhooks/due",
        json=payload,
        headers={"X-Webhook-Signature": "deadbeef"},
    )
    assert res_bad.status_code == 401


async def test_webhook_kyc_and_tos_events_with_newer_wins_guard(
    env: TestEnv, client: TestClient
) -> None:
    private_key, public_pem = _make_ed25519_keypair()
    env.patch_settings(due_webhook_public_key_pem=public_pem)
    user = await env.seed_profile(
        email="kyc-wh@example.com",
        due_account_id="acct_kyc_wh",
        kyc_status="not_started",
        tos_status="pending",
    )

    t1 = "2026-12-01T10:00:00Z"
    t2 = "2026-12-01T10:05:00Z"

    # Newer KYC approval arrives first
    r1 = _post_signed(
        client,
        private_key,
        {
            "id": "whe_kyc_2",
            "type": "bp.kyc.status_changed",
            "data": {"id": "acct_kyc_wh", "kyc": {"status": "passed"}},
            "occurredAt": t2,
            "attemptedAt": t2,
        },
    )
    assert r1.status_code == 200
    assert r1.json() == {"received": True}
    prof = await get_profile(user.id)
    assert prof is not None and prof.kyc_status == "approved"

    # Older KYC manual_review arrives late -> ignored by newer-wins guard
    r2 = _post_signed(
        client,
        private_key,
        {
            "id": "whe_kyc_1",
            "type": "bp.kyc.status_changed",
            "data": {"id": "acct_kyc_wh", "kyc": {"status": "manual_review"}},
            "occurredAt": t1,
            "attemptedAt": t2,
        },
    )
    assert r2.status_code == 200
    prof = await get_profile(user.id)
    assert prof is not None and prof.kyc_status == "approved"

    # bp.tos_accepted updates tos_status and tos_accepted_at
    r3 = _post_signed(
        client,
        private_key,
        {
            "id": "whe_tos_1",
            "type": "bp.tos_accepted",
            "data": {
                "id": "acct_kyc_wh",
                "tos": {"status": "accepted", "acceptedAt": t2},
            },
            "occurredAt": t2,
            "attemptedAt": t2,
        },
    )
    assert r3.status_code == 200
    prof = await get_profile(user.id)
    assert prof is not None and prof.tos_status == "accepted"
    assert prof.tos_accepted_at is not None


async def test_webhook_compliance_endorsement_va_and_transfers(
    env: TestEnv, client: TestClient
) -> None:
    private_key, public_pem = _make_ed25519_keypair()
    env.patch_settings(due_webhook_public_key_pem=public_pem)
    user = await env.seed_profile(email="full-wh@example.com", due_account_id="acct_full_wh")
    wallet = await env.seed_wallet(user.id, kind="external", due_wallet_id="wlt_wh_1")
    await env.seed_virtual_account(
        user.id,
        wallet_id=wallet.id,
        due_va_id="va_due_sweep_1",
        due_va_key="va_key_sweep_1",
        status="pending",
    )
    await env.seed_transfer(
        user.id,
        due_transfer_id="tf_limit_1",
        status="limit_rejected",
    )

    now_iso = "2026-12-01T12:00:00Z"

    # 1. Submission status changed
    r_sub = _post_signed(
        client,
        private_key,
        {
            "id": "whe_sub_1",
            "type": "transfers.kyc.submission.status_changed",
            "data": {
                "id": "sub_wh_1",
                "ownerId": "acct_full_wh",
                "status": "processing",
                "presetCode": "usd_pr_bank_v1",
            },
            "occurredAt": now_iso,
        },
    )
    assert r_sub.status_code == 200
    sub = await get_user_submission(user.id, "sub_wh_1")
    assert sub is not None and sub.status == "processing"

    # 2. Information request updated
    r_rfi = _post_signed(
        client,
        private_key,
        {
            "id": "whe_rfi_1",
            "type": "information_request.updated",
            "data": {
                "id": "rfi_wh_1",
                "ownerId": "acct_full_wh",
                "kind": "due_diligence",
                "status": "on_review",
                "submission": {"id": "sub_wh_2", "status": "completed"},
            },
            "occurredAt": now_iso,
        },
    )
    assert r_rfi.status_code == 200
    rfi = await get_user_rfi(user.id, "rfi_wh_1")
    assert rfi is not None and rfi.status == "on_review"

    # 3. Endorsement status changed (wrapped in data.endorsement)
    r_end = _post_signed(
        client,
        private_key,
        {
            "id": "whe_end_1",
            "type": "endorsement.status_changed",
            "data": {
                "ownerId": "acct_full_wh",
                "endorsement": {"code": "usd_pr_bank_v1", "status": "approved"},
            },
            "occurredAt": now_iso,
        },
    )
    assert r_end.status_code == 200
    ends = await list_user_endorsements(user.id, codes=["usd_pr_bank_v1"])
    assert len(ends) == 1 and ends[0].status == "approved"

    # 4. Virtual account updated -> active
    r_va = _post_signed(
        client,
        private_key,
        {
            "id": "whe_va_1",
            "type": "virtual_account.updated",
            "data": {
                "id": "va_due_sweep_1",
                "key": "va_key_sweep_1",
                "ownerId": "acct_full_wh",
                "destination": "wlt_wh_1",
                "schemaIn": "bank_us",
                "currencyIn": "USD",
                "railOut": "base-sepolia",
                "currencyOut": "USDC",
                "isActive": True,
                "issuedAt": now_iso,
                "details": {
                    "accountName": "Jane Doe",
                    "routingNumber": "110000000",
                    "accountNumber": "987654321",
                    "bankName": "Lead Bank",
                },
            },
            "occurredAt": now_iso,
        },
    )
    assert r_va.status_code == 200
    vas = await list_user_virtual_accounts(user.id)
    assert len(vas) == 1 and vas[0].status == "active"

    # 5. Transfer status changed: preserves limit_rejected
    r_tf_lim = _post_signed(
        client,
        private_key,
        {
            "id": "whe_tf_lim",
            "type": "transfer.status_changed",
            "data": {
                "id": "tf_limit_1",
                "ownerId": "acct_full_wh",
                "status": "awaiting_funds",
                "source": {"currency": "USDC", "amount": "100"},
                "destination": {"currency": "USD", "amount": "100"},
            },
            "occurredAt": now_iso,
        },
    )
    assert r_tf_lim.status_code == 200

    # 6. Inbound VA transfer sets direction="in", wallet_id, category="external_sweep"
    r_tf_in = _post_signed(
        client,
        private_key,
        {
            "id": "whe_tf_in",
            "type": "transfer.status_changed",
            "data": {
                "id": "tf_inbound_1",
                "ownerId": "acct_full_wh",
                "status": "payment_processed",
                "source": {
                    "currency": "USD",
                    "amount": "250.00",
                    "virtualAccountId": "va_due_sweep_1",
                },
                "destination": {"currency": "USDC", "amount": "249.00", "rail": "base-sepolia"},
            },
            "occurredAt": now_iso,
        },
    )
    assert r_tf_in.status_code == 200

    # 7. Transaction confirmed with nested transfer
    r_txn = _post_signed(
        client,
        private_key,
        {
            "id": "whe_txn_1",
            "type": "transaction.confirmed",
            "data": {
                "id": "txn_1",
                "transfer": {
                    "id": "tf_inbound_1",
                    "ownerId": "acct_full_wh",
                    "status": "completed",
                    "source": {
                        "currency": "USD",
                        "amount": "250.00",
                        "virtualAccountId": "va_due_sweep_1",
                    },
                    "destination": {"currency": "USDC", "amount": "249.00", "rail": "base-sepolia"},
                },
            },
            "occurredAt": "2026-12-01T12:05:00Z",
        },
    )
    assert r_txn.status_code == 200

    transfers = {t.due_transfer_id: t for t in await list_user_transfers(user.id)}
    assert transfers["tf_limit_1"].status == "limit_rejected"
    assert transfers["tf_inbound_1"].status == "completed"
    assert transfers["tf_inbound_1"].direction == "in"
    assert transfers["tf_inbound_1"].wallet_id == wallet.id
    assert transfers["tf_inbound_1"].category == "external_sweep"


async def test_webhook_deduplication_retry_and_unknown_event(
    env: TestEnv, client: TestClient
) -> None:
    private_key, public_pem = _make_ed25519_keypair()
    env.patch_settings(due_webhook_public_key_pem=public_pem)
    user = await env.seed_profile(
        email="dedup@example.com",
        due_account_id="acct_dedup",
        kyc_status="not_started",
    )

    # First delivery succeeds
    payload = {
        "id": "whe_dup_1",
        "type": "bp.kyc.status_changed",
        "data": {"id": "acct_dedup", "kyc": {"status": "passed"}},
        "occurredAt": "2026-12-01T10:00:00Z",
        "attemptedAt": "2026-12-01T10:00:01Z",
    }
    first = _post_signed(client, private_key, payload)
    assert first.status_code == 200
    assert first.json() == {"received": True}

    # Manual retry with same envelope id -> duplicate=True
    retry_payload = {**payload, "attemptedAt": "2026-12-01T10:05:00Z"}
    second = _post_signed(client, private_key, retry_payload)
    assert second.status_code == 200
    assert second.json() == {"received": True, "duplicate": True}

    # Previously failed event (processed=False) IS reprocessed on retry
    now = datetime.now(UTC)
    await save_webhook_event(
        kind="bp.tos_accepted",
        payload={"id": "whe_failed_1"},
        provider_event_id="whe_failed_1",
        occurred_at=now - timedelta(minutes=2),
        attempted_at=now - timedelta(minutes=2),
        processed=False,
        processing_error="transient db error",
    )
    reprocessed = _post_signed(
        client,
        private_key,
        {
            "id": "whe_failed_1",
            "type": "bp.tos_accepted",
            "data": {"id": "acct_dedup", "tos": {"status": "accepted"}},
            "occurredAt": now.isoformat(),
            "attemptedAt": now.isoformat(),
        },
    )
    assert reprocessed.status_code == 200
    assert reprocessed.json() == {"received": True}
    prof = await get_profile(user.id)
    assert prof is not None and prof.tos_status == "accepted"
    ev = await get_webhook_event("whe_failed_1")
    assert ev is not None and ev.processed is True

    # Unknown event type is recorded cleanly
    unknown = _post_signed(
        client,
        private_key,
        {"id": "whe_unknown_1", "type": "future.event.v2", "data": {"x": 1}},
    )
    assert unknown.status_code == 200
    assert unknown.json() == {"received": True}
    assert (await get_webhook_event("whe_unknown_1")) is not None

    # Standalone transaction.confirmed (without nested transfer) creates txn_* inbound row
    wallet = await env.seed_wallet(user.id, due_wallet_id="wlt_standalone")
    standalone = _post_signed(
        client,
        private_key,
        {
            "id": "whe_txn_standalone",
            "type": "transaction.confirmed",
            "data": {
                "id": "abc123",
                "ownerId": "acct_dedup",
                "walletId": "wlt_standalone",
                "currency": "USDC",
                "amount": "42.50",
                "rail": "base-sepolia",
                "status": "completed",
            },
            "occurredAt": "2026-12-01T13:00:00Z",
        },
    )
    assert standalone.status_code == 200
    tfs = {t.due_transfer_id: t for t in await list_user_transfers(user.id)}
    assert "txn_abc123" in tfs
    assert tfs["txn_abc123"].direction == "in"
    assert tfs["txn_abc123"].wallet_id == wallet.id
    assert tfs["txn_abc123"].category == "onchain_deposit"

    # Oversized webhook payload (>1 MiB) is rejected with 413
    oversized = client.post(
        "/api/webhooks/due",
        content=b"x" * (1_048_576 + 1),
        headers={"Content-Type": "application/json", "X-Webhook-Signature": "00"},
    )
    assert oversized.status_code == 413
    assert oversized.json()["detail"]["code"] == "webhook_payload_too_large"
