from __future__ import annotations

import json
from typing import Any

import httpx
import respx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from app.core.enums import EndorsementStatus, KycStatus, TosStatus, TransferStatus
from app.db.compliance import list_user_endorsements
from app.db.profiles import get_profile
from app.db.transfers import list_user_transfers
from app.db.virtual_accounts import list_user_virtual_accounts
from tests.conftest import DUE_SANDBOX_URL, TestEnv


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


def _sign_body(private_key: Ed25519PrivateKey, payload: dict[str, Any]) -> tuple[bytes, str]:
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return raw, private_key.sign(raw).hex()


def test_webhook_rejects_missing_key_bad_signature_and_bad_json(
    env: TestEnv, client: TestClient
) -> None:
    res_missing = client.post("/api/webhooks/due", content=b"{}")
    assert res_missing.status_code == 503
    assert res_missing.json()["detail"]["code"] == "webhook_key_not_configured"

    priv, pem = _make_ed25519_keypair()
    env.patch_settings(due_webhook_public_key_pem=pem)

    res_bad_sig = client.post(
        "/api/webhooks/due",
        content=b'{"id":"evt_1","type":"tos.accepted"}',
        headers={"X-Webhook-Signature": "00" * 64},
    )
    assert res_bad_sig.status_code == 401
    assert res_bad_sig.json()["detail"]["code"] == "invalid_webhook_signature"

    bad_json = b"not-json"
    res_bad_json = client.post(
        "/api/webhooks/due",
        content=bad_json,
        headers={"X-Webhook-Signature": priv.sign(bad_json).hex()},
    )
    assert res_bad_json.status_code == 400
    assert res_bad_json.json()["detail"]["code"] == "invalid_webhook_payload"


async def test_webhook_deduplication_and_out_of_order_protection(
    env: TestEnv, client: TestClient
) -> None:
    priv, pem = _make_ed25519_keypair()
    env.patch_settings(due_webhook_public_key_pem=pem)
    user = await env.seed_profile(
        email="wh-order@example.com",
        due_account_id="acct_wh_1",
        kyc_status=KycStatus.NOT_STARTED,
        tos_status=TosStatus.PENDING,
    )

    # 1. Newer KYC approved event arrives first
    newer_kyc = {
        "id": "evt_kyc_new",
        "type": "kyc.status_changed",
        "occurredAt": "2026-12-28T10:05:00Z",
        "data": {"id": "acct_wh_1", "kyc": {"status": "passed"}, "status": "active"},
    }
    raw, sig = _sign_body(priv, newer_kyc)
    res1 = client.post("/api/webhooks/due", content=raw, headers={"X-Webhook-Signature": sig})
    assert res1.status_code == 200
    assert res1.json() == {"received": True}

    # Duplicate delivery of the same event ID is ignored
    res_dup = client.post("/api/webhooks/due", content=raw, headers={"X-Webhook-Signature": sig})
    assert res_dup.status_code == 200
    assert res_dup.json() == {"received": True, "duplicate": True}

    # 2. Older delayed KYC manual_review event arrives later — must NOT overwrite approved
    older_kyc = {
        "id": "evt_kyc_old",
        "type": "kyc.status_changed",
        "occurredAt": "2026-12-28T10:01:00Z",
        "data": {"id": "acct_wh_1", "kyc": {"status": "manual_review"}, "status": "active"},
    }
    raw_old, sig_old = _sign_body(priv, older_kyc)
    res_old = client.post(
        "/api/webhooks/due", content=raw_old, headers={"X-Webhook-Signature": sig_old}
    )
    assert res_old.status_code == 200

    prof = await get_profile(user.id)
    assert prof is not None
    assert prof.kyc_status == KycStatus.APPROVED

    # 3. ToS accepted event updates independently from KYC event timestamp
    tos_evt = {
        "id": "evt_tos_1",
        "type": "tos.accepted",
        "occurredAt": "2026-12-28T10:02:00Z",
        "data": {
            "id": "acct_wh_1",
            "tos": {"status": "accepted", "acceptedAt": "2026-12-28T10:02:00Z"},
        },
    }
    raw_tos, sig_tos = _sign_body(priv, tos_evt)
    res_tos = client.post(
        "/api/webhooks/due", content=raw_tos, headers={"X-Webhook-Signature": sig_tos}
    )
    assert res_tos.status_code == 200
    prof_after = await get_profile(user.id)
    assert prof_after is not None
    assert prof_after.tos_status == TosStatus.ACCEPTED


async def test_webhook_vs_sync_newer_always_wins_for_transfers_and_endorsements(
    env: TestEnv, client: TestClient
) -> None:
    priv, pem = _make_ed25519_keypair()
    env.patch_settings(due_webhook_public_key_pem=pem)
    user = await env.seed_profile(email="wh-sync@example.com", due_account_id="acct_wh_sync")
    env.set_user(user.id, user.email)

    # Webhook delivers a newer "settled" transfer at 12:00:10Z
    wh_tx = {
        "id": "evt_tx_settled",
        "type": "transfer.status_changed",
        "occurredAt": "2026-12-28T12:00:10Z",
        "data": {
            "id": "due_tx_1",
            "ownerId": "acct_wh_sync",
            "status": "settled",
            "source": {"rail": "base", "currency": "USDC", "amount": "250"},
            "destination": {"rail": "ach", "currency": "USD", "amount": "250", "label": "Acme"},
        },
    }
    raw_tx, sig_tx = _sign_body(priv, wh_tx)
    assert (
        client.post(
            "/api/webhooks/due", content=raw_tx, headers={"X-Webhook-Signature": sig_tx}
        ).status_code
        == 200
    )

    # Webhook delivers endorsement "approved" at 12:00:10Z
    wh_end = {
        "id": "evt_end_approved",
        "type": "endorsement.status_changed",
        "occurredAt": "2026-12-28T12:00:10Z",
        "data": {
            "ownerId": "acct_wh_sync",
            "code": "eur_va_named_v1",
            "status": "approved",
        },
    }
    raw_end, sig_end = _sign_body(priv, wh_end)
    assert (
        client.post(
            "/api/webhooks/due", content=raw_end, headers={"X-Webhook-Signature": sig_end}
        ).status_code
        == 200
    )

    # Stale 60s sync returns older updatedAt (12:00:02Z) with older statuses — must NOT overwrite!
    with respx.mock(base_url=DUE_SANDBOX_URL, assert_all_called=False) as mock:
        mock.get("/v1/transfers").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "due_tx_1",
                            "status": "processing",
                            "updatedAt": "2026-12-28T12:00:02Z",
                            "source": {"rail": "base", "currency": "USDC", "amount": "250"},
                            "destination": {
                                "rail": "ach",
                                "currency": "USD",
                                "amount": "250",
                                "label": "Acme",
                            },
                        }
                    ]
                },
            )
        )
        mock.get("/v1/kyc/endorsements").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "code": "eur_va_named_v1",
                            "status": "processing",
                            "updatedAt": "2026-12-28T12:00:02Z",
                        }
                    ]
                },
            )
        )
        mock.get("/v1/information_requests").mock(return_value=httpx.Response(200, json=[]))
        mock.get("/v1/kyc/submissions").mock(return_value=httpx.Response(200, json=[]))

        tx_res = client.get("/api/transfers?sync=true")
        assert tx_res.status_code == 200
        comp_res = client.get("/api/compliance/tasks?sync=true")
        assert comp_res.status_code == 200

    tx_rows = await list_user_transfers(user.id)
    assert len(tx_rows) == 1
    assert tx_rows[0].status == TransferStatus.SETTLED

    end_rows = await list_user_endorsements(user.id)
    assert len(end_rows) == 1
    assert end_rows[0].status == EndorsementStatus.APPROVED

    # Now a NEWER 60s sync (12:05:00Z) updates endorsement to revoked — MUST win!
    with respx.mock(base_url=DUE_SANDBOX_URL, assert_all_called=False) as mock:
        mock.get("/v1/kyc/endorsements").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "code": "eur_va_named_v1",
                            "status": "revoked",
                            "updatedAt": "2026-12-28T12:05:00Z",
                        }
                    ]
                },
            )
        )
        mock.get("/v1/information_requests").mock(return_value=httpx.Response(200, json=[]))
        mock.get("/v1/kyc/submissions").mock(return_value=httpx.Response(200, json=[]))
        assert client.get("/api/compliance/tasks?sync=true").status_code == 200

    end_rows_after = await list_user_endorsements(user.id)
    assert end_rows_after[0].status == EndorsementStatus.REVOKED


async def test_webhook_virtual_account_updated(env: TestEnv, client: TestClient) -> None:
    priv, pem = _make_ed25519_keypair()
    env.patch_settings(due_webhook_public_key_pem=pem)
    user = await env.seed_profile(email="wh-va@example.com", due_account_id="acct_wh_va")

    va_evt = {
        "id": "evt_va_1",
        "type": "virtual_account.updated",
        "occurredAt": "2026-12-28T14:00:00Z",
        "data": {
            "id": "va_due_1",
            "ownerId": "acct_wh_va",
            "key": "va_key_eur_1",
            "status": "active",
            "schemaIn": "bank_sepa",
            "currencyIn": "EUR",
            "currencyOut": "USDC",
            "railOut": "base",
            "details": {
                "IBAN": "DE89370400440532013000",
                "bankName": "Demo Bank",
            },
        },
    }
    raw_va, sig_va = _sign_body(priv, va_evt)
    res = client.post("/api/webhooks/due", content=raw_va, headers={"X-Webhook-Signature": sig_va})
    assert res.status_code == 200

    vas = await list_user_virtual_accounts(user.id)
    assert len(vas) == 1
    assert vas[0].due_va_key == "va_key_eur_1"
    assert vas[0].status == "active"
    assert vas[0].iban == "DE89370400440532013000"
