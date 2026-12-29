from __future__ import annotations

import json
from typing import Any

import httpx
import respx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from tests.conftest import (
    DEFAULT_TEST_PASSWORD,
    DUE_SANDBOX_URL,
    SAMPLE_ADDRESS,
    TestEnv,
    make_quote_jwt,
)

RAILS: tuple[dict[str, str | None], ...] = (
    {"schema": "bank_us", "currency": "USD", "rail": "ach", "endorsement": "usd_pr_bank_v1"},
    {"schema": "bank_sepa", "currency": "EUR", "rail": "sepa", "endorsement": "eur_va_named_v1"},
    {"schema": "bank_uk", "currency": "GBP", "rail": "fp", "endorsement": "gbp_bank_v1"},
    {"schema": "bank_mexico", "currency": "MXN", "rail": "spei", "endorsement": None},
)


def _recipient_details(schema: str, label: str) -> dict[str, Any]:
    if schema == "bank_us":
        return {
            "schema": "bank_us",
            "routingNumber": "021000021",
            "accountNumber": "10002000",
            "beneficiaryAddress": SAMPLE_ADDRESS,
        }
    if schema == "bank_sepa":
        return {"schema": "bank_sepa", "IBAN": "DE89370400440532013000"}
    if schema == "bank_uk":
        return {"schema": "bank_uk", "sortCode": "040075", "accountNumber": "12345678"}
    return {"schema": "bank_mexico", "clabe": "646180157000000004", "beneficiaryName": label}


def _register_due_mocks() -> dict[str, dict[str, Any]]:
    seq = {"acct": 0, "wlt": 0, "va": 0, "rcp": 0, "tf": 0}
    transfers_by_id: dict[str, dict[str, Any]] = {}

    def on_account(req: httpx.Request) -> httpx.Response:
        seq["acct"] += 1
        body = json.loads(req.content)
        acct_id = f"acct_e2e_{seq['acct']}"
        return httpx.Response(
            200,
            json={
                "id": acct_id,
                "type": body["type"],
                "kyc": {"status": "pending"},
                "tos": {"status": "pending", "link": f"/tos/{acct_id}"},
            },
        )

    def on_wallet(_req: httpx.Request) -> httpx.Response:
        seq["wlt"] += 1
        return httpx.Response(200, json={"id": f"wlt_{seq['wlt']}"})

    def on_va(req: httpx.Request) -> httpx.Response:
        seq["va"] += 1
        body = json.loads(req.content)
        return httpx.Response(
            200,
            json={
                "id": f"va_{seq['va']}",
                "key": f"{body['destination']}/{body['schemaIn']}/{body['currencyIn']}/{seq['va']}",
                "destination": body["destination"],
                "schemaIn": body["schemaIn"],
                "currencyIn": body["currencyIn"],
                "railOut": body["railOut"],
                "currencyOut": body["currencyOut"],
                "details": _recipient_details(body["schemaIn"], "Holder"),
            },
        )

    def on_rcp(req: httpx.Request) -> httpx.Response:
        seq["rcp"] += 1
        body = json.loads(req.content)
        return httpx.Response(
            200,
            json={
                "id": f"rcp_{seq['rcp']}",
                "label": body["name"],
                "isExternal": True,
                "isActive": True,
                "details": body["details"],
            },
        )

    def on_tf(req: httpx.Request) -> httpx.Response:
        seq["tf"] += 1
        body = json.loads(req.content)
        tf_id = f"tf_{seq['tf']}"
        obj = {
            "id": tf_id,
            "ownerId": req.headers["Due-Account-Id"],
            "externalId": body["externalId"],
            "status": "awaiting_funds",
            "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "50.00"},
            "destination": {"rail": "ach", "currency": "USD", "amount": "50.00"},
        }
        transfers_by_id[tf_id] = obj
        return httpx.Response(200, json=obj)

    respx.post(f"{DUE_SANDBOX_URL}/v1/accounts").mock(side_effect=on_account)
    respx.post(f"{DUE_SANDBOX_URL}/v1/kyc/session").mock(
        return_value=httpx.Response(200, json={"link": "https://app.sandbox.due.network/kyc/1"})
    )
    respx.get(url__regex=rf"{DUE_SANDBOX_URL}/v1/accounts/[^/]+$").mock(
        return_value=httpx.Response(
            200,
            json={"status": "active", "kyc": {"status": "passed"}, "tos": {"status": "accepted"}},
        )
    )
    respx.post(url__regex=rf"{DUE_SANDBOX_URL}/v1/kyc/endorsements/.*").mock(
        side_effect=lambda r: httpx.Response(
            200, json={"code": r.url.path.rsplit("/", 1)[-1], "status": "approved"}
        )
    )
    respx.get(f"{DUE_SANDBOX_URL}/v1/kyc/endorsements").mock(
        return_value=httpx.Response(
            200,
            json=[
                {"code": r["endorsement"], "status": "approved"} for r in RAILS if r["endorsement"]
            ],
        )
    )
    respx.post(f"{DUE_SANDBOX_URL}/v1/wallets").mock(side_effect=on_wallet)
    respx.get(f"{DUE_SANDBOX_URL}/v1/channels").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "type": "static_deposit",
                    "currencyCode": r["currency"],
                    "railSettings": {"schemas": [r["schema"]]},
                    "endorsementsRequired": [r["endorsement"]] if r["endorsement"] else [],
                }
                for r in RAILS
            ],
        )
    )
    respx.post(f"{DUE_SANDBOX_URL}/v1/virtual_accounts").mock(side_effect=on_va)
    respx.post(f"{DUE_SANDBOX_URL}/v1/recipients").mock(side_effect=on_rcp)
    respx.post(f"{DUE_SANDBOX_URL}/v1/transfers/quote").mock(
        return_value=httpx.Response(200, json={"token": make_quote_jwt("50.00")})
    )
    respx.post(f"{DUE_SANDBOX_URL}/v1/transfers").mock(side_effect=on_tf)
    respx.post(url__regex=rf"{DUE_SANDBOX_URL}/v1/transfers/[^/]+/funding_address").mock(
        return_value=httpx.Response(200, json={"address": "0xfund_e2e"})
    )
    respx.get(f"{DUE_SANDBOX_URL}/v1/transfers").mock(
        side_effect=lambda req: httpx.Response(
            200,
            json={
                "items": [
                    t
                    for t in transfers_by_id.values()
                    if t["ownerId"] == req.headers["Due-Account-Id"]
                ]
            },
        )
    )
    return transfers_by_id


@respx.mock
def test_e2e_two_users_signup_onboard_multi_rail_and_transfers(
    env: TestEnv, client: TestClient
) -> None:
    private_key = Ed25519PrivateKey.generate()
    public_pem = (
        private_key.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("utf-8")
    )
    env.patch_settings(due_webhook_public_key_pem=public_pem)
    transfers_by_id = _register_due_mocks()

    def _send_webhook(payload: dict[str, Any]) -> None:
        raw = json.dumps(payload).encode("utf-8")
        res = client.post(
            "/api/webhooks/due",
            content=raw,
            headers={
                "Content-Type": "application/json",
                "X-Webhook-Signature": private_key.sign(raw).hex(),
            },
        )
        assert res.status_code == 200

    # 1. Real signup + Bearer JWTs for two users
    headers_by_user: dict[str, dict[str, str]] = {}
    for label, email in (("alpha", "alpha@freight.io"), ("beta", "beta@logistics.io")):
        signup = client.post(
            "/api/auth/signup",
            json={"email": email, "password": DEFAULT_TEST_PASSWORD, "full_name": label.title()},
        )
        assert signup.status_code == 201
        headers_by_user[label] = {"Authorization": f"Bearer {signup.json()['access_token']}"}

    # 2. Onboard, receive KYC/ToS webhooks, link external wallet, open multi-rail VAs
    wallet_ids: dict[str, str] = {}
    due_account_ids: dict[str, str] = {}
    va_ids: dict[str, list[str]] = {"alpha": [], "beta": []}
    for idx, (label, acct_type) in enumerate((("alpha", "business"), ("beta", "individual")), 1):
        h = headers_by_user[label]
        onb_res = client.post(
            "/api/onboarding/account",
            headers=h,
            json={
                "type": acct_type,
                "name": f"{label} Corp",
                "country": "US",
                "category": "logistics",
            },
        )
        assert onb_res.status_code == 200
        due_acct = onb_res.json()["due_account_id"]
        due_account_ids[label] = due_acct

        _send_webhook(
            {
                "id": f"whe_kyc_{label}",
                "type": "bp.kyc.status_changed",
                "data": {"id": due_acct, "kyc": {"status": "passed"}},
                "occurredAt": "2026-12-29T10:00:00Z",
            }
        )
        _send_webhook(
            {
                "id": f"whe_tos_{label}",
                "type": "bp.tos_accepted",
                "data": {"id": due_acct, "tos": {"status": "accepted"}},
                "occurredAt": "2026-12-29T10:00:01Z",
            }
        )
        assert client.get("/api/onboarding/status", headers=h).json()["kyc_status"] == "approved"
        wallet_ids[label] = client.post(
            "/api/wallets/external",
            headers=h,
            json={"address": f"0x{'a' * 39}{idx}", "network_family": "evm"},
        ).json()["id"]

        for rail in RAILS:
            va = client.post(
                "/api/virtual-accounts",
                headers=h,
                json={
                    "wallet_id": wallet_ids[label],
                    "schema_in": rail["schema"],
                    "currency_in": rail["currency"],
                },
            )
            assert va.status_code == 200
            va_ids[label].append(va.json()["id"])

    # 3. Create recipients & execute transfers in both directions across all 4 rails
    for sender, receiver in (("alpha", "beta"), ("beta", "alpha")):
        h = headers_by_user[sender]
        for rail in RAILS:
            schema = str(rail["schema"])
            rcp = client.post(
                "/api/recipients",
                headers=h,
                json={
                    "name": f"{receiver} {schema}",
                    "details": _recipient_details(schema, receiver),
                },
            )
            assert rcp.status_code == 200
            q = client.post(
                "/api/transfers/quote",
                headers=h,
                json={
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "50.00"},
                    "destination": {"rail": rail["rail"], "currency": rail["currency"]},
                },
            )
            assert q.status_code == 200
            tf = client.post(
                "/api/transfers",
                headers=h,
                json={
                    "quote_token": q.json()["token"],
                    "recipient_id": rcp.json()["id"],
                    "source_wallet_id": wallet_ids[sender],
                    "external_id": f"e2e-{sender}-{schema}",
                },
            )
            assert tf.status_code == 201
            assert tf.json()["execution_mode"] == "funding_address"
            due_tf_id = tf.json()["transfer"]["due_transfer_id"]
            updated_tf = {
                **transfers_by_id[due_tf_id],
                "ownerId": due_account_ids[sender],
                "status": "payment_processed",
            }
            transfers_by_id[due_tf_id] = updated_tf
            _send_webhook(
                {
                    "id": f"whe_tf_{due_tf_id}",
                    "type": "transfer.status_changed",
                    "data": updated_tf,
                    "occurredAt": "2026-12-29T10:05:00Z",
                }
            )

    # 4. Verify webhook-updated settled state & cross-user isolation (pure DB reads)
    for label, other in (("alpha", "beta"), ("beta", "alpha")):
        h = headers_by_user[label]
        tfs = client.get("/api/transfers", headers=h).json()["transfers"]
        assert len(tfs) == len(RAILS)
        assert all(t["status"] == "payment_processed" for t in tfs)
        assert client.get(f"/api/virtual-accounts/{va_ids[other][0]}", headers=h).status_code == 404
        assert client.get(f"/api/wallets/{wallet_ids[other]}/balance", headers=h).status_code == 404
