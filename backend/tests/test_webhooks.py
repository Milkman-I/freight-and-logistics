from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app
from app.utils.datetime import is_older_event as _is_older_event
from tests.conftest import sign_webhook


def test_webhook_security_limits_and_all_events(env) -> None:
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
        no_key = Settings(
            _env_file=None,
            **{
                **env.settings.model_dump(),
                "due_webhook_public_key_pem": "",
                "due_dev_webhook_public_key_pem": "",
            },
        )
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

        # 2. Oversized payload (> 1 MiB) -> 413 DoS guard
        oversized = b"x" * (1_048_576 + 1)
        assert (
            client.post(
                "/api/webhooks/due",
                content=oversized,
                headers={"X-Webhook-Signature": "00"},
            ).status_code
            == 413
        )

        # 3. Invalid signature, invalid JSON, non-object JSON
        assert (
            client.post(
                "/api/webhooks/due", content=raw0, headers={"X-Webhook-Signature": "00"}
            ).status_code
            == 401
        )
        bad_json = b"{not json"
        assert (
            client.post(
                "/api/webhooks/due",
                content=bad_json,
                headers={"X-Webhook-Signature": env.wh_priv.sign(bad_json).hex()},
            ).status_code
            == 400
        )
        arr_json = b"[1, 2, 3]"
        assert (
            client.post(
                "/api/webhooks/due",
                content=arr_json,
                headers={"X-Webhook-Signature": env.wh_priv.sign(arr_json).hex()},
            ).status_code
            == 400
        )

        # 4. ToS accepted + duplicate envelope short-circuit
        raw_tos, sig_tos = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_tos_1",
                "type": "bp.tos_accepted",
                "occurredAt": "2026-12-04T10:00:00Z",
                "data": {
                    "id": "acct_wh1",
                    "tos": {"status": "accepted", "acceptedAt": "2026-12-04T10:00:00Z"},
                },
            },
        )
        assert client.post(
            "/api/webhooks/due", content=raw_tos, headers={"X-Webhook-Signature": sig_tos}
        ).json() == {"received": True}
        assert env.store["profiles"][0]["tos_status"] == "accepted"
        assert client.post(
            "/api/webhooks/due", content=raw_tos, headers={"X-Webhook-Signature": sig_tos}
        ).json() == {"received": True, "duplicate": True}

        # 5. KYC status changed
        raw_kyc, sig_kyc = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_kyc_1",
                "type": "bp.kyc.status_changed",
                "data": {"id": "acct_wh1", "kyc": {"status": "passed"}},
            },
        )
        assert (
            client.post(
                "/api/webhooks/due", content=raw_kyc, headers={"X-Webhook-Signature": sig_kyc}
            ).status_code
            == 200
        )
        assert env.store["profiles"][0]["kyc_status"] == "approved"

        # 6. Submission, RFI (including missing rfi_id safe no-op), Endorsement out-of-order
        for eid, etype, data in [
            (
                "whe_sub_1",
                "transfers.kyc.submission.status_changed",
                {"id": "ksub_w1", "ownerId": "acct_wh1", "status": "processing"},
            ),
            (
                "whe_rfi_missing",
                "information_request.updated",
                {"ownerId": "acct_wh1"},
            ),
            (
                "whe_rfi_new",
                "information_request.updated",
                {"id": "ir_w1", "ownerId": "acct_wh1", "status": "on_review"},
            ),
            (
                "whe_end_new",
                "endorsement.status_changed",
                {
                    "endorsement": {
                        "ownerId": "acct_wh1",
                        "code": "usd_pr_bank_v1",
                        "status": "approved",
                    }
                },
            ),
        ]:
            raw, sig = sign_webhook(
                env.wh_priv,
                {"id": eid, "type": etype, "occurredAt": "2026-12-04T12:00:00Z", "data": data},
            )
            assert (
                client.post(
                    "/api/webhooks/due", content=raw, headers={"X-Webhook-Signature": sig}
                ).status_code
                == 200
            )

        raw_end_old, sig_end_old = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_end_old",
                "type": "endorsement.status_changed",
                "occurredAt": "2026-12-04T11:00:00Z",
                "data": {
                    "endorsement": {
                        "ownerId": "acct_wh1",
                        "code": "usd_pr_bank_v1",
                        "status": "requested",
                    }
                },
            },
        )
        assert (
            client.post(
                "/api/webhooks/due",
                content=raw_end_old,
                headers={"X-Webhook-Signature": sig_end_old},
            ).status_code
            == 200
        )
        assert env.store["endorsements"][0]["status"] == "approved"

        # 7. VA updated & inbound external_sweep transfer
        raw_va, sig_va = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_va_1",
                "type": "virtual_account.updated",
                "data": {
                    "id": "va_due_ext_1",
                    "key": "k_ext_1",
                    "ownerId": "acct_wh1",
                    "schemaIn": "bank_us",
                    "currencyIn": "USD",
                    "railOut": "base-sepolia",
                    "currencyOut": "USDC",
                    "details": {"routingNumber": "021000021", "accountNumber": "998877"},
                },
            },
        )
        assert (
            client.post(
                "/api/webhooks/due", content=raw_va, headers={"X-Webhook-Signature": sig_va}
            ).status_code
            == 200
        )
        assert env.store["virtual_accounts"][0]["status"] == "active"

        raw_tf_in, sig_tf_in = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_tf_in_1",
                "type": "transfer.status_changed",
                "occurredAt": "2026-12-04T13:00:00Z",
                "data": {
                    "id": "tf_sweep_1",
                    "ownerId": "acct_wh1",
                    "status": "settled",
                    "source": {
                        "virtualAccountId": "va_due_ext_1",
                        "rail": "ach",
                        "currency": "USD",
                        "amount": "500.00",
                    },
                    "destination": {"rail": "base-sepolia", "currency": "USDC", "amount": "500.00"},
                },
            },
        )
        assert (
            client.post(
                "/api/webhooks/due", content=raw_tf_in, headers={"X-Webhook-Signature": sig_tf_in}
            ).status_code
            == 200
        )
        assert env.store["transfers"][0]["category"] == "external_sweep"

        # 8. Outbound transfer webhook preserves existing category
        env.store["transfers"].append(
            {
                "id": "tx_out_cat",
                "user_id": "user-1",
                "due_transfer_id": "tf_out_cat",
                "direction": "out",
                "wallet_id": "w_ext_1",
                "category": "freight_invoice",
                "status": "awaiting_funds",
            }
        )
        raw_tf_out, sig_tf_out = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_tf_out_cat",
                "type": "transfer.status_changed",
                "occurredAt": "2026-12-04T14:00:00Z",
                "data": {
                    "id": "tf_out_cat",
                    "ownerId": "acct_wh1",
                    "status": "payment_processed",
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "100.00"},
                    "destination": {"rail": "ach", "currency": "USD", "amount": "100.00"},
                },
            },
        )
        assert (
            client.post(
                "/api/webhooks/due", content=raw_tf_out, headers={"X-Webhook-Signature": sig_tf_out}
            ).status_code
            == 200
        )
        tx_out = next(t for t in env.store["transfers"] if t["due_transfer_id"] == "tf_out_cat")
        assert tx_out["category"] == "freight_invoice"
        assert tx_out["wallet_id"] == "w_ext_1"

        # 9. transaction.confirmed standalone & None event_id uses insert_one
        raw_txn, sig_txn = sign_webhook(
            env.wh_priv,
            {
                "type": "transaction.confirmed",
                "data": {
                    "id": "txn_direct_1",
                    "ownerId": "acct_wh1",
                    "currency": "USDC",
                    "amount": "42.50",
                },
            },
        )
        assert (
            client.post(
                "/api/webhooks/due", content=raw_txn, headers={"X-Webhook-Signature": sig_txn}
            ).status_code
            == 200
        )
        assert any(t["due_transfer_id"] == "txn_txn_direct_1" for t in env.store["transfers"])

        # 10. Handler error is logged in webhook_events and returns 500
        raw_err, sig_err = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_err_1",
                "type": "transaction.confirmed",
                "data": {
                    "id": "txn_bad",
                    "ownerId": "acct_wh1",
                    "currency": "USD",
                    "amount": "not_a_num",
                },
            },
        )
        assert (
            client.post(
                "/api/webhooks/due", content=raw_err, headers={"X-Webhook-Signature": sig_err}
            ).status_code
            == 500
        )
        err_row = next(
            w for w in env.store["webhook_events"] if w["provider_event_id"] == "whe_err_1"
        )
        assert err_row["processed"] is False
        assert err_row["processing_error"]

    assert _is_older_event("not-a-date", "2026-12-04T10:00:00Z") is False
    assert _is_older_event(None, "2026-12-04T10:00:00Z") is False


def test_stale_kyc_webhook_does_not_overwrite_newer_profile(env) -> None:
    env.seed_profile(
        due_account_id="acct_wh2",
        kyc_status="approved",
        tos_status="accepted",
    )
    env.store["profiles"][0]["last_kyc_event_at"] = "2026-12-07T12:00:00Z"
    with TestClient(app) as client:
        raw_stale, sig_stale = sign_webhook(
            env.wh_priv,
            {
                "id": "whe_kyc_stale",
                "type": "bp.kyc.status_changed",
                "occurredAt": "2026-12-06T10:00:00Z",
                "data": {"id": "acct_wh2", "kyc": {"status": "under_review"}},
            },
        )
        res = client.post(
            "/api/webhooks/due",
            content=raw_stale,
            headers={"X-Webhook-Signature": sig_stale},
        )
        assert res.status_code == 200
        assert env.store["profiles"][0]["kyc_status"] == "approved"
