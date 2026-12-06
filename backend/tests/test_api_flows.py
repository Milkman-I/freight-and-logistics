import httpx
import respx
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import make_quote_jwt, sign_webhook


def test_health_and_unauthenticated_guards() -> None:
    app.dependency_overrides.clear()
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/api/onboarding/status").status_code == 401
        assert client.get("/api/wallets").status_code == 401
        assert client.get("/api/virtual-accounts").status_code == 401
        assert client.get("/api/transfers").status_code == 401


@respx.mock
def test_end_to_end_kyc_va_vault_send_and_limits(env) -> None:
    env.set_user("user-1", "jane@example.com")
    with TestClient(app) as client:
        _run_end_to_end_flow(client, env.wh_priv)


def _run_end_to_end_flow(client: TestClient, wh_priv) -> None:
    # 1. Onboarding account creation (individual) + ToS + KYC link
    respx.post("https://api.sandbox.due.network/v1/accounts").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "acct_due_1",
                "type": "individual",
                "kyc": {"status": "pending", "link": "/api/bp/redirect/kyc/sumsub/s1"},
                "tos": {"status": "pending", "token": "ta_tok_1", "link": "/tos/ta_tok_1"},
            },
        )
    )
    respx.post("https://api.sandbox.due.network/v1/kyc/session").mock(
        return_value=httpx.Response(200, json={"link": "https://app.sandbox.due.network/kyc/1"})
    )

    r = client.post(
        "/api/onboarding/account",
        json={"type": "individual", "name": "Jane Doe", "country": "GB", "category": "employed"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["due_account_id"] == "acct_due_1"
    assert body["tos_url"] == "https://app.sandbox.due.network/tos/ta_tok_1"
    assert body["kyc_url"] == "https://app.sandbox.due.network/kyc/1"

    # Cannot provision vault before KYC + ToS approved
    assert client.post("/api/wallets/vault").status_code == 403

    # 2. Deliver ToS & KYC webhooks with Ed25519 signature + duplicate check
    raw_tos, sig_tos = sign_webhook(
        wh_priv,
        {
            "id": "whe_tos_1",
            "type": "bp.tos_accepted",
            "data": {
                "id": "acct_due_1",
                "tos": {"status": "accepted", "acceptedAt": "2026-12-04T06:00:00Z"},
            },
            "occurredAt": "2026-12-04T06:00:00Z",
        },
    )
    assert (
        client.post(
            "/api/webhooks/due", content=raw_tos, headers={"X-Webhook-Signature": sig_tos}
        ).status_code
        == 200
    )
    dup = client.post(
        "/api/webhooks/due", content=raw_tos, headers={"X-Webhook-Signature": sig_tos}
    )
    assert dup.status_code == 200 and dup.json()["duplicate"] is True

    raw_kyc, sig_kyc = sign_webhook(
        wh_priv,
        {
            "id": "whe_kyc_1",
            "type": "bp.kyc.status_changed",
            "data": {"id": "acct_due_1", "kyc": {"status": "passed"}},
            "occurredAt": "2026-12-04T06:01:00Z",
        },
    )
    assert (
        client.post(
            "/api/webhooks/due", content=raw_kyc, headers={"X-Webhook-Signature": sig_kyc}
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/webhooks/due", content=raw_kyc, headers={"X-Webhook-Signature": "00"}
        ).status_code
        == 401
    )

    # 3. Request USD endorsement (persists RFI + open submission immediately)
    respx.post("https://api.sandbox.due.network/v1/kyc/endorsements/usd_pr_bank_v1").mock(
        return_value=httpx.Response(
            200,
            json={
                "code": "usd_pr_bank_v1",
                "status": "requested",
                "informationRequests": [
                    {
                        "id": "ir_usd_1",
                        "kind": "endorsement",
                        "presetCode": "usd_pr_bank_v1",
                        "status": "requested",
                        "submission": {
                            "id": "ksub_usd_1",
                            "status": "open",
                            "presetCode": "usd_pr_bank_v1",
                        },
                    }
                ],
            },
        )
    )
    end_res = client.post("/api/compliance/endorsements/usd_pr_bank_v1")
    assert end_res.status_code == 200
    assert end_res.json()["open_submission_id"] == "ksub_usd_1"

    tasks = client.get("/api/compliance/tasks").json()["tasks"]
    assert len(tasks) == 1 and tasks[0]["submission_id"] == "ksub_usd_1"

    raw_end, sig_end = sign_webhook(
        wh_priv,
        {
            "id": "whe_end_1",
            "type": "endorsement.status_changed",
            "data": {
                "endorsement": {
                    "ownerId": "acct_due_1",
                    "code": "usd_pr_bank_v1",
                    "status": "approved",
                }
            },
            "occurredAt": "2026-12-04T06:02:00Z",
        },
    )
    assert (
        client.post(
            "/api/webhooks/due", content=raw_end, headers={"X-Webhook-Signature": sig_end}
        ).status_code
        == 200
    )

    # 4. Provision MPC Vault (Pattern 2 403 challenge -> signed retry) + link external wallet
    vault_route = respx.post("https://api.sandbox.due.network/v1/vaults").mock(
        side_effect=[
            httpx.Response(
                403,
                json={
                    "code": "ACTION_SIGNATURE_REQUIRED",
                    "data": {
                        "challengeIdentifier": "chid_1",
                        "factors": {"Key": {"clientData": "eyJ0eXBlIjoia2V5LmdldCJ9"}},
                    },
                },
            ),
            httpx.Response(
                200,
                json={
                    "id": "key_vault_1",
                    "address": "0x1111111111111111111111111111111111111111",
                },
            ),
        ]
    )
    respx.post("https://api.sandbox.due.network/v1/wallets").mock(
        side_effect=[
            httpx.Response(200, json={"id": "wlt_vault_1", "address": "evm:0x1111..."}),
            httpx.Response(200, json={"id": "wlt_ext_1", "address": "evm:0x2222..."}),
        ]
    )

    v_res = client.post("/api/wallets/vault")
    assert v_res.status_code == 200
    vault_wallet = v_res.json()
    assert vault_wallet["kind"] == "due_vault"
    assert vault_route.call_count == 2

    ext_res = client.post(
        "/api/wallets/external",
        json={"address": "0x2222222222222222222222222222222222222222"},
    )
    assert ext_res.status_code == 200
    ext_wallet = ext_res.json()
    assert ext_wallet["kind"] == "external"

    # 5. Create USD Virtual Account (async details=null -> pending, updated by webhook)
    respx.get("https://api.sandbox.due.network/v1/channels").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "type": "static_deposit",
                    "currencyCode": "USD",
                    "railSettings": {"schemas": ["bank_us"]},
                    "endorsementsRequired": ["usd_pr_bank_v1"],
                }
            ],
        )
    )
    respx.post("https://api.sandbox.due.network/v1/virtual_accounts").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "va_usd_1",
                "key": "wlt_vault_1/bank_us/USD/base-sepolia/USDC/primary",
                "ownerId": "acct_due_1",
                "destination": "wlt_vault_1",
                "schemaIn": "bank_us",
                "currencyIn": "USD",
                "railOut": "base-sepolia",
                "currencyOut": "USDC",
                "reference": "primary",
                "details": None,
                "isActive": True,
            },
        )
    )
    va_res = client.post(
        "/api/virtual-accounts",
        json={"wallet_id": vault_wallet["id"], "schema_in": "bank_us", "currency_in": "USD"},
    )
    assert va_res.status_code == 200
    assert va_res.json()["status"] == "pending"

    raw_va, sig_va = sign_webhook(
        wh_priv,
        {
            "id": "whe_va_1",
            "type": "virtual_account.updated",
            "data": {
                "id": "va_usd_1",
                "key": "wlt_vault_1/bank_us/USD/base-sepolia/USDC/primary",
                "ownerId": "acct_due_1",
                "destination": "wlt_vault_1",
                "schemaIn": "bank_us",
                "currencyIn": "USD",
                "railOut": "base-sepolia",
                "currencyOut": "USDC",
                "reference": "primary",
                "details": {
                    "schema": "bank_us",
                    "routingNumber": "021000021",
                    "accountNumber": "987654321",
                    "bankName": "Zenus Bank",
                    "accountName": "Jane Doe",
                },
                "isActive": True,
            },
            "occurredAt": "2026-12-04T06:03:00Z",
        },
    )
    assert (
        client.post(
            "/api/webhooks/due", content=raw_va, headers={"X-Webhook-Signature": sig_va}
        ).status_code
        == 200
    )
    vas = client.get("/api/virtual-accounts").json()["accounts"]
    assert vas[0]["status"] == "active" and vas[0]["routing_number"] == "021000021"

    # 6. Create Recipient, 1-Click Vault Send + Per-Tx / Daily Limit checks
    respx.post("https://api.sandbox.due.network/v1/recipients").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "rcp_1",
                "label": "Acme Freight",
                "isExternal": True,
                "isActive": True,
                "details": {"schema": "bank_us", "accountNumber": "123"},
            },
        )
    )
    rec = client.post(
        "/api/recipients",
        json={"name": "Acme Freight", "details": {"schema": "bank_us", "accountNumber": "123"}},
    ).json()

    over_tx = client.post(
        "/api/transfers",
        json={
            "quote_token": make_quote_jwt("1200.00"),
            "recipient_id": rec["id"],
            "source_wallet_id": vault_wallet["id"],
            "external_id": "tx-over-1",
        },
    )
    assert over_tx.status_code == 400
    assert over_tx.json()["detail"]["code"] == "transfer_exceeds_per_tx_limit"

    respx.post("https://api.sandbox.due.network/v1/transfers").mock(
        side_effect=[
            httpx.Response(
                200,
                json={
                    "id": "tf_vault_1",
                    "status": "awaiting_funds",
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "800.00"},
                    "destination": {
                        "rail": "ach",
                        "currency": "USD",
                        "amount": "798.50",
                        "label": "Acme Freight",
                    },
                },
            ),
            httpx.Response(
                200,
                json={
                    "id": "tf_ext_1",
                    "status": "awaiting_funds",
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "200.00"},
                    "destination": {
                        "rail": "ach",
                        "currency": "USD",
                        "amount": "198.50",
                        "label": "Acme Freight",
                    },
                },
            ),
        ]
    )
    respx.post("https://api.sandbox.due.network/v1/transfers/tf_vault_1/transfer_intent").mock(
        return_value=httpx.Response(200, json={"id": "ti_1", "signables": [{"hash": "0xabc"}]})
    )
    respx.post("https://api.sandbox.due.network/v1/vaults/sign").mock(
        side_effect=[
            httpx.Response(
                403,
                json={
                    "code": "ACTION_SIGNATURE_REQUIRED",
                    "data": {
                        "challengeIdentifier": "chid_sign_1",
                        "factors": {"Key": {"clientData": "eyJ0eXBlIjoia2V5LmdldCJ9"}},
                    },
                },
            ),
            httpx.Response(200, json={"hash": "0xabc", "signature": "0xsigned"}),
        ]
    )
    respx.post("https://api.sandbox.due.network/v1/transfer_intents/submit").mock(
        return_value=httpx.Response(200, json={"id": "ti_1", "status": "payment_submitted"})
    )

    tx1 = client.post(
        "/api/transfers",
        json={
            "quote_token": make_quote_jwt("800.00"),
            "recipient_id": rec["id"],
            "source_wallet_id": vault_wallet["id"],
            "external_id": "tx-vault-1",
        },
    )
    assert tx1.status_code == 201
    assert tx1.json()["execution_mode"] == "vault_submitted"
    assert tx1.json()["transfer"]["status"] == "payment_submitted"

    replay = client.post(
        "/api/transfers",
        json={
            "quote_token": make_quote_jwt("800.00"),
            "recipient_id": rec["id"],
            "source_wallet_id": vault_wallet["id"],
            "external_id": "tx-vault-1",
        },
    )
    assert replay.status_code == 201 and replay.json()["execution_mode"] == "idempotent_replay"

    over_daily = client.post(
        "/api/transfers",
        json={
            "quote_token": make_quote_jwt("800.00"),
            "recipient_id": rec["id"],
            "source_wallet_id": vault_wallet["id"],
            "external_id": "tx-over-daily",
        },
    )
    assert over_daily.status_code == 429
    assert over_daily.json()["detail"]["code"] == "daily_transfer_limit_exceeded"

    respx.post("https://api.sandbox.due.network/v1/transfers/tf_ext_1/funding_address").mock(
        return_value=httpx.Response(
            200,
            json={
                "details": {
                    "address": "0x3333333333333333333333333333333333333333",
                    "schema": "evm",
                }
            },
        )
    )
    tx2 = client.post(
        "/api/transfers",
        json={
            "quote_token": make_quote_jwt("200.00"),
            "recipient_id": rec["id"],
            "source_wallet_id": ext_wallet["id"],
            "external_id": "tx-ext-1",
        },
    )
    assert tx2.status_code == 201
    assert tx2.json()["execution_mode"] == "funding_address"
    assert (
        tx2.json()["funding_address"]["details"]["address"]
        == "0x3333333333333333333333333333333333333333"
    )
