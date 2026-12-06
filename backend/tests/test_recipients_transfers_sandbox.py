import json
from datetime import UTC, datetime, timedelta

import httpx
import respx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app
from tests.conftest import make_quote_jwt


@respx.mock
def test_recipients_crud_sync_and_isolation(env) -> None:
    env.set_user("user-1", "jane@example.com")
    env.seed_profile(due_account_id="acct_r1", kyc_status="approved", tos_status="accepted")

    respx.post("https://api.sandbox.due.network/v1/recipients").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "rcp_due_1",
                "label": "Freight Partner Ltd",
                "isExternal": True,
                "isActive": True,
                "details": {"schema": "bank_sepa", "IBAN": "DE890001"},
            },
        )
    )
    respx.get("https://api.sandbox.due.network/v1/recipients").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": "rcp_due_2",
                    "name": "Port Vendor",
                    "isExternal": True,
                    "isActive": True,
                    "details": {"schema": "bank_us", "accountNumber": "999"},
                }
            ],
        )
    )
    respx.get("https://api.sandbox.due.network/v1/recipients/rcp_due_1").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "rcp_due_1",
                "label": "Freight Partner Updated",
                "isExternal": True,
                "isActive": True,
                "details": {"schema": "bank_sepa", "IBAN": "DE890001"},
            },
        )
    )
    respx.delete("https://api.sandbox.due.network/v1/recipients/rcp_due_1").mock(
        return_value=httpx.Response(204)
    )

    with TestClient(app) as client:
        created = client.post(
            "/api/recipients",
            json={
                "name": "Freight Partner Ltd",
                "details": {"schema": "bank_sepa", "IBAN": "DE890001"},
            },
        )
        assert created.status_code == 200
        rcp_id = created.json()["id"]

        listed = client.get("/api/recipients?sync=true").json()["recipients"]
        assert len(listed) == 2

        got = client.get(f"/api/recipients/{rcp_id}")
        assert got.status_code == 200
        assert got.json()["label"] == "Freight Partner Updated"

        deleted = client.delete(f"/api/recipients/{rcp_id}")
        assert deleted.status_code == 200
        assert deleted.json()["is_active"] is False

        # Soft-deleted recipient no longer appears in active list
        after_list = client.get("/api/recipients").json()["recipients"]
        assert all(r["id"] != rcp_id for r in after_list)

        # Cross-user 404
        env.store["recipients"].append(
            {
                "id": "rcp_other",
                "user_id": "user-2",
                "due_recipient_id": "d_other",
                "is_active": True,
            }
        )
        assert client.get("/api/recipients/rcp_other").status_code == 404
        assert client.delete("/api/recipients/rcp_other").status_code == 404


@respx.mock
def test_transfers_fees_fiat_multisign_fx_limits_and_sync(env) -> None:
    env.set_user("user-1", "jane@example.com")
    env.seed_profile(due_account_id="acct_tf1", kyc_status="approved", tos_status="accepted")
    env.store["wallets"].append(
        {
            "id": "w_vault",
            "user_id": "user-1",
            "kind": "due_vault",
            "due_wallet_id": "wlt_v1",
            "due_vault_key_id": "key_v1",
            "address": "0x1111111111111111111111111111111111111111",
        }
    )
    env.store["recipients"].append(
        {
            "id": "rcp_1",
            "user_id": "user-1",
            "due_recipient_id": "rcp_due_1",
            "label": "Carrier",
            "is_active": True,
        }
    )
    env.store["recipients"].append(
        {
            "id": "rcp_inactive",
            "user_id": "user-1",
            "due_recipient_id": "rcp_due_dead",
            "label": "Old",
            "is_active": False,
        }
    )

    # Override settings with non-zero platform fees to verify fee injection on quote/estimate
    fee_settings = Settings(
        **{
            **env.settings.model_dump(),
            "default_app_fee_bps": 25,
            "default_app_fee_amount": 1.5,
        }
    )
    env._monkeypatch.setattr("app.services.transfers.get_settings", lambda: fee_settings)

    est_route = respx.post("https://api.sandbox.due.network/v1/transfers/estimate").mock(
        return_value=httpx.Response(200, json={"fee": "1.50"})
    )
    quote_route = respx.post("https://api.sandbox.due.network/v1/transfers/quote").mock(
        return_value=httpx.Response(200, json={"token": "q_tok_1"})
    )
    fx_route = respx.post("https://api.due.network/fx/quote").mock(
        return_value=httpx.Response(200, json={"amountOut": "1100.00"})
    )

    with TestClient(app) as client:
        # 1. Estimate & quote inject configured fees on destination leg
        quote_payload = {
            "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "500.00"},
            "destination": {"rail": "sepa", "currency": "EUR"},
        }
        assert client.post("/api/transfers/estimate", json=quote_payload).status_code == 200
        est_body = json.loads(est_route.calls.last.request.content.decode("utf-8"))
        assert est_body["destination"]["applicationFeeBps"] == 25
        assert est_body["destination"]["applicationFeeAmount"] == 1.5

        assert client.post("/api/transfers/quote", json=quote_payload).status_code == 200
        assert quote_route.called

        # 2. Inactive recipient rejected 404
        bad_rcp = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("100.00"),
                "recipient_id": "rcp_inactive",
                "external_id": "ext-bad-rcp",
            },
        )
        assert bad_rcp.status_code == 404

        # 3. EUR quote exceeding per-tx $1000 limit via live FX quote ($1100) -> 400
        over_eur = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("1000.00", currency="EUR", rail="sepa"),
                "recipient_id": "rcp_1",
                "external_id": "ext-eur-over",
            },
        )
        assert over_eur.status_code == 400
        assert over_eur.json()["detail"]["code"] == "transfer_exceeds_per_tx_limit"
        assert fx_route.called

        # 4. Vault transfer with 2 signables signs both & submits
        respx.post("https://api.sandbox.due.network/v1/transfers").mock(
            side_effect=[
                httpx.Response(
                    200,
                    json={
                        "id": "tf_multi_1",
                        "status": "awaiting_funds",
                        "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "400.00"},
                        "destination": {"rail": "ach", "currency": "USD", "amount": "399.00"},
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
        respx.post("https://api.sandbox.due.network/v1/transfers/tf_multi_1/transfer_intent").mock(
            return_value=httpx.Response(
                200,
                json={"id": "ti_m1", "signables": [{"hash": "0xh1"}, {"hash": "0xh2"}]},
            )
        )
        sign_route = respx.post("https://api.sandbox.due.network/v1/vaults/sign").mock(
            side_effect=[
                httpx.Response(200, json={"signature": "0xsig1"}),
                httpx.Response(200, json={"signature": "0xsig2"}),
            ]
        )
        submit_route = respx.post(
            "https://api.sandbox.due.network/v1/transfer_intents/submit"
        ).mock(
            return_value=httpx.Response(200, json={"id": "ti_m1", "status": "payment_submitted"})
        )

        # Also seed a failed $1400 transfer within 24h so we verify excluded statuses don't block daily cap
        env.store["transfers"].append(
            {
                "id": "tx_failed_1",
                "user_id": "user-1",
                "due_transfer_id": "tf_failed_old",
                "direction": "out",
                "status": "failed",
                "usd_equivalent_minor": 140000,
                "created_at": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
            }
        )

        tf1 = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("400.00"),
                "recipient_id": "rcp_1",
                "source_wallet_id": "w_vault",
                "memo": "Invoice 42",
                "external_id": "ext-multi-1",
            },
        )
        assert tf1.status_code == 201
        assert tf1.json()["execution_mode"] == "vault_submitted"
        assert sign_route.call_count == 2
        submitted_body = json.loads(submit_route.calls.last.request.content.decode("utf-8"))
        assert [s["signature"] for s in submitted_body["signables"]] == ["0xsig1", "0xsig2"]

        # 5. Fiat-funded transfer (no source_wallet_id) returns fiat_instructions + transfer_instructions
        respx.post("https://api.due.network/fx/quote").mock(
            return_value=httpx.Response(200, json={"amountOut": "215.00"})
        )
        tf2 = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("200.00", currency="EUR", rail="sepa"),
                "recipient_id": "rcp_1",
                "external_id": "ext-fiat-1",
            },
        )
        assert tf2.status_code == 201
        assert tf2.json()["execution_mode"] == "fiat_instructions"
        assert tf2.json()["transfer_instructions"]["reference"] == "PAY123"
        tf2_id = tf2.json()["transfer"]["id"]

        # 6. List/get sync + funding-address + cross-user 404
        respx.get("https://api.sandbox.due.network/v1/transfers").mock(
            return_value=httpx.Response(
                200,
                json=[
                    {
                        "id": "tf_in_1",
                        "status": "settled",
                        "source": {
                            "virtualAccountId": "va_1",
                            "rail": "ach",
                            "currency": "USD",
                            "amount": "50",
                        },
                        "destination": {"rail": "base-sepolia", "currency": "USDC", "amount": "50"},
                    }
                ],
            )
        )
        synced_list = client.get("/api/transfers?sync=true").json()["transfers"]
        assert any(
            t["due_transfer_id"] == "tf_in_1" and t["direction"] == "in" for t in synced_list
        )

        respx.get("https://api.sandbox.due.network/v1/transfers/tf_fiat_1").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": "tf_fiat_1",
                    "status": "settled",
                    "source": {"rail": "sepa", "currency": "EUR", "amount": "200.00"},
                    "destination": {"rail": "base-sepolia", "currency": "USDC", "amount": "215.00"},
                },
            )
        )
        got = client.get(f"/api/transfers/{tf2_id}?sync=true")
        assert got.status_code == 200 and got.json()["status"] == "settled"

        respx.post("https://api.sandbox.due.network/v1/transfers/tf_fiat_1/funding_address").mock(
            return_value=httpx.Response(200, json={"address": "0xfund"})
        )
        fa = client.post(f"/api/transfers/{tf2_id}/funding-address")
        assert fa.status_code == 200 and fa.json()["address"] == "0xfund"

        env.store["transfers"].append(
            {
                "id": "tf_other",
                "user_id": "user-2",
                "due_transfer_id": "d_other",
                "direction": "out",
            }
        )
        assert client.get("/api/transfers/tf_other").status_code == 404


@respx.mock
def test_sandbox_routes_guards_and_payin(env) -> None:
    env.set_user("user-1", "jane@example.com")
    env.seed_profile(due_account_id="acct_sb1", kyc_status="pending", tos_status="pending")
    env.store["virtual_accounts"].append(
        {
            "id": "va_sb1",
            "user_id": "user-1",
            "due_va_key": "k_sb1",
            "currency_in": "EUR",
            "details": {"IBAN": "DE89SB1", "accountName": "Jane Doe"},
        }
    )

    with TestClient(app) as client:
        # Guard 1: enable_sandbox_tools=False -> 404
        disabled = Settings(**{**env.settings.model_dump(), "enable_sandbox_tools": False})
        env._monkeypatch.setattr("app.routers.sandbox.get_settings", lambda: disabled)
        assert client.post("/api/dev/kyc/approve").status_code == 404

        # Guard 2: production URL even if enable_sandbox_tools=True -> 404
        prod = Settings(
            **{
                **env.settings.model_dump(),
                "enable_sandbox_tools": True,
                "due_api_url": "https://api.due.network",
            }
        )
        env._monkeypatch.setattr("app.routers.sandbox.get_settings", lambda: prod)
        assert client.post("/api/dev/kyc/approve").status_code == 404

        # Enabled in sandbox
        env._monkeypatch.setattr("app.routers.sandbox.get_settings", lambda: env.settings)
        respx.post("https://api.sandbox.due.network/dev/sumsub/applicants/acct_sb1/approve").mock(
            return_value=httpx.Response(200, json={"ok": True})
        )
        respx.post(
            "https://api.sandbox.due.network/dev/sumsub/applicants/acct_sb1/applicantReviewed/RED"
        ).mock(return_value=httpx.Response(200, json={"rejected": "RETRY"}))
        payin_route = respx.post("https://api.sandbox.due.network/dev/payin").mock(
            return_value=httpx.Response(200, json={"id": "payin_1"})
        )

        assert client.post("/api/dev/kyc/approve").json() == {
            "due_account_id": "acct_sb1",
            "result": {"ok": True},
        }
        assert client.post("/api/dev/kyc/reject", json={"reject_type": "RETRY"}).json() == {
            "due_account_id": "acct_sb1",
            "result": {"rejected": "RETRY"},
        }
        payin = client.post(
            "/api/dev/payin",
            json={"virtual_account_id": "va_sb1", "amount": "250.00", "reference": "INV-1"},
        )
        assert payin.status_code == 200
        sent = json.loads(payin_route.calls.last.request.content.decode("utf-8"))
        assert sent["currency"] == "EUR"
        assert sent["recipient"] == {"IBAN": "DE89SB1", "accountName": "Jane Doe"}

        assert (
            client.post("/api/dev/payin", json={"virtual_account_id": "va_missing"}).status_code
            == 404
        )


def test_transfer_helpers_amount_to_minor_and_decode_jwt() -> None:
    from app.services.transfers import _decode_jwt_payload, amount_to_minor

    assert amount_to_minor("10.50", "USD") == 1050
    assert amount_to_minor("10.50", "EUR") == 1050
    assert amount_to_minor("1.5", "USDC") == 1_500_000
    assert amount_to_minor("0.000001", "ETH") == 1
    assert amount_to_minor("0.0000001", "USDC") == 0
    assert amount_to_minor("0", "USD") == 0
    assert amount_to_minor("-5", "USD") == 0
    assert amount_to_minor(None, "USD") == 0

    assert _decode_jwt_payload("not-a-jwt") == {}
    assert _decode_jwt_payload("a.!!!.c") == {}
    assert _decode_jwt_payload("a.bm90LWpzb24.c") == {}


@respx.mock
def test_transfer_edge_cases_vault_key_missing_fallback_limits_and_isolation(env) -> None:
    env.set_user("user-1", "jane@example.com")
    env.seed_profile(due_account_id="acct_edge_1", kyc_status="approved", tos_status="accepted")
    env.store["recipients"].append(
        {
            "id": "rcp_e1",
            "user_id": "user-1",
            "due_recipient_id": "rcp_due_e1",
            "is_active": True,
        }
    )
    env.store["wallets"].extend(
        [
            {
                "id": "w_no_key",
                "user_id": "user-1",
                "kind": "due_vault",
                "due_wallet_id": "wlt_nk",
                "due_vault_key_id": None,
                "address": "0x1111111111111111111111111111111111111111",
            },
            {
                "id": "w_other_user",
                "user_id": "user-2",
                "kind": "external",
                "due_wallet_id": "wlt_other",
                "address": "0x2222222222222222222222222222222222222222",
            },
        ]
    )
    # Transfer older than 24h should NOT count toward 24h daily limit
    env.store["transfers"].append(
        {
            "id": "tx_ancient",
            "user_id": "user-1",
            "due_transfer_id": "tf_ancient",
            "direction": "out",
            "status": "settled",
            "usd_equivalent_minor": 140000,
            "created_at": (datetime.now(UTC) - timedelta(hours=25)).isoformat(),
        }
    )
    env.store["transfers"].append(
        {
            "id": "tx_other_u2",
            "user_id": "user-2",
            "due_transfer_id": "tf_other_u2",
            "direction": "out",
        }
    )

    respx.post("https://api.sandbox.due.network/v1/transfers").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "tf_edge_1",
                "status": "awaiting_funds",
                "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "900.00"},
                "destination": {"rail": "ach", "currency": "USD", "amount": "900.00"},
            },
        )
    )

    with TestClient(app) as client:
        # 1. Cross-user wallet ownership -> 404
        r_bad_w = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("50.00"),
                "recipient_id": "rcp_e1",
                "source_wallet_id": "w_other_user",
                "external_id": "ext-bad-w",
            },
        )
        assert r_bad_w.status_code == 404

        # 2. Vault wallet missing due_vault_key_id -> 409 vault_key_missing
        r_nk = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("900.00"),
                "recipient_id": "rcp_e1",
                "source_wallet_id": "w_no_key",
                "external_id": "ext-nk",
            },
        )
        assert r_nk.status_code == 409
        assert r_nk.json()["detail"]["code"] == "vault_key_missing"

        # 3. Opaque quote token (no source.amount) triggers post-create fallback limit check
        r_opaque = client.post(
            "/api/transfers",
            json={
                "quote_token": "opaque_token_without_dots",
                "recipient_id": "rcp_e1",
                "external_id": "ext-opaque",
            },
        )
        assert r_opaque.status_code == 201
        assert r_opaque.json()["transfer"]["usd_equivalent_minor"] == 90000

        # 4. Funding address cross-user 404
        assert client.post("/api/transfers/tx_other_u2/funding-address").status_code == 404
