from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app
from tests.conftest import sign_webhook


def test_webhook_all_events_out_of_order_and_failure_recovery(env) -> None:
    env.seed_profile(due_account_id="acct_wh1", kyc_status="not_started", tos_status="pending")
    env.store["wallets"].append(
        {
            "id": "w_ext_1",
            "user_id": "user-1",
            "kind": "external",
            "due_wallet_id": "wlt_ext_1",
            "address": "0x2222222222222222222222222222222222222222",
        }
    )
    env.store["virtual_accounts"].append(
        {
            "id": "va_ext_1",
            "user_id": "user-1",
            "wallet_id": "w_ext_1",
            "due_va_id": "va_due_ext_1",
            "due_va_key": "k_ext_1",
            "status": "active",
        }
    )

    with TestClient(app) as client:
        # 1. Missing webhook public key -> 503
        no_key = Settings(**{**env.settings.model_dump(), "due_webhook_public_key_pem": ""})
        env._monkeypatch.setattr("app.services.webhooks.get_settings", lambda: no_key)
        raw0, sig0 = sign_webhook(
            env.wh_priv, {"id": "whe_0", "type": "bp.tos_accepted", "data": {}}
        )
        assert (
            client.post(
                "/api/webhooks/due", content=raw0, headers={"X-Webhook-Signature": sig0}
            ).status_code
            == 503
        )
        env._monkeypatch.setattr("app.services.webhooks.get_settings", lambda: env.settings)

        # 2. Invalid signature -> 401
        assert (
            client.post(
                "/api/webhooks/due", content=raw0, headers={"X-Webhook-Signature": "bad"}
            ).status_code
            == 401
        )

        # 3. Sumsub KYC status_changed + submission created/changed
        raw_sumsub, sig_sumsub = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_sumsub_1",
                "type": "transfers.kyc.sumsub.status_changed",
                "data": {"id": "acct_wh1", "kyc": {"status": "manual_review"}},
            },
        )
        assert (
            client.post(
                "/api/webhooks/due",
                content=raw_sumsub,
                headers={"X-Webhook-Signature": sig_sumsub},
            ).status_code
            == 200
        )
        assert env.store["profiles"][0]["kyc_status"] == "under_review"

        raw_sub, sig_sub = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_sub_1",
                "type": "transfers.kyc.submission.created",
                "data": {"ownerId": "acct_wh1", "id": "ksub_1", "status": "open"},
            },
        )
        assert (
            client.post(
                "/api/webhooks/due",
                content=raw_sub,
                headers={"X-Webhook-Signature": sig_sub},
            ).status_code
            == 200
        )
        assert env.store["compliance_submissions"][0]["due_submission_id"] == "ksub_1"

        # 4. RFI updated + out-of-order older event ignored
        raw_rfi_new, sig_rfi_new = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_rfi_2",
                "type": "information_request.updated",
                "occurredAt": "2026-12-04T06:10:00Z",
                "data": {"ownerId": "acct_wh1", "id": "ir_1", "status": "resolved"},
            },
        )
        assert (
            client.post(
                "/api/webhooks/due",
                content=raw_rfi_new,
                headers={"X-Webhook-Signature": sig_rfi_new},
            ).status_code
            == 200
        )
        raw_rfi_old, sig_rfi_old = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_rfi_1_late",
                "type": "information_request.updated",
                "occurredAt": "2026-12-04T06:05:00Z",
                "data": {"ownerId": "acct_wh1", "id": "ir_1", "status": "requested"},
            },
        )
        assert (
            client.post(
                "/api/webhooks/due",
                content=raw_rfi_old,
                headers={"X-Webhook-Signature": sig_rfi_old},
            ).status_code
            == 200
        )
        assert env.store["information_requests"][0]["status"] == "resolved"

        # 5. Endorsement out-of-order ignored
        raw_end_new, sig_end_new = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_end_2",
                "type": "endorsement.status_changed",
                "occurredAt": "2026-12-04T06:10:00Z",
                "data": {"ownerId": "acct_wh1", "code": "usd_pr_bank_v1", "status": "approved"},
            },
        )
        raw_end_old, sig_end_old = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_end_1_late",
                "type": "endorsement.status_changed",
                "occurredAt": "2026-12-04T06:01:00Z",
                "data": {"ownerId": "acct_wh1", "code": "usd_pr_bank_v1", "status": "requested"},
            },
        )
        client.post(
            "/api/webhooks/due", content=raw_end_new, headers={"X-Webhook-Signature": sig_end_new}
        )
        client.post(
            "/api/webhooks/due", content=raw_end_old, headers={"X-Webhook-Signature": sig_end_old}
        )
        assert env.store["endorsements"][0]["status"] == "approved"

        # 6. transfer.status_changed for VA backed by external wallet tags category=external_sweep
        raw_tf_in, sig_tf_in = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_tf_in_1",
                "type": "transfer.status_changed",
                "occurredAt": "2026-12-04T06:12:00Z",
                "data": {
                    "ownerId": "acct_wh1",
                    "id": "tf_sweep_1",
                    "status": "settled",
                    "source": {
                        "virtualAccountId": "va_due_ext_1",
                        "rail": "ach",
                        "currency": "USD",
                        "amount": "300",
                    },
                    "destination": {"rail": "base-sepolia", "currency": "USDC", "amount": "300"},
                },
            },
        )
        assert (
            client.post(
                "/api/webhooks/due",
                content=raw_tf_in,
                headers={"X-Webhook-Signature": sig_tf_in},
            ).status_code
            == 200
        )
        sweep_row = next(t for t in env.store["transfers"] if t["due_transfer_id"] == "tf_sweep_1")
        assert sweep_row["direction"] == "in"
        assert sweep_row["category"] == "external_sweep"
        assert sweep_row["wallet_id"] == "w_ext_1"

        # Older transfer.status_changed ignored
        raw_tf_old, sig_tf_old = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_tf_in_old",
                "type": "transfer.status_changed",
                "occurredAt": "2026-12-04T06:01:00Z",
                "data": {
                    "ownerId": "acct_wh1",
                    "id": "tf_sweep_1",
                    "status": "awaiting_funds",
                    "source": {
                        "virtualAccountId": "va_due_ext_1",
                        "rail": "ach",
                        "currency": "USD",
                        "amount": "300",
                    },
                },
            },
        )
        client.post(
            "/api/webhooks/due", content=raw_tf_old, headers={"X-Webhook-Signature": sig_tf_old}
        )
        assert sweep_row["status"] == "settled"

        # 7. transaction.confirmed: standalone creates txn_<id>, linked to transferId is skipped
        raw_txn_standalone, sig_txn_s = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_txn_1",
                "type": "transaction.confirmed",
                "data": {
                    "ownerId": "acct_wh1",
                    "id": "onchain_1",
                    "currency": "USDC",
                    "amount": "50.5",
                    "rail": "base-sepolia",
                },
            },
        )
        raw_txn_linked, sig_txn_l = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_txn_2",
                "type": "transaction.confirmed",
                "data": {
                    "ownerId": "acct_wh1",
                    "id": "onchain_2",
                    "transferId": "tf_sweep_1",
                    "currency": "USDC",
                    "amount": "50.5",
                },
            },
        )
        client.post(
            "/api/webhooks/due",
            content=raw_txn_standalone,
            headers={"X-Webhook-Signature": sig_txn_s},
        )
        client.post(
            "/api/webhooks/due", content=raw_txn_linked, headers={"X-Webhook-Signature": sig_txn_l}
        )
        assert any(t["due_transfer_id"] == "txn_onchain_1" for t in env.store["transfers"])
        assert not any(t["due_transfer_id"] == "txn_onchain_2" for t in env.store["transfers"])

        # 8. Processing failure records processed=False + 500, and retry of same event ID succeeds
        def fail_once(table: str, op: str) -> None:
            if table == "profiles" and op == "update":
                raise ValueError("transient db error")

        env.fake_db.on_execute = fail_once
        raw_fail, sig_fail = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_retry_1",
                "type": "bp.tos_accepted",
                "data": {"id": "acct_wh1", "tos": {"status": "accepted"}},
            },
        )
        failed_res = client.post(
            "/api/webhooks/due",
            content=raw_fail,
            headers={"X-Webhook-Signature": sig_fail},
        )
        assert failed_res.status_code == 500
        assert failed_res.json()["detail"]["code"] == "webhook_processing_failed"
        ev_row = next(
            e for e in env.store["webhook_events"] if e["provider_event_id"] == "whe_retry_1"
        )
        assert ev_row["processed"] is False
        assert "transient db error" in ev_row["processing_error"]

        # Clear fault and replay exact same event -> now processed=True, subsequent replay is duplicate
        env.fake_db.on_execute = None
        retry_ok = client.post(
            "/api/webhooks/due",
            content=raw_fail,
            headers={"X-Webhook-Signature": sig_fail},
        )
        assert retry_ok.status_code == 200 and retry_ok.json() == {"received": True}
        assert env.store["profiles"][0]["tos_status"] == "accepted"

        dup = client.post(
            "/api/webhooks/due",
            content=raw_fail,
            headers={"X-Webhook-Signature": sig_fail},
        )
        assert dup.status_code == 200 and dup.json() == {"received": True, "duplicate": True}


def test_webhook_helpers_and_additional_events(env) -> None:
    from app.services.webhooks import _is_older_event

    assert _is_older_event(None, "2026-12-04T06:00:00Z") is False
    assert _is_older_event("2026-12-04T06:00:00Z", None) is False
    assert _is_older_event("not-a-date", "2026-12-04T06:00:00Z") is False
    assert _is_older_event("2026-12-04T05:00:00Z", "2026-12-04T06:00:00Z") is True
    assert _is_older_event("2026-12-04T07:00:00Z", "2026-12-04T06:00:00Z") is False

    env.seed_profile(due_account_id="acct_wh2", kyc_status="not_started", tos_status="pending")
    with TestClient(app) as client:
        # bp.kyc.status_changed -> approved
        raw_kyc, sig_kyc = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_bp_kyc_1",
                "type": "bp.kyc.status_changed",
                "data": {"id": "acct_wh2", "kyc": {"status": "passed"}},
            },
        )
        assert (
            client.post(
                "/api/webhooks/due",
                content=raw_kyc,
                headers={"X-Webhook-Signature": sig_kyc},
            ).status_code
            == 200
        )
        assert env.store["profiles"][0]["kyc_status"] == "approved"

        # virtual_account.updated -> upserts VA
        raw_va, sig_va = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_va_1",
                "type": "virtual_account.updated",
                "data": {
                    "ownerId": "acct_wh2",
                    "id": "va_due_99",
                    "key": "va_key_99",
                    "schemaIn": "bank_us",
                    "currencyIn": "USD",
                    "railOut": "base-sepolia",
                    "currencyOut": "USDC",
                    "isActive": True,
                    "details": {"routingNumber": "021000021", "accountNumber": "123456"},
                },
            },
        )
        assert (
            client.post(
                "/api/webhooks/due",
                content=raw_va,
                headers={"X-Webhook-Signature": sig_va},
            ).status_code
            == 200
        )
        assert len(env.store["virtual_accounts"]) == 1
        assert env.store["virtual_accounts"][0]["due_va_key"] == "va_key_99"

        # Unknown event type + unknown ownerId -> gracefully 200 & marked processed=True
        raw_unk, sig_unk = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_unknown_1",
                "type": "future.event.v99",
                "data": {"ownerId": "acct_nonexistent"},
            },
        )
        res_unk = client.post(
            "/api/webhooks/due",
            content=raw_unk,
            headers={"X-Webhook-Signature": sig_unk},
        )
        assert res_unk.status_code == 200 and res_unk.json() == {"received": True}
        ev = next(
            e for e in env.store["webhook_events"] if e["provider_event_id"] == "whe_unknown_1"
        )
        assert ev["processed"] is True


def test_webhook_invalid_payload_returns_400(env) -> None:
    with TestClient(app) as client:
        for bad_raw in (b"not-json{", b"\xff\xfe", b"[1, 2, 3]"):
            sig = env.wh_priv.sign(bad_raw).hex()
            res = client.post(
                "/api/webhooks/due",
                content=bad_raw,
                headers={"X-Webhook-Signature": sig},
            )
            assert res.status_code == 400
            assert res.json()["detail"]["code"] == "invalid_webhook_payload"
