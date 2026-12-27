from __future__ import annotations

from decimal import Decimal

import httpx
import respx
from fastapi.testclient import TestClient

from app.core.errors import ServiceUnavailableError
from app.services.transfers import TransferService
from tests.conftest import DUE_SANDBOX_URL, SAMPLE_ADDRESS, TestEnv, make_quote_jwt


@respx.mock
async def test_recipients_crud_case_normalized_validation_and_double_delete(
    env: TestEnv, client: TestClient
) -> None:
    user = await env.seed_profile(email="rcp@example.com", due_account_id="acct_rcp")
    env.set_user(user.id, user.email)

    # Uppercase " BANK_US " cannot bypass BankUSRail validation
    bypass_attempt = client.post(
        "/api/recipients",
        json={"name": "Bad US", "details": {"schema": " BANK_US ", "accountNumber": "123"}},
    )
    assert bypass_attempt.status_code == 422

    respx.post(f"{DUE_SANDBOX_URL}/v1/recipients").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "rcp_due_us",
                "label": "US Vendor",
                "isExternal": True,
                "isActive": True,
                "details": {
                    "schema": "bank_us",
                    "routingNumber": "021000021",
                    "accountNumber": "99887766",
                    "beneficiaryAddress": SAMPLE_ADDRESS,
                },
            },
        )
    )
    respx.delete(f"{DUE_SANDBOX_URL}/v1/recipients/rcp_due_us").mock(
        return_value=httpx.Response(204)
    )

    created = client.post(
        "/api/recipients",
        json={
            "name": "US Vendor",
            "details": {
                "schema": "BANK_US",
                "routingNumber": "021000021",
                "accountNumber": "99887766",
                "beneficiaryAddress": SAMPLE_ADDRESS,
            },
        },
    )
    assert created.status_code == 200
    rcp_id = created.json()["id"]
    assert created.json()["schema"] == "bank_us"

    # First delete succeeds; second delete returns 404 (never calls Due again)
    assert client.delete(f"/api/recipients/{rcp_id}").status_code == 200
    assert client.delete(f"/api/recipients/{rcp_id}").status_code == 404
    assert client.get("/api/recipients/not-a-uuid").status_code == 422


@respx.mock
async def test_transfers_vault_external_fiat_and_invalid_uuid(
    env: TestEnv, client: TestClient
) -> None:
    user = await env.seed_profile(email="tf@example.com", due_account_id="acct_tf")
    vault_w = await env.seed_wallet(
        user.id, kind="due_vault", due_wallet_id="wlt_v", due_vault_key_id="k_v", is_primary=True
    )
    ext_w = await env.seed_wallet(
        user.id, kind="external", due_wallet_id="wlt_e", address="0x" + "2" * 40, is_primary=False
    )
    rcp = await env.seed_recipient(user.id, due_recipient_id="rcp_due_1")
    env.set_user(user.id, user.email)

    respx.post(f"{DUE_SANDBOX_URL}/v1/transfers").mock(
        side_effect=[
            httpx.Response(
                200,
                json={
                    "id": "tf_v1",
                    "status": "awaiting_funds",
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "200.00"},
                    "destination": {
                        "rail": "ach",
                        "currency": "USD",
                        "amount": "199.00",
                        "applicationFee": "1.00",
                    },
                },
            ),
            httpx.Response(
                200,
                json={
                    "id": "tf_e1",
                    "status": "awaiting_funds",
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "100.00"},
                    "destination": {"rail": "sepa", "currency": "EUR", "amount": "90.00"},
                },
            ),
            httpx.Response(
                200,
                json={
                    "id": "tf_f1",
                    "status": "awaiting_funds",
                    "source": {"rail": "ach", "currency": "USD", "amount": "100.00"},
                    "destination": {"rail": "base-sepolia", "currency": "USDC", "amount": "100.00"},
                    "transferInstructions": {"reference": "PAY-1"},
                },
            ),
        ]
    )
    respx.post(f"{DUE_SANDBOX_URL}/v1/transfers/tf_v1/transfer_intent").mock(
        return_value=httpx.Response(200, json={"id": "ti_1", "signables": [{"hash": "0xh1"}]})
    )
    respx.post(f"{DUE_SANDBOX_URL}/v1/vaults/sign").mock(
        return_value=httpx.Response(200, json={"signature": "0xsig1"})
    )
    respx.post(f"{DUE_SANDBOX_URL}/v1/transfer_intents/submit").mock(
        return_value=httpx.Response(200, json={"id": "ti_1", "status": "payment_submitted"})
    )
    respx.post(f"{DUE_SANDBOX_URL}/v1/transfers/tf_e1/funding_address").mock(
        return_value=httpx.Response(200, json={"address": "0xfund1"})
    )

    r_vault = client.post(
        "/api/transfers",
        json={
            "quote_token": make_quote_jwt("200.00"),
            "recipient_id": str(rcp.id),
            "source_wallet_id": str(vault_w.id),
            "external_id": "ext-v1",
        },
    )
    assert r_vault.status_code == 201
    assert r_vault.json()["execution_mode"] == "vault_submitted"
    assert r_vault.json()["transfer"]["app_fee"] == "1"

    # Idempotent replay on already submitted transfer
    replay = client.post(
        "/api/transfers",
        json={
            "quote_token": make_quote_jwt("200.00"),
            "recipient_id": str(rcp.id),
            "source_wallet_id": str(vault_w.id),
            "external_id": "ext-v1",
        },
    )
    assert replay.status_code == 201
    assert replay.json()["execution_mode"] == "idempotent_replay"

    r_ext = client.post(
        "/api/transfers",
        json={
            "quote_token": make_quote_jwt("100.00"),
            "recipient_id": str(rcp.id),
            "source_wallet_id": str(ext_w.id),
            "external_id": "ext-e1",
        },
    )
    assert r_ext.status_code == 201
    assert r_ext.json()["execution_mode"] == "funding_address"

    r_fiat = client.post(
        "/api/transfers",
        json={
            "quote_token": make_quote_jwt("100.00", currency="USD", rail="ach"),
            "recipient_id": str(rcp.id),
            "external_id": "ext-f1",
        },
    )
    assert r_fiat.status_code == 201
    assert r_fiat.json()["execution_mode"] == "fiat_instructions"
    assert client.get("/api/transfers/not-a-uuid").status_code == 422


@respx.mock
async def test_opaque_quote_no_double_counting_no_replay_or_funding_bypass_and_no_quota_poisoning(
    env: TestEnv, client: TestClient
) -> None:
    env.patch_settings(max_transfer_usd=Decimal("1000"), daily_transfer_limit_usd=Decimal("1000"))
    user = await env.seed_profile(email="limits@example.com", due_account_id="acct_lim")
    ext_w = await env.seed_wallet(
        user.id, kind="external", due_wallet_id="wlt_e", address="0x" + "2" * 40
    )
    rcp = await env.seed_recipient(user.id, due_recipient_id="rcp_lim")
    env.set_user(user.id, user.email)

    respx.post(f"{DUE_SANDBOX_URL}/v1/transfers").mock(
        side_effect=[
            httpx.Response(
                200,
                json={
                    "id": "tf_800",
                    "status": "awaiting_funds",
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "800"},
                    "destination": {"rail": "ach", "currency": "USD", "amount": "800"},
                },
            ),
            httpx.Response(
                200,
                json={
                    "id": "tf_300",
                    "status": "awaiting_funds",
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "300"},
                    "destination": {"rail": "ach", "currency": "USD", "amount": "300"},
                },
            ),
            httpx.Response(
                200,
                json={
                    "id": "tf_100",
                    "status": "awaiting_funds",
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "100"},
                    "destination": {"rail": "ach", "currency": "USD", "amount": "100"},
                },
            ),
        ]
    )
    funding_route = respx.post(
        url__regex=rf"{DUE_SANDBOX_URL}/v1/transfers/[^/]+/funding_address"
    ).mock(return_value=httpx.Response(200, json={"address": "0xfund_ok"}))

    # 1. $800 opaque quote under $1000 daily limit MUST succeed (no double-counting $800+$800)
    ok_800 = client.post(
        "/api/transfers",
        json={
            "quote_token": "opaque_quote_token_800",
            "recipient_id": str(rcp.id),
            "source_wallet_id": str(ext_w.id),
            "external_id": "ext-opaque-800",
        },
    )
    assert ok_800.status_code == 201
    assert funding_route.call_count == 1

    # 2. $300 opaque quote exceeds daily limit (800 + 300 > 1000) -> 429 & limit_rejected
    over_300 = client.post(
        "/api/transfers",
        json={
            "quote_token": "opaque_quote_token_300",
            "recipient_id": str(rcp.id),
            "source_wallet_id": str(ext_w.id),
            "external_id": "ext-opaque-300",
        },
    )
    assert over_300.status_code == 429

    # 3. Replaying same external_id STILL fails 429 (no replay bypass!)
    replay_300 = client.post(
        "/api/transfers",
        json={
            "quote_token": "opaque_quote_token_300",
            "recipient_id": str(rcp.id),
            "source_wallet_id": str(ext_w.id),
            "external_id": "ext-opaque-300",
        },
    )
    assert replay_300.status_code == 429

    # 4. Calling /funding-address directly on the limit_rejected transfer ALSO fails 429
    listed = client.get("/api/transfers?sync=false").json()["transfers"]
    rejected_tx = next(t for t in listed if t["external_id"] == "ext-opaque-300")
    assert rejected_tx["status"] == "limit_rejected"
    assert client.post(f"/api/transfers/{rejected_tx['id']}/funding-address").status_code == 429
    assert funding_route.call_count == 1

    # 5. Rejected $300 does NOT poison 24h quota: next $100 (800 + 100 <= 1000) succeeds!
    ok_100 = client.post(
        "/api/transfers",
        json={
            "quote_token": "opaque_quote_token_100",
            "recipient_id": str(rcp.id),
            "source_wallet_id": str(ext_w.id),
            "external_id": "ext-opaque-100",
        },
    )
    assert ok_100.status_code == 201


@respx.mock
async def test_transient_db_error_does_not_mark_limit_rejected(
    env: TestEnv, client: TestClient
) -> None:
    user = await env.seed_profile(email="transient@example.com", due_account_id="acct_tr")
    rcp = await env.seed_recipient(user.id, due_recipient_id="rcp_tr")
    env.set_user(user.id, user.email)

    respx.post(f"{DUE_SANDBOX_URL}/v1/transfers").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "tf_tr_503",
                "status": "awaiting_funds",
                "source": {"rail": "ach", "currency": "USD", "amount": "50"},
                "destination": {"rail": "base-sepolia", "currency": "USDC", "amount": "50"},
            },
        )
    )

    async def boom(*_args: object, **_kwargs: object) -> None:
        raise ServiceUnavailableError("database_unavailable", "Database unavailable")

    env.monkeypatch.setattr(TransferService, "_check_transfer_limits", boom)
    res = client.post(
        "/api/transfers",
        json={
            "quote_token": "opaque_quote_503",
            "recipient_id": str(rcp.id),
            "external_id": "ext-503",
        },
    )
    assert res.status_code == 503
    rows = client.get("/api/transfers?sync=false").json()["transfers"]
    assert rows[0]["status"] == "awaiting_funds"


@respx.mock
async def test_transfer_sync_inbound_sweep_and_rfis(env: TestEnv, client: TestClient) -> None:
    user = await env.seed_profile(email="sweep@example.com", due_account_id="acct_sw")
    ext_w = await env.seed_wallet(
        user.id, kind="external", due_wallet_id="wlt_sw", address="0x" + "4" * 40
    )
    await env.seed_virtual_account(user.id, wallet_id=ext_w.id, due_va_id="va_sw_1")
    held = await env.seed_transfer(user.id, due_transfer_id="tf_held_1", status="manual_review")
    env.set_user(user.id, user.email)

    respx.get(f"{DUE_SANDBOX_URL}/v1/transfers").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": "tf_in_1",
                    "status": "settled",
                    "source": {
                        "virtualAccountId": "va_sw_1",
                        "rail": "ach",
                        "currency": "USD",
                        "amount": "75",
                    },
                    "destination": {"rail": "base-sepolia", "currency": "USDC", "amount": "75"},
                }
            ],
        )
    )
    synced = client.get("/api/transfers?sync=true").json()["transfers"]
    in_row = next(t for t in synced if t["due_transfer_id"] == "tf_in_1")
    assert in_row["direction"] == "in"
    assert in_row["wallet_id"] == str(ext_w.id)
    assert in_row["category"] == "external_sweep"

    respx.get(f"{DUE_SANDBOX_URL}/v1/transfers/tf_held_1/information_requests").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": "ir_tf_1",
                    "kind": "due_diligence",
                    "status": "requested",
                    "reason": "Provide invoice",
                    "submission": {"id": "ksub_tf_1", "status": "open"},
                }
            ],
        )
    )
    rfis = client.get(f"/api/transfers/{held.id}/information-requests")
    assert rfis.status_code == 200
    assert rfis.json()["information_requests"][0]["submission_id"] == "ksub_tf_1"
