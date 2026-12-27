import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.core.errors import DueAPIError
from app.db.compliance import list_user_rfis
from app.db.models import Transfer
from app.db.profiles import get_profile
from app.db.virtual_accounts import list_user_virtual_accounts
from app.db.wallets import list_user_wallets
from app.main import app
from app.services.transfers import upsert_transfer
from app.utils.jwt import decode_jwt_payload
from app.utils.money import format_decimal, parse_amount
from tests.conftest import TestEnv, make_quote_jwt, make_test_settings


@respx.mock
async def test_transfers_fees_limits_vault_external_fiat_and_replay(env: TestEnv) -> None:
    profile = await env.seed_profile(
        email="jane@example.com",
        due_account_id="acct_tf1",
        kyc_status="approved",
        tos_status="accepted",
        app_fee_bps=25,
        app_fee_amount=Decimal("1.5"),
    )
    env.set_user(profile.id, profile.email)

    rcp_1 = await env.seed_recipient(profile.id, due_recipient_id="rcp_due_1", is_active=True)
    rcp_inactive = await env.seed_recipient(
        profile.id, due_recipient_id="rcp_due_inact", is_active=False
    )
    w_vault = await env.seed_wallet(
        profile.id,
        kind="due_vault",
        due_wallet_id="wlt_v1",
        due_vault_key_id="key_v1",
        address="0x1111111111111111111111111111111111111111",
        is_primary=True,
    )
    w_ext = await env.seed_wallet(
        profile.id,
        kind="external",
        due_wallet_id="wlt_ext1",
        address="0x2222222222222222222222222222222222222222",
    )

    # Seed a failed transfer (excluded) and a >24h settled transfer (expired window)
    tx_failed = await env.seed_transfer(
        profile.id,
        due_transfer_id="tf_failed",
        direction="out",
        status="failed",
        usd_equivalent=Decimal("1400"),
    )
    tx_ancient = await env.seed_transfer(
        profile.id,
        due_transfer_id="tf_ancient",
        direction="out",
        status="settled",
        usd_equivalent=Decimal("1400"),
    )
    async with env.session_factory() as session:
        await session.execute(
            update(Transfer)
            .where(Transfer.id == tx_failed.id)
            .values(created_at=datetime.now(UTC) - timedelta(hours=1))
        )
        await session.execute(
            update(Transfer)
            .where(Transfer.id == tx_ancient.id)
            .values(created_at=datetime.now(UTC) - timedelta(hours=25))
        )
        await session.commit()

    est_route = respx.post("https://api.sandbox.due.network/v1/transfers/estimate").mock(
        return_value=httpx.Response(200, json={"fee": "1.50"})
    )
    respx.post("https://api.sandbox.due.network/v1/transfers/quote").mock(
        return_value=httpx.Response(200, json={"token": "q_tok_1"})
    )
    respx.post("https://api.due.network/fx/quote").mock(
        return_value=httpx.Response(200, json={"amountOut": "1100.00"})
    )

    with TestClient(app) as client:
        quote_payload = {
            "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "500.00"},
            "destination": {"rail": "sepa", "currency": "EUR"},
        }
        assert client.post("/api/transfers/estimate", json=quote_payload).status_code == 200
        est_body = json.loads(est_route.calls.last.request.content.decode("utf-8"))
        assert est_body["source"]["applicationFeeBps"] == 25
        assert est_body["source"]["applicationFeeAmount"] == "1.5"
        assert client.post("/api/transfers/quote", json=quote_payload).status_code == 200

        # Whitespace-only quote_token or external_id rejected with 422
        assert (
            client.post(
                "/api/transfers",
                json={
                    "quote_token": "              ",
                    "recipient_id": str(rcp_1.id),
                    "external_id": "ext-ws",
                },
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/transfers",
                json={
                    "quote_token": make_quote_jwt("100.00"),
                    "recipient_id": str(rcp_1.id),
                    "external_id": "   ",
                },
            ).status_code
            == 422
        )

        # Inactive recipient -> 404
        assert (
            client.post(
                "/api/transfers",
                json={
                    "quote_token": make_quote_jwt("100.00"),
                    "recipient_id": str(rcp_inactive.id),
                    "external_id": "ext-bad-rcp",
                },
            ).status_code
            == 404
        )

        # Per-tx USD limit via FX quote -> 400
        over_eur = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("1000.00", currency="EUR", rail="sepa"),
                "recipient_id": str(rcp_1.id),
                "external_id": "ext-eur-over",
            },
        )
        assert over_eur.status_code == 400
        assert over_eur.json()["detail"]["code"] == "transfer_exceeds_per_tx_limit"

        # Vault transfer (2 signables), external funding-address transfer, fiat transfer
        respx.post("https://api.sandbox.due.network/v1/transfers").mock(
            side_effect=[
                httpx.Response(
                    200,
                    json={
                        "id": "tf_vault_1",
                        "status": "awaiting_funds",
                        "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "400.00"},
                        "destination": {
                            "rail": "ach",
                            "currency": "USD",
                            "amount": "399.00",
                            "applicationFee": "1.00",
                        },
                    },
                ),
                httpx.Response(
                    200,
                    json={
                        "id": "tf_ext_1",
                        "status": "awaiting_funds",
                        "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "200.00"},
                        "destination": {"rail": "sepa", "currency": "EUR", "amount": "185.00"},
                    },
                ),
                httpx.Response(
                    200,
                    json={
                        "id": "tf_fiat_1",
                        "status": "awaiting_funds",
                        "source": {"rail": "sepa", "currency": "EUR", "amount": "200.00"},
                        "destination": {
                            "rail": "base-sepolia",
                            "currency": "USDC",
                            "amount": "215.00",
                        },
                        "transferInstructions": {"iban": "DE89DUE", "reference": "PAY123"},
                    },
                ),
            ]
        )
        respx.post("https://api.sandbox.due.network/v1/transfers/tf_vault_1/transfer_intent").mock(
            return_value=httpx.Response(
                200,
                json={"id": "ti_m1", "signables": [{"hash": "0xh1"}, {"hash": "0xh2"}]},
            )
        )
        respx.post("https://api.sandbox.due.network/v1/vaults/sign").mock(
            side_effect=[
                httpx.Response(200, json={"signature": "0xsig1"}),
                httpx.Response(200, json={"signature": "0xsig2"}),
            ]
        )
        respx.post("https://api.sandbox.due.network/v1/transfer_intents/submit").mock(
            return_value=httpx.Response(200, json={"id": "ti_m1", "status": "payment_submitted"})
        )
        respx.post("https://api.sandbox.due.network/v1/transfers/tf_ext_1/funding_address").mock(
            return_value=httpx.Response(200, json={"address": "0xfund_ext"})
        )

        r_vault = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("400.00"),
                "recipient_id": str(rcp_1.id),
                "source_wallet_id": str(w_vault.id),
                "external_id": "ext-vault-1",
            },
        )
        assert r_vault.status_code == 201
        assert r_vault.json()["execution_mode"] == "vault_submitted"
        assert r_vault.json()["transfer"]["amount"] == "400"
        assert r_vault.json()["transfer"]["app_fee"] == "1"

        # Idempotent replay on already-submitted transfer returns consistent 4 keys
        replay = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("400.00"),
                "recipient_id": str(rcp_1.id),
                "source_wallet_id": str(w_vault.id),
                "external_id": "ext-vault-1",
            },
        )
        assert replay.status_code == 201
        assert replay.json()["execution_mode"] == "idempotent_replay"
        assert set(replay.json().keys()) == {
            "transfer",
            "execution_mode",
            "funding_address",
            "transfer_instructions",
        }

        r_ext = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("200.00"),
                "recipient_id": str(rcp_1.id),
                "source_wallet_id": str(w_ext.id),
                "external_id": "ext-ext-1",
            },
        )
        assert r_ext.status_code == 201
        assert r_ext.json()["execution_mode"] == "funding_address"
        assert r_ext.json()["funding_address"]["address"] == "0xfund_ext"

        respx.post("https://api.due.network/fx/quote").mock(
            return_value=httpx.Response(200, json={"amountOut": "215.00"})
        )
        r_fiat = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("200.00", currency="EUR", rail="sepa"),
                "recipient_id": str(rcp_1.id),
                "external_id": "ext-fiat-1",
            },
        )
        assert r_fiat.status_code == 201
        assert r_fiat.json()["execution_mode"] == "fiat_instructions"

        # 24h daily limit exceeded (400 + 200 + 215 + 700 > 1500) -> 429
        r_daily = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("700.00"),
                "recipient_id": str(rcp_1.id),
                "external_id": "ext-daily-cap",
            },
        )
        assert r_daily.status_code == 429
        assert r_daily.json()["detail"]["code"] == "daily_transfer_limit_exceeded"

        # list_transfers(sync=True) resolves inbound external_sweep
        await env.seed_virtual_account(
            profile.id,
            wallet_id=w_ext.id,
            due_va_id="va_due_sync",
            due_va_key="k_sync",
            status="active",
        )
        respx.get("https://api.sandbox.due.network/v1/transfers").mock(
            return_value=httpx.Response(
                200,
                json=[
                    {
                        "id": "tf_in_sync",
                        "status": "settled",
                        "source": {
                            "virtualAccountId": "va_due_sync",
                            "rail": "ach",
                            "currency": "USD",
                            "amount": "75.00",
                        },
                        "destination": {
                            "rail": "base-sepolia",
                            "currency": "USDC",
                            "amount": "75.00",
                        },
                    },
                    {
                        "id": "tf_in_dst_va",
                        "status": "approved",
                        "source": {
                            "rail": "wire",
                            "currency": "USD",
                            "amount": "5500",
                        },
                        "destination": {
                            "virtualAccountId": "va_due_sync",
                            "rail": "bnb",
                            "currency": "USDT",
                            "amount": "5472.85",
                        },
                    },
                ],
            )
        )
        synced_tfs = client.get("/api/transfers?sync=true").json()["transfers"]
        in_row = next(t for t in synced_tfs if t["due_transfer_id"] == "tf_in_sync")
        assert in_row["direction"] == "in"
        assert in_row["wallet_id"] == str(w_ext.id)
        assert in_row["category"] == "external_sweep"

        dst_va_row = next(t for t in synced_tfs if t["due_transfer_id"] == "tf_in_dst_va")
        assert dst_va_row["direction"] == "in"
        assert dst_va_row["wallet_id"] == str(w_ext.id)
        assert dst_va_row["category"] == "external_sweep"


@respx.mock
async def test_missing_vault_key_returns_409(env: TestEnv) -> None:
    profile = await env.seed_profile(
        email="nokey@example.com",
        due_account_id="acct_nk",
        kyc_status="approved",
        tos_status="accepted",
    )
    env.set_user(profile.id, profile.email)
    rcp = await env.seed_recipient(profile.id, due_recipient_id="rcp_nk", is_active=True)
    w_no_key = await env.seed_wallet(
        profile.id,
        kind="due_vault",
        due_wallet_id="wlt_nk",
        due_vault_key_id=None,
        address="0x3333333333333333333333333333333333333333",
    )

    with TestClient(app) as client:
        res = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("100.00"),
                "recipient_id": str(rcp.id),
                "source_wallet_id": str(w_no_key.id),
                "external_id": "ext-nk",
            },
        )
        assert res.status_code == 409
        assert res.json()["detail"]["code"] == "vault_key_missing"


@respx.mock
async def test_opaque_quote_no_double_counting_and_no_replay_limit_bypass(env: TestEnv) -> None:
    """Review Focus #3: opaque quote avoids double-counting AND cannot bypass 429 on replay."""
    tight_settings = make_test_settings(
        max_transfer_usd=Decimal("5000"),
        daily_transfer_limit_usd=Decimal("1000"),
    )
    env._monkeypatch.setattr("app.services.transfers.get_settings", lambda: tight_settings)

    profile = await env.seed_profile(
        email="opaque@example.com",
        due_account_id="acct_opaque",
        kyc_status="approved",
        tos_status="accepted",
    )
    env.set_user(profile.id, profile.email)
    rcp = await env.seed_recipient(profile.id, due_recipient_id="rcp_opaque", is_active=True)
    w_vault = await env.seed_wallet(
        profile.id,
        kind="due_vault",
        due_wallet_id="wlt_opaque",
        due_vault_key_id="key_opaque",
        address="0x4444444444444444444444444444444444444444",
        is_primary=True,
    )

    respx.post("https://api.sandbox.due.network/v1/transfers").mock(
        side_effect=[
            httpx.Response(
                200,
                json={
                    "id": "tf_opaque_800",
                    "status": "awaiting_funds",
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "800.00"},
                    "destination": {"rail": "ach", "currency": "USD", "amount": "800.00"},
                },
            ),
            httpx.Response(
                200,
                json={
                    "id": "tf_opaque_1200",
                    "status": "awaiting_funds",
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "1200.00"},
                    "destination": {"rail": "ach", "currency": "USD", "amount": "1200.00"},
                },
            ),
        ]
    )
    respx.post("https://api.sandbox.due.network/v1/transfers/tf_opaque_800/transfer_intent").mock(
        return_value=httpx.Response(200, json={"id": "ti_800", "signables": [{"hash": "0xh800"}]})
    )
    respx.post("https://api.sandbox.due.network/v1/vaults/sign").mock(
        return_value=httpx.Response(200, json={"signature": "0xsig800"})
    )
    respx.post("https://api.sandbox.due.network/v1/transfer_intents/submit").mock(
        return_value=httpx.Response(200, json={"id": "ti_800", "status": "payment_submitted"})
    )
    respx.get("https://api.sandbox.due.network/v1/transfers/tf_opaque_1200").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "tf_opaque_1200",
                "status": "awaiting_funds",
                "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "1200.00"},
                "destination": {"rail": "ach", "currency": "USD", "amount": "1200.00"},
            },
        )
    )
    intent_1200_route = respx.post(
        "https://api.sandbox.due.network/v1/transfers/tf_opaque_1200/transfer_intent"
    ).mock(
        return_value=httpx.Response(200, json={"id": "ti_1200", "signables": [{"hash": "0xh1200"}]})
    )

    with TestClient(app) as client:
        # 1. Opaque non-JWT quote for $800 with $1000 daily limit SUCCEEDS (no double-counting!)
        ok_800 = client.post(
            "/api/transfers",
            json={
                "quote_token": "opaque_quote_token_12345",
                "recipient_id": str(rcp.id),
                "source_wallet_id": str(w_vault.id),
                "external_id": "ext-opaque-800",
            },
        )
        assert ok_800.status_code == 201
        assert ok_800.json()["execution_mode"] == "vault_submitted"

        # 2. Opaque non-JWT quote for $1200 fails 429 daily limit
        over_1200 = client.post(
            "/api/transfers",
            json={
                "quote_token": "opaque_quote_token_12345",
                "recipient_id": str(rcp.id),
                "source_wallet_id": str(w_vault.id),
                "external_id": "ext-opaque-1200",
            },
        )
        assert over_1200.status_code == 429
        assert over_1200.json()["detail"]["code"] == "daily_transfer_limit_exceeded"
        assert intent_1200_route.call_count == 0

        # 3. Retrying with exact same external_id MUST STILL fail 429 (no replay bypass!)
        retry_1200 = client.post(
            "/api/transfers",
            json={
                "quote_token": "opaque_quote_token_12345",
                "recipient_id": str(rcp.id),
                "source_wallet_id": str(w_vault.id),
                "external_id": "ext-opaque-1200",
            },
        )
        assert retry_1200.status_code == 429
        assert retry_1200.json()["detail"]["code"] == "daily_transfer_limit_exceeded"
        assert intent_1200_route.call_count == 0


@respx.mock
async def test_limit_rejected_opaque_blocks_funding_address_preserves_quota_and_cumulative_replay(
    env: TestEnv,
) -> None:
    """Rejected opaque transfers block funding_address, preserve quota, and block replay."""
    tight_settings = make_test_settings(
        max_transfer_usd=Decimal("5000"),
        daily_transfer_limit_usd=Decimal("1000"),
    )
    env._monkeypatch.setattr("app.services.transfers.get_settings", lambda: tight_settings)

    profile = await env.seed_profile(
        email="extlimit@example.com",
        due_account_id="acct_extlimit",
        kyc_status="approved",
        tos_status="accepted",
    )
    env.set_user(profile.id, profile.email)
    rcp = await env.seed_recipient(profile.id, due_recipient_id="rcp_extlimit", is_active=True)
    w_ext = await env.seed_wallet(
        profile.id,
        kind="external",
        due_wallet_id="wlt_extlimit",
        address="0x5555555555555555555555555555555555555555",
        is_primary=True,
    )

    respx.post("https://api.sandbox.due.network/v1/transfers").mock(
        side_effect=[
            httpx.Response(
                200,
                json={
                    "id": "tf_ext_1200",
                    "status": "awaiting_funds",
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "1200.00"},
                    "destination": {"rail": "ach", "currency": "USD", "amount": "1200.00"},
                },
            ),
            httpx.Response(
                200,
                json={
                    "id": "tf_ext_800",
                    "status": "awaiting_funds",
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "800.00"},
                    "destination": {"rail": "ach", "currency": "USD", "amount": "800.00"},
                },
            ),
            httpx.Response(
                200,
                json={
                    "id": "tf_ext_300",
                    "status": "awaiting_funds",
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "300.00"},
                    "destination": {"rail": "ach", "currency": "USD", "amount": "300.00"},
                },
            ),
            httpx.Response(
                200,
                json={
                    "id": "tf_ext_100",
                    "status": "awaiting_funds",
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "100.00"},
                    "destination": {"rail": "ach", "currency": "USD", "amount": "100.00"},
                },
            ),
        ]
    )
    fund_1200 = respx.post(
        "https://api.sandbox.due.network/v1/transfers/tf_ext_1200/funding_address"
    ).mock(return_value=httpx.Response(200, json={"address": "0xshould_never_issue"}))
    fund_300 = respx.post(
        "https://api.sandbox.due.network/v1/transfers/tf_ext_300/funding_address"
    ).mock(return_value=httpx.Response(200, json={"address": "0xshould_never_issue_300"}))
    respx.post("https://api.sandbox.due.network/v1/transfers/tf_ext_800/funding_address").mock(
        return_value=httpx.Response(200, json={"address": "0xfund_800"})
    )
    respx.post("https://api.sandbox.due.network/v1/transfers/tf_ext_100/funding_address").mock(
        return_value=httpx.Response(200, json={"address": "0xfund_100"})
    )

    with TestClient(app) as client:
        # 1. $1200 opaque transfer fails 429 and is marked limit_rejected
        r_1200 = client.post(
            "/api/transfers",
            json={
                "quote_token": "opaque_quote_token_12345",
                "recipient_id": str(rcp.id),
                "source_wallet_id": str(w_ext.id),
                "external_id": "ext-rej-1200",
            },
        )
        assert r_1200.status_code == 429
        assert r_1200.json()["detail"]["code"] == "daily_transfer_limit_exceeded"
        assert fund_1200.call_count == 0

        listed = client.get("/api/transfers?sync=false").json()["transfers"]
        rej_1200_row = next(t for t in listed if t["due_transfer_id"] == "tf_ext_1200")
        assert rej_1200_row["status"] == "limit_rejected"

        # 2. Cannot bypass limit via POST /api/transfers/{id}/funding-address
        bypass_1200 = client.post(f"/api/transfers/{rej_1200_row['id']}/funding-address")
        assert bypass_1200.status_code == 429
        assert bypass_1200.json()["detail"]["code"] == "daily_transfer_limit_exceeded"
        assert fund_1200.call_count == 0

        # 3. Replay with same external_id still fails 429
        replay_1200 = client.post(
            "/api/transfers",
            json={
                "quote_token": "opaque_quote_token_12345",
                "recipient_id": str(rcp.id),
                "source_wallet_id": str(w_ext.id),
                "external_id": "ext-rej-1200",
            },
        )
        assert replay_1200.status_code == 429
        assert fund_1200.call_count == 0

        # 4. Rejected $1200 did NOT poison 24h quota -> legitimate $800 succeeds!
        r_800 = client.post(
            "/api/transfers",
            json={
                "quote_token": "opaque_quote_token_12345",
                "recipient_id": str(rcp.id),
                "source_wallet_id": str(w_ext.id),
                "external_id": "ext-ok-800",
            },
        )
        assert r_800.status_code == 201
        assert r_800.json()["execution_mode"] == "funding_address"

        # 5. Cumulative case: $300 (individually <= $1000, but 800 + 300 > 1000) fails 429
        r_300 = client.post(
            "/api/transfers",
            json={
                "quote_token": "opaque_quote_token_12345",
                "recipient_id": str(rcp.id),
                "source_wallet_id": str(w_ext.id),
                "external_id": "ext-cumul-300",
            },
        )
        assert r_300.status_code == 429
        assert r_300.json()["detail"]["code"] == "daily_transfer_limit_exceeded"
        assert fund_300.call_count == 0

        listed2 = client.get("/api/transfers?sync=false").json()["transfers"]
        rej_300_row = next(t for t in listed2 if t["due_transfer_id"] == "tf_ext_300")
        assert rej_300_row["status"] == "limit_rejected"

        # 6. Cumulative rejected transfer cannot fetch funding_address or bypass on replay
        assert client.post(f"/api/transfers/{rej_300_row['id']}/funding-address").status_code == 429
        replay_300 = client.post(
            "/api/transfers",
            json={
                "quote_token": "opaque_quote_token_12345",
                "recipient_id": str(rcp.id),
                "source_wallet_id": str(w_ext.id),
                "external_id": "ext-cumul-300",
            },
        )
        assert replay_300.status_code == 429
        assert fund_300.call_count == 0

        # 7. Remaining $200 quota is intact -> legitimate $100 succeeds!
        r_100 = client.post(
            "/api/transfers",
            json={
                "quote_token": "opaque_quote_token_12345",
                "recipient_id": str(rcp.id),
                "source_wallet_id": str(w_ext.id),
                "external_id": "ext-ok-100",
            },
        )
        assert r_100.status_code == 201
        assert r_100.json()["funding_address"] == {"address": "0xfund_100"}


async def test_invalid_uuid_path_params_return_422(env: TestEnv) -> None:
    """Review Focus #4: non-UUID resource path parameters fail fast with 422."""
    profile = await env.seed_profile(
        email="uuidcheck@example.com",
        due_account_id="acct_uuid",
        kyc_status="approved",
        tos_status="accepted",
    )
    env.set_user(profile.id, profile.email)

    with TestClient(app) as client:
        assert client.get("/api/wallets/bad/balance").status_code == 422
        assert client.get("/api/virtual-accounts/bad").status_code == 422
        assert client.get("/api/virtual-accounts/bad/micro-deposits").status_code == 422
        assert client.get("/api/recipients/bad").status_code == 422
        assert client.delete("/api/recipients/bad").status_code == 422
        assert client.get("/api/transfers/bad").status_code == 422
        assert client.post("/api/transfers/bad/funding-address").status_code == 422
        assert client.get("/api/transfers/bad/information-requests").status_code == 422


@respx.mock
async def test_transfer_replay_resumes_vault_and_409_uses_external_id_param(env: TestEnv) -> None:
    profile = await env.seed_profile(
        email="jane@example.com",
        due_account_id="acct_tr_res",
        kyc_status="approved",
        tos_status="accepted",
    )
    env.set_user(profile.id, profile.email)
    rcp = await env.seed_recipient(profile.id, due_recipient_id="rcp_due_1", is_active=True)
    w_v1 = await env.seed_wallet(
        profile.id,
        kind="due_vault",
        due_wallet_id="wlt_v1",
        due_vault_key_id="key_v1",
        address="0x1111111111111111111111111111111111111111",
    )
    respx.post("https://api.sandbox.due.network/v1/transfers").mock(
        side_effect=[
            httpx.Response(
                200,
                json={
                    "id": "tf_resume_1",
                    "status": "awaiting_funds",
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "25.00"},
                    "destination": {"rail": "ach", "currency": "USD", "amount": "24.50"},
                },
            ),
            httpx.Response(409, json={"code": "err_transfer_external_id_exists", "message": "dup"}),
        ]
    )
    respx.post("https://api.sandbox.due.network/v1/transfers/tf_resume_1/transfer_intent").mock(
        side_effect=[
            httpx.Response(500, json={"message": "transient error"}),
            httpx.Response(200, json={"id": "ti_1", "signables": [{"hash": "0xh1"}]}),
        ]
    )
    respx.get("https://api.sandbox.due.network/v1/transfers/tf_resume_1").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "tf_resume_1",
                "status": "awaiting_funds",
                "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "25.00"},
                "destination": {"rail": "ach", "currency": "USD", "amount": "24.50"},
            },
        )
    )
    respx.post("https://api.sandbox.due.network/v1/vaults/sign").mock(
        return_value=httpx.Response(200, json={"signature": "0xsig"})
    )
    respx.post("https://api.sandbox.due.network/v1/transfer_intents/submit").mock(
        return_value=httpx.Response(200, json={"id": "ti_1", "status": "payment_submitted"})
    )
    list_tf_route = respx.get("https://api.sandbox.due.network/v1/transfers").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": "tf_409_ok",
                    "externalId": "ext-409",
                    "status": "awaiting_funds",
                    "source": {"rail": "sepa", "currency": "EUR", "amount": "50.00"},
                    "destination": {"rail": "base-sepolia", "currency": "USDC", "amount": "54.00"},
                }
            ],
        )
    )
    respx.post("https://api.due.network/fx/quote").mock(
        return_value=httpx.Response(200, json={"amountOut": "54.00"})
    )

    with TestClient(app) as client:
        assert (
            client.post(
                "/api/transfers",
                json={
                    "quote_token": make_quote_jwt("25.00"),
                    "recipient_id": str(rcp.id),
                    "source_wallet_id": str(w_v1.id),
                    "external_id": "ext-resume",
                },
            ).status_code
            == 500
        )
        replayed = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("25.00"),
                "recipient_id": str(rcp.id),
                "source_wallet_id": str(w_v1.id),
                "external_id": "ext-resume",
            },
        )
        assert replayed.status_code == 201
        assert replayed.json()["execution_mode"] == "vault_submitted"

        rec_409 = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("50.00", currency="EUR", rail="sepa"),
                "recipient_id": str(rcp.id),
                "external_id": "ext-409",
            },
        )
        assert rec_409.status_code == 201
        assert dict(list_tf_route.calls.last.request.url.params) == {"externalId": "ext-409"}


async def test_parse_amount_decode_jwt_and_upsert_transfer_unit(env: TestEnv) -> None:
    profile = await env.seed_profile(email="unit@example.com")

    assert format_decimal(parse_amount("10.555")) == "10.555"
    assert format_decimal(parse_amount("1000")) == "1000"
    assert format_decimal(parse_amount("1.5")) == "1.5"
    assert format_decimal(parse_amount("0.000001")) == "0.000001"
    assert format_decimal(parse_amount("0")) == "0"
    assert format_decimal(parse_amount(None)) == "0"
    with pytest.raises(DueAPIError) as neg_amt:
        parse_amount("-5")
    assert neg_amt.value.status_code == 400
    with pytest.raises(DueAPIError) as bad_amt:
        parse_amount("NaN")
    assert bad_amt.value.status_code == 400

    assert decode_jwt_payload("not-a-jwt") == {}
    assert decode_jwt_payload("a.!!!.c") == {}
    assert decode_jwt_payload("a.bm90LWpzb24.c") == {}

    await upsert_transfer(
        profile.id,
        {
            "id": "tf_cat_1",
            "status": "awaiting_funds",
            "fxRate": "not-a-decimal",
            "source": {"currency": "USD", "amount": "100.00"},
            "destination": {"currency": "USDC", "amount": "100.00"},
        },
        direction="in",
        category="external_sweep",
    )
    updated = await upsert_transfer(
        profile.id,
        {
            "id": "tf_cat_1",
            "status": "settled",
            "fxRate": "150.25",
            "source": {"currency": "USD"},
            "destination": {"currency": "JPY", "amount": "15000"},
        },
        direction="in",
    )
    assert updated.category == "external_sweep"
    assert updated.currency == "JPY"
    assert format_decimal(updated.amount) == "15000"
    assert updated.fx_rate == Decimal("150.25")


@respx.mock
async def test_get_funding_address_and_list_transfers_preloaded_sweep_map(env: TestEnv) -> None:
    profile = await env.seed_profile(
        email="jane@example.com",
        due_account_id="acct_tf_mix",
        kyc_status="approved",
        tos_status="accepted",
    )
    other = await env.seed_profile(
        email="other@example.com",
        due_account_id="acct_tf_other",
        kyc_status="approved",
        tos_status="accepted",
    )
    env.set_user(profile.id, profile.email)

    w_ext = await env.seed_wallet(profile.id, kind="external", address="0x" + "1" * 40)
    w_vault = await env.seed_wallet(profile.id, kind="due_vault", address="0x" + "2" * 40)
    w_other = await env.seed_wallet(other.id, kind="external", address="0x" + "3" * 40)

    await env.seed_virtual_account(
        profile.id, wallet_id=w_ext.id, due_va_id="va_due_ext_1", due_va_key="k_ext_1"
    )
    await env.seed_virtual_account(
        profile.id, wallet_id=w_vault.id, due_va_id="va_due_vault_1", due_va_key="k_vault_1"
    )
    await env.seed_virtual_account(
        other.id, wallet_id=w_other.id, due_va_id="va_due_other_1", due_va_key="k_other_1"
    )

    tx_owned = await env.seed_transfer(
        profile.id, due_transfer_id="tf_due_fund_1", direction="out", status="awaiting_funds"
    )
    tx_no_due = await env.seed_transfer(
        profile.id, due_transfer_id="", direction="out", status="awaiting_funds"
    )
    tx_other = await env.seed_transfer(
        other.id, due_transfer_id="tf_due_other", direction="out", status="awaiting_funds"
    )

    profile_reads = 0
    va_queries = 0
    wallet_queries = 0

    async def spy_get_profile(user_id: UUID):
        nonlocal profile_reads
        profile_reads += 1
        return await get_profile(user_id)

    async def spy_list_vas(user_id: UUID):
        nonlocal va_queries
        va_queries += 1
        return await list_user_virtual_accounts(user_id)

    async def spy_list_wallets(user_id: UUID):
        nonlocal wallet_queries
        wallet_queries += 1
        return await list_user_wallets(user_id)

    env._monkeypatch.setattr("app.core.auth.get_profile", spy_get_profile)
    env._monkeypatch.setattr("app.services.transfers.list_user_virtual_accounts", spy_list_vas)
    env._monkeypatch.setattr("app.services.transfers.list_user_wallets", spy_list_wallets)

    respx.post("https://api.sandbox.due.network/v1/transfers/tf_due_fund_1/funding_address").mock(
        return_value=httpx.Response(200, json={"address": "0xfund_direct", "chain": "base"})
    )
    respx.get("https://api.sandbox.due.network/v1/transfers/tf_due_fund_1").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "tf_due_fund_1",
                "source": {"amount": "100"},
                "destination": {"amount": "77.04"},
            },
        )
    )
    respx.get("https://api.sandbox.due.network/v1/transfers").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": "tf_in_ext",
                    "status": "settled",
                    "source": {
                        "virtualAccountId": "va_due_ext_1",
                        "currency": "USD",
                        "amount": "50",
                    },
                    "destination": {"rail": "base-sepolia", "currency": "USDC", "amount": "50"},
                },
                {
                    "id": "tf_in_vault",
                    "status": "settled",
                    "source": {
                        "virtualAccountId": "va_due_vault_1",
                        "currency": "USD",
                        "amount": "80",
                    },
                    "destination": {"rail": "base-sepolia", "currency": "USDC", "amount": "80"},
                },
                {
                    "id": "tf_in_other_tenant",
                    "status": "settled",
                    "source": {
                        "virtualAccountId": "va_due_other_1",
                        "currency": "USD",
                        "amount": "90",
                    },
                    "destination": {"rail": "base-sepolia", "currency": "USDC", "amount": "90"},
                },
                {
                    "id": "tf_out_sync",
                    "status": "processing",
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "20"},
                    "destination": {"rail": "ach", "currency": "USD", "amount": "20"},
                },
            ],
        )
    )

    with TestClient(app) as client:
        ok_fund = client.post(f"/api/transfers/{tx_owned.id}/funding-address")
        assert ok_fund.status_code == 200
        assert ok_fund.json() == {
            "address": "0xfund_direct",
            "chain": "base",
            "source_amount": "100",
            "destination_amount": "77.04",
        }
        assert profile_reads == 1

        unowned_fund = client.post(f"/api/transfers/{tx_other.id}/funding-address")
        assert unowned_fund.status_code == 404
        assert unowned_fund.json()["detail"]["code"] == "transfer_not_found"

        missing_due_fund = client.post(f"/api/transfers/{tx_no_due.id}/funding-address")
        assert missing_due_fund.status_code == 409
        assert missing_due_fund.json()["detail"]["code"] == "missing_due_transfer_id"

        synced = client.get("/api/transfers?sync=true").json()["transfers"]
        by_due_id = {t["due_transfer_id"]: t for t in synced}
        assert by_due_id["tf_in_ext"]["direction"] == "in"
        assert by_due_id["tf_in_ext"]["wallet_id"] == str(w_ext.id)
        assert by_due_id["tf_in_ext"]["category"] == "external_sweep"

        assert by_due_id["tf_in_vault"]["direction"] == "in"
        assert by_due_id["tf_in_vault"]["wallet_id"] == str(w_vault.id)
        assert by_due_id["tf_in_vault"].get("category") != "external_sweep"

        # Another user's VA must not match profile's preloaded sweep map
        assert by_due_id["tf_in_other_tenant"]["direction"] == "in"
        assert by_due_id["tf_in_other_tenant"].get("wallet_id") is None
        assert by_due_id["tf_in_other_tenant"].get("category") != "external_sweep"

        assert by_due_id["tf_out_sync"]["direction"] == "out"
        assert by_due_id["tf_out_sync"].get("wallet_id") is None

        # Preload executes at most 1 virtual_accounts and 1 wallets query across all transfers
        assert va_queries == 1
        assert wallet_queries == 1


@respx.mock
async def test_transfer_information_requests(env: TestEnv) -> None:
    profile = await env.seed_profile(
        email="jane@example.com",
        due_account_id="acct_rfi_1",
        kyc_status="approved",
        tos_status="accepted",
    )
    env.set_user(profile.id, profile.email)
    tx_held = await env.seed_transfer(
        profile.id, due_transfer_id="tf_held_1", direction="out", status="manual_review"
    )
    tx_onchain = await env.seed_transfer(
        profile.id, due_transfer_id="txn_chain_1", direction="in", status="payment_processed"
    )

    respx.get("https://api.sandbox.due.network/v1/transfers/tf_held_1/information_requests").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": "ir_tf_1",
                    "kind": "due_diligence",
                    "status": "requested",
                    "reason": "Provide invoice for shipment",
                    "submissionId": "ksub_tf_1",
                    "submission": {"id": "ksub_tf_1", "status": "open"},
                    "createdAt": "2026-12-17T22:00:00Z",
                }
            ],
        )
    )

    with TestClient(app) as client:
        r_ok = client.get(f"/api/transfers/{tx_held.id}/information-requests")
        assert r_ok.status_code == 200
        assert r_ok.json() == {
            "information_requests": [
                {
                    "id": "ir_tf_1",
                    "kind": "due_diligence",
                    "status": "requested",
                    "reason": "Provide invoice for shipment",
                    "preset_code": None,
                    "submission_id": "ksub_tf_1",
                    "submission_status": "open",
                    "created_at": "2026-12-17T22:00:00Z",
                }
            ]
        }

        rfis = await list_user_rfis(profile.id)
        assert len(rfis) == 1
        assert rfis[0].due_rfi_id == "ir_tf_1"

        r_txn = client.get(f"/api/transfers/{tx_onchain.id}/information-requests")
        assert r_txn.status_code == 200
        assert r_txn.json() == {"information_requests": []}

        r_missing = client.get(f"/api/transfers/{uuid4()}/information-requests")
        assert r_missing.status_code == 404


@respx.mock
async def test_transient_db_error_during_limit_check_does_not_mark_limit_rejected(
    env: TestEnv,
) -> None:
    tight_settings = make_test_settings(
        max_transfer_usd=Decimal("5000"),
        daily_transfer_limit_usd=Decimal("1000"),
    )
    env._monkeypatch.setattr("app.services.transfers.get_settings", lambda: tight_settings)

    profile = await env.seed_profile(
        email="transient@example.com",
        due_account_id="acct_transient",
        kyc_status="approved",
        tos_status="accepted",
    )
    env.set_user(profile.id, profile.email)
    rcp = await env.seed_recipient(profile.id, due_recipient_id="rcp_transient", is_active=True)
    w_ext = await env.seed_wallet(
        profile.id,
        kind="external",
        due_wallet_id="wlt_transient",
        address="0x6666666666666666666666666666666666666666",
        is_primary=True,
    )

    respx.post("https://api.sandbox.due.network/v1/transfers").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "tf_transient_db",
                "status": "awaiting_funds",
                "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "100.00"},
                "destination": {"rail": "ach", "currency": "USD", "amount": "100.00"},
            },
        )
    )

    async def _db_down(*_args: object, **_kwargs: object) -> object:
        raise DueAPIError(503, "database_unavailable", "Database is temporarily unavailable.")

    env._monkeypatch.setattr("app.services.transfers.list_user_outbound_transfers_since", _db_down)

    with TestClient(app) as client:
        res = client.post(
            "/api/transfers",
            json={
                "quote_token": "opaque_quote_token_12345",
                "recipient_id": str(rcp.id),
                "source_wallet_id": str(w_ext.id),
                "external_id": "ext-transient-db",
            },
        )
        assert res.status_code == 503
        assert res.json()["detail"]["code"] == "database_unavailable"

        listed = client.get("/api/transfers?sync=false").json()["transfers"]
        row = next(t for t in listed if t["due_transfer_id"] == "tf_transient_db")
        assert row["status"] == "awaiting_funds"
