import json
from typing import Any

import httpx
import respx
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import make_quote_jwt, sign_webhook

BANK_RAILS: list[dict[str, Any]] = [
    {
        "schema_in": "bank_us",
        "currency_in": "USD",
        "currency_out": "USDC",
        "rail": "ach",
        "endorsement": "usd_pr_bank_v1",
        "async_va": True,
        "amount": "150.00",
    },
    {
        "schema_in": "bank_sepa",
        "currency_in": "EUR",
        "currency_out": "EURC",
        "rail": "sepa",
        "endorsement": "eur_va_named_v1",
        "async_va": False,
        "amount": "120.00",
    },
    {
        "schema_in": "bank_uk",
        "currency_in": "GBP",
        "currency_out": "USDC",
        "rail": "fp",
        "endorsement": "gbp_bank_v1",
        "async_va": False,
        "amount": "100.00",
    },
    {
        "schema_in": "bank_mexico",
        "currency_in": "MXN",
        "currency_out": "USDC",
        "rail": "spei",
        "endorsement": None,
        "async_va": False,
        "amount": "2000.00",
    },
    {
        "schema_in": "bank_brazil",
        "currency_in": "BRL",
        "currency_out": "BRLA",
        "rail": "brl_pix",
        "endorsement": "brl_bank_v1",
        "async_va": False,
        "amount": "500.00",
    },
    {
        "schema_in": "bank_ae",
        "currency_in": "AED",
        "currency_out": "USDC",
        "rail": "mena_local",
        "endorsement": "aed_bank_v1",
        "async_va": True,
        "amount": "350.00",
    },
    {
        "schema_in": "bank_au",
        "currency_in": "AUD",
        "currency_out": "USDC",
        "rail": "aud_local",
        "endorsement": "aud_bank_v1",
        "async_va": False,
        "amount": "140.00",
    },
    {
        "schema_in": "bank_ng",
        "currency_in": "NGN",
        "currency_out": "USDC",
        "rail": "ngn_local",
        "endorsement": None,
        "async_va": False,
        "amount": "50000.00",
    },
]


def _va_details(schema_in: str, owner_label: str) -> dict[str, Any]:
    if schema_in == "bank_us":
        return {
            "routingNumber": "021000021",
            "accountNumber": f"1000{owner_label[-1]}99",
            "bankName": "Lead Bank",
            "accountName": owner_label,
        }
    if schema_in == "bank_sepa":
        return {
            "IBAN": f"DE8937040044053201{owner_label[-1]}0",
            "swiftCode": "COBADEFFXXX",
            "bankName": "Commerzbank",
            "accountName": owner_label,
        }
    return {
        "accountNumber": f"ACC-{schema_in}-{owner_label}",
        "bankName": f"{schema_in.upper()} Partner Bank",
        "accountName": owner_label,
    }


@respx.mock
def test_e2e_two_accounts_kyc_all_bank_accounts_and_many_two_way_transfers(env) -> None:
    """End-to-end: 2 accounts -> KYC/ToS/Endorsements -> all 8 bank VAs -> 16 two-way transfers."""
    # Seed two Supabase users (Account A: Business, Account B: Individual)
    env.seed_profile(
        user_id="user-a",
        email="alpha@freight.io",
        due_account_id=None,
        kyc_status="not_started",
        tos_status="pending",
    )
    env.seed_profile(
        user_id="user-b",
        email="beta@logistics.io",
        due_account_id=None,
        kyc_status="not_started",
        tos_status="pending",
    )

    state: dict[str, int] = {
        "acct_seq": 0,
        "vault_seq": 0,
        "wlt_seq": 0,
        "va_seq": 0,
        "rcp_seq": 0,
        "tf_seq": 0,
    }
    transfers_by_id: dict[str, dict[str, Any]] = {}

    def handle_create_account(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        state["acct_seq"] += 1
        due_id = "acct_biz_a" if body["externalId"] == "user-a" else "acct_ind_b"
        return httpx.Response(
            200,
            json={
                "id": due_id,
                "type": body["type"],
                "kyc": {"status": "pending"},
                "tos": {"status": "pending", "token": f"tos_{due_id}", "link": f"/tos/{due_id}"},
            },
        )

    respx.post("https://api.sandbox.due.network/v1/accounts").mock(
        side_effect=handle_create_account
    )
    respx.post("https://api.sandbox.due.network/v1/kyc/session").mock(
        return_value=httpx.Response(200, json={"link": "https://app.sandbox.due.network/kyc/sess"})
    )
    respx.post("https://api.sandbox.due.network/dev/sumsub/applicants/acct_biz_a/approve").mock(
        return_value=httpx.Response(200, json={"approved": True})
    )
    respx.post("https://api.sandbox.due.network/dev/sumsub/applicants/acct_ind_b/approve").mock(
        return_value=httpx.Response(200, json={"approved": True})
    )

    # Endorsements
    def handle_endorsement(request: httpx.Request) -> httpx.Response:
        code = request.url.path.rsplit("/", 1)[-1]
        return httpx.Response(200, json={"code": code, "status": "requested"})

    respx.post(url__regex=r"https://api\.sandbox\.due\.network/v1/kyc/endorsements/.*").mock(
        side_effect=handle_endorsement
    )

    # Vaults & Wallets
    def handle_create_vault(_request: httpx.Request) -> httpx.Response:
        state["vault_seq"] += 1
        n = state["vault_seq"]
        return httpx.Response(200, json={"id": f"key_v{n}", "address": f"0x{'a' * 39}{n}"})

    def handle_link_wallet(_request: httpx.Request) -> httpx.Response:
        state["wlt_seq"] += 1
        return httpx.Response(200, json={"id": f"wlt_{state['wlt_seq']}"})

    respx.post("https://api.sandbox.due.network/v1/vaults").mock(side_effect=handle_create_vault)
    respx.post("https://api.sandbox.due.network/v1/wallets").mock(side_effect=handle_link_wallet)

    # Channels discovery (all 8 bank rails)
    channels_payload = [
        {
            "type": "static_deposit",
            "currencyCode": rail["currency_in"],
            "rail": rail["rail"],
            "railSettings": {"schemas": [rail["schema_in"]]},
            "endorsementsRequired": [rail["endorsement"]] if rail["endorsement"] else [],
        }
        for rail in BANK_RAILS
    ]
    respx.get("https://api.sandbox.due.network/v1/channels").mock(
        return_value=httpx.Response(200, json=channels_payload)
    )

    # Virtual accounts
    vas_by_account: dict[str, list[dict[str, Any]]] = {}

    def handle_create_va(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        acct = request.headers["Due-Account-Id"]
        owner_label = "Alpha" if acct == "acct_biz_a" else "Beta"
        state["va_seq"] += 1
        va_id = f"va_{state['va_seq']}"
        va_key = (
            f"{body['destination']}/{body['schemaIn']}/{body['currencyIn']}/"
            f"{body['railOut']}/{body['currencyOut']}/{body['reference']}"
        )
        rail_cfg = next(r for r in BANK_RAILS if r["schema_in"] == body["schemaIn"])
        details = None if rail_cfg["async_va"] else _va_details(body["schemaIn"], owner_label)
        va_obj = {
            "id": va_id,
            "key": va_key,
            "destination": body["destination"],
            "schemaIn": body["schemaIn"],
            "currencyIn": body["currencyIn"],
            "railOut": body["railOut"],
            "currencyOut": body["currencyOut"],
            "reference": body["reference"],
            "details": details,
        }
        vas_by_account.setdefault(acct, []).append(va_obj)
        return httpx.Response(200, json=va_obj)

    respx.post("https://api.sandbox.due.network/v1/virtual_accounts").mock(
        side_effect=handle_create_va
    )
    respx.get("https://api.sandbox.due.network/v1/virtual_accounts/list").mock(
        side_effect=lambda req: httpx.Response(
            200,
            json={"items": vas_by_account.get(req.headers.get("Due-Account-Id", ""), [])},
        )
    )
    respx.post("https://api.sandbox.due.network/dev/payin").mock(
        return_value=httpx.Response(200, json={"status": "sent"})
    )

    # Recipients
    def handle_create_recipient(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        state["rcp_seq"] += 1
        return httpx.Response(
            200,
            json={
                "id": f"rcp_due_{state['rcp_seq']}",
                "label": body["name"],
                "isExternal": body["isExternal"],
                "isActive": True,
                "details": body["details"],
            },
        )

    respx.post("https://api.sandbox.due.network/v1/recipients").mock(
        side_effect=handle_create_recipient
    )

    # FX quote (keep all transfers comfortably within daily limits)
    respx.post("https://api.due.network/fx/quote").mock(
        return_value=httpx.Response(200, json={"amountOut": "50.00"})
    )
    respx.post("https://api.sandbox.due.network/v1/transfers/quote").mock(
        return_value=httpx.Response(200, json={"token": make_quote_jwt("50.00")})
    )

    # Transfers, Intents, Vault Signing, and Funding Address
    def handle_create_transfer(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        state["tf_seq"] += 1
        tf_id = f"tf_e2e_{state['tf_seq']}"
        tf_obj = {
            "id": tf_id,
            "ownerId": request.headers["Due-Account-Id"],
            "externalId": body["externalId"],
            "status": "awaiting_funds",
            "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "50.00"},
            "destination": {
                "rail": "ach",
                "currency": "USD",
                "amount": "50.00",
                "label": body["recipient"],
            },
            "transferInstructions": {"reference": f"REF-{tf_id}"},
        }
        transfers_by_id[tf_id] = tf_obj
        return httpx.Response(200, json=tf_obj)

    respx.post("https://api.sandbox.due.network/v1/transfers").mock(
        side_effect=handle_create_transfer
    )
    respx.get("https://api.sandbox.due.network/v1/transfers").mock(
        side_effect=lambda req: httpx.Response(
            200,
            json={
                "items": [
                    t
                    for t in transfers_by_id.values()
                    if t.get("ownerId") == req.headers.get("Due-Account-Id", "")
                ]
            },
        )
    )
    respx.get(url__regex=r"https://api\.sandbox\.due\.network/v1/transfers/[^/]+$").mock(
        side_effect=lambda req: httpx.Response(
            200,
            json=transfers_by_id.get(req.url.path.rsplit("/", 1)[-1], {}),
        )
    )
    respx.post(
        url__regex=r"https://api\.sandbox\.due\.network/v1/transfers/[^/]+/transfer_intent"
    ).mock(return_value=httpx.Response(200, json={"id": "ti_e2e", "signables": [{"hash": "0xab"}]}))
    respx.post("https://api.sandbox.due.network/v1/vaults/sign").mock(
        return_value=httpx.Response(200, json={"signature": "0xsig_e2e"})
    )
    respx.post("https://api.sandbox.due.network/v1/transfer_intents/submit").mock(
        return_value=httpx.Response(200, json={"id": "ti_e2e", "status": "payment_submitted"})
    )
    respx.post(
        url__regex=r"https://api\.sandbox\.due\.network/v1/transfers/[^/]+/funding_address"
    ).mock(return_value=httpx.Response(200, json={"address": "0xfunding_e2e"}))

    with TestClient(app) as client:
        # 1. Onboard Account A (Business) and Account B (Individual)
        env.set_user("user-a", "alpha@freight.io")
        onb_a = client.post(
            "/api/onboarding/account",
            json={
                "type": "business",
                "name": "Alpha Freight Corp",
                "country": "US",
                "category": "freight_forwarding",
            },
        )
        assert onb_a.status_code == 200 and onb_a.json()["due_account_id"] == "acct_biz_a"
        assert client.post("/api/dev/kyc/approve").status_code == 200

        env.set_user("user-b", "beta@logistics.io")
        onb_b = client.post(
            "/api/onboarding/account",
            json={
                "type": "individual",
                "name": "Beta Logistics",
                "country": "GB",
                "category": "employed",
            },
        )
        assert onb_b.status_code == 200 and onb_b.json()["due_account_id"] == "acct_ind_b"
        assert client.post("/api/dev/kyc/approve").status_code == 200

        # 2. Deliver signed KYC + ToS webhooks for both accounts
        for idx, due_acct in enumerate(("acct_biz_a", "acct_ind_b"), start=1):
            for etype, data in [
                ("bp.kyc.status_changed", {"id": due_acct, "kyc": {"status": "passed"}}),
                (
                    "bp.tos_accepted",
                    {
                        "id": due_acct,
                        "tos": {"status": "accepted", "acceptedAt": "2026-12-06T10:00:00Z"},
                    },
                ),
            ]:
                raw, sig = sign_webhook(
                    env.wh_priv,
                    {"id": f"whe_{etype}_{idx}", "type": etype, "data": data},
                )
                assert (
                    client.post(
                        "/api/webhooks/due",
                        content=raw,
                        headers={"X-Webhook-Signature": sig},
                    ).status_code
                    == 200
                )

        # 3. Request & approve all required endorsements for both accounts
        endorsement_codes = sorted({r["endorsement"] for r in BANK_RAILS if r["endorsement"]})
        for uid, email, due_acct in (
            ("user-a", "alpha@freight.io", "acct_biz_a"),
            ("user-b", "beta@logistics.io", "acct_ind_b"),
        ):
            env.set_user(uid, email)
            for code in endorsement_codes:
                assert client.post(f"/api/compliance/endorsements/{code}").status_code == 200
                raw, sig = sign_webhook(
                    env.wh_priv,
                    {
                        "id": f"whe_end_{due_acct}_{code}",
                        "type": "endorsement.status_changed",
                        "data": {
                            "endorsement": {
                                "ownerId": due_acct,
                                "code": code,
                                "status": "approved",
                            }
                        },
                    },
                )
                assert (
                    client.post(
                        "/api/webhooks/due",
                        content=raw,
                        headers={"X-Webhook-Signature": sig},
                    ).status_code
                    == 200
                )

        # 4. Provision MPC Vault + External wallet for both accounts
        wallets: dict[str, dict[str, str]] = {}
        for uid, email, ext_addr in (
            ("user-a", "alpha@freight.io", "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa9"),
            ("user-b", "beta@logistics.io", "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb9"),
        ):
            env.set_user(uid, email)
            vault_res = client.post("/api/wallets/vault")
            ext_res = client.post(
                "/api/wallets/external",
                json={"address": ext_addr, "network_family": "evm"},
            )
            assert vault_res.status_code == 200 and ext_res.status_code == 200
            wallets[uid] = {"vault": vault_res.json()["id"], "external": ext_res.json()["id"]}

        # 5. Discover channels & provision ALL 8 bank accounts for BOTH Account A and Account B
        vas_by_user: dict[str, dict[str, dict[str, Any]]] = {"user-a": {}, "user-b": {}}
        for uid, email, due_acct, owner_label in (
            ("user-a", "alpha@freight.io", "acct_biz_a", "Alpha"),
            ("user-b", "beta@logistics.io", "acct_ind_b", "Beta"),
        ):
            env.set_user(uid, email)
            channels = client.get("/api/meta/channels").json()
            assert len(channels) == len(BANK_RAILS)

            for rail_cfg in BANK_RAILS:
                va_res = client.post(
                    "/api/virtual-accounts",
                    json={
                        "wallet_id": wallets[uid]["vault"],
                        "schema_in": rail_cfg["schema_in"],
                        "currency_in": rail_cfg["currency_in"],
                        "currency_out": rail_cfg["currency_out"],
                        "reference": f"{uid}-{rail_cfg['schema_in']}",
                    },
                )
                assert va_res.status_code == 200
                va_row = va_res.json()
                if rail_cfg["async_va"]:
                    assert va_row["status"] == "pending"
                    va_details = _va_details(rail_cfg["schema_in"], owner_label)
                    for va_item in vas_by_account.get(due_acct, []):
                        if va_item["id"] == va_row["due_va_id"]:
                            va_item["details"] = va_details
                    raw, sig = sign_webhook(
                        env.wh_priv,
                        {
                            "id": f"whe_va_{due_acct}_{rail_cfg['schema_in']}",
                            "type": "virtual_account.updated",
                            "data": {
                                "id": va_row["due_va_id"],
                                "key": va_row["due_va_key"],
                                "ownerId": due_acct,
                                "schemaIn": rail_cfg["schema_in"],
                                "currencyIn": rail_cfg["currency_in"],
                                "railOut": "base-sepolia",
                                "currencyOut": rail_cfg["currency_out"],
                                "details": va_details,
                            },
                        },
                    )
                    assert (
                        client.post(
                            "/api/webhooks/due",
                            content=raw,
                            headers={"X-Webhook-Signature": sig},
                        ).status_code
                        == 200
                    )
                    va_row = client.get(f"/api/virtual-accounts/{va_row['id']}").json()
                assert va_row["status"] == "active"
                vas_by_user[uid][rail_cfg["schema_in"]] = va_row

            assert len(client.get("/api/virtual-accounts").json()["accounts"]) == len(BANK_RAILS)

            # Simulate incoming pay-ins on USD & EUR VAs
            for schema_in in ("bank_us", "bank_sepa"):
                assert (
                    client.post(
                        "/api/dev/payin",
                        json={
                            "virtual_account_id": vas_by_user[uid][schema_in]["id"],
                            "amount": "500.00",
                            "reference": f"SEED-{uid}-{schema_in}",
                        },
                    ).status_code
                    == 200
                )

        # 6. Register Account B's bank accounts as recipients on A, and A's on B
        rcps_for_a: dict[str, str] = {}
        rcps_for_b: dict[str, str] = {}
        for rail_cfg in BANK_RAILS:
            schema = rail_cfg["schema_in"]
            env.set_user("user-a", "alpha@freight.io")
            r_b = client.post(
                "/api/recipients",
                json={
                    "name": f"Beta {rail_cfg['currency_in']}",
                    "details": {"schema": schema, **vas_by_user["user-b"][schema]["details"]},
                },
            )
            assert r_b.status_code == 200
            rcps_for_a[schema] = r_b.json()["id"]

            env.set_user("user-b", "beta@logistics.io")
            r_a = client.post(
                "/api/recipients",
                json={
                    "name": f"Alpha {rail_cfg['currency_in']}",
                    "details": {"schema": schema, **vas_by_user["user-a"][schema]["details"]},
                },
            )
            assert r_a.status_code == 200
            rcps_for_b[schema] = r_a.json()["id"]

        # 7. Execute 16 two-way transfers (A -> B and B -> A across ALL 8 bank rails)
        for idx, rail_cfg in enumerate(BANK_RAILS):
            schema = rail_cfg["schema_in"]
            # A -> B (alternate between vault-signed, external-wallet funding_address, and fiat)
            env.set_user("user-a", "alpha@freight.io")
            wallet_mode = (
                wallets["user-a"]["vault"]
                if idx % 3 == 0
                else (wallets["user-a"]["external"] if idx % 3 == 1 else None)
            )
            q_a = client.post(
                "/api/transfers/quote",
                json={
                    "source": {"rail": "base-sepolia", "currency": "USDC", "amount": "50.00"},
                    "destination": {"rail": rail_cfg["rail"], "currency": rail_cfg["currency_in"]},
                },
            )
            assert q_a.status_code == 200
            t_ab = client.post(
                "/api/transfers",
                json={
                    "quote_token": q_a.json()["token"],
                    "recipient_id": rcps_for_a[schema],
                    "source_wallet_id": wallet_mode,
                    "memo": f"A-to-B {schema}",
                    "external_id": f"e2e-ab-{schema}",
                },
            )
            assert t_ab.status_code == 201
            expected_mode = (
                "vault_submitted"
                if idx % 3 == 0
                else ("funding_address" if idx % 3 == 1 else "fiat_instructions")
            )
            assert t_ab.json()["execution_mode"] == expected_mode

            # B -> A (vault-signed)
            env.set_user("user-b", "beta@logistics.io")
            t_ba = client.post(
                "/api/transfers",
                json={
                    "quote_token": make_quote_jwt("50.00"),
                    "recipient_id": rcps_for_b[schema],
                    "source_wallet_id": wallets["user-b"]["vault"],
                    "memo": f"B-to-A {schema}",
                    "external_id": f"e2e-ba-{schema}",
                },
            )
            assert t_ba.status_code == 201
            assert t_ba.json()["execution_mode"] == "vault_submitted"

            # Deliver settlement webhooks for both transfers + inbound VA credit
            for due_acct, tf_id in (
                ("acct_biz_a", t_ab.json()["transfer"]["due_transfer_id"]),
                ("acct_ind_b", t_ba.json()["transfer"]["due_transfer_id"]),
            ):
                transfers_by_id[tf_id]["status"] = "payment_processed"
                raw_settle, sig_settle = sign_webhook(
                    env.wh_priv,
                    {
                        "id": f"whe_settle_{tf_id}",
                        "type": "transfer.status_changed",
                        "occurredAt": "2026-12-06T10:30:00Z",
                        "data": {
                            **transfers_by_id[tf_id],
                            "ownerId": due_acct,
                            "status": "payment_processed",
                        },
                    },
                )
                assert (
                    client.post(
                        "/api/webhooks/due",
                        content=raw_settle,
                        headers={"X-Webhook-Signature": sig_settle},
                    ).status_code
                    == 200
                )

        # 8. Verify final state & strict cross-account isolation
        env.set_user("user-a", "alpha@freight.io")
        a_transfers = client.get("/api/transfers").json()["transfers"]
        assert len(a_transfers) == len(BANK_RAILS)
        assert all(t["status"] == "payment_processed" for t in a_transfers)
        # Account A cannot access Account B's VA, recipient, or wallet
        b_va_id = vas_by_user["user-b"]["bank_us"]["id"]
        assert client.get(f"/api/virtual-accounts/{b_va_id}").status_code == 404
        assert client.get(f"/api/wallets/{wallets['user-b']['vault']}/balance").status_code == 404

        env.set_user("user-b", "beta@logistics.io")
        b_transfers = client.get("/api/transfers").json()["transfers"]
        assert len(b_transfers) == len(BANK_RAILS)
        assert all(t["status"] == "payment_processed" for t in b_transfers)
