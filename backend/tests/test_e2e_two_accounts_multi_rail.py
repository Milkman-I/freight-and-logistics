import json
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

import httpx
import respx
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import TestEnv, make_quote_jwt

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
        "schema_in": "bank_br_pix",
        "currency_in": "BRL",
        "currency_out": "BRLA",
        "rail": "brl_pix",
        "endorsement": "brl_bank_v1",
        "async_va": False,
        "amount": "500.00",
    },
    {
        "schema_in": "bank_mena",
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
        "schema_in": "bank_africa",
        "currency_in": "NGN",
        "currency_out": "USDC",
        "rail": "ngn_local",
        "endorsement": None,
        "async_va": False,
        "amount": "50000.00",
    },
]

_DEFAULT_ADDRESS: dict[str, str] = {
    "street_line_1": "100 Harbor Way",
    "city": "Austin",
    "state": "TX",
    "postal_code": "78701",
    "country": "US",
}


@dataclass(frozen=True)
class AccountActor:
    """Identity and onboarding metadata for one E2E test account."""

    user_id: UUID
    email: str
    due_account_id: str
    account_type: str
    display_name: str
    country: str
    category: str
    owner_label: str
    ext_address: str


@dataclass
class MockDueState:
    """Mutable state shared across respx handlers in the E2E scenario."""

    user_a_id: UUID
    seq: dict[str, int] = field(
        default_factory=lambda: {
            "vault": 0,
            "wallet": 0,
            "va": 0,
            "recipient": 0,
            "transfer": 0,
        }
    )
    approved_endorsements: dict[str, set[str]] = field(default_factory=dict)
    vas_by_account: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    transfers_by_id: dict[str, dict[str, Any]] = field(default_factory=dict)


def _va_details(schema_in: str, owner_label: str) -> dict[str, Any]:
    digit = "1" if owner_label == "Alpha" else "2"
    details_by_schema: dict[str, dict[str, Any]] = {
        "bank_us": {
            "routingNumber": "021000021",
            "accountNumber": f"1000{digit}990",
            "bankName": "Lead Bank",
            "accountName": owner_label,
            "beneficiaryAddress": dict(_DEFAULT_ADDRESS),
        },
        "bank_sepa": {
            "IBAN": f"DE893704004405320130{digit}0",
            "swiftCode": "COBADEFFXXX",
            "bankName": "Commerzbank",
            "accountName": owner_label,
        },
        "bank_uk": {
            "sortCode": "040075",
            "accountNumber": f"123456{digit}0",
            "bankName": "ClearBank",
            "accountName": owner_label,
        },
        "bank_mexico": {
            "clabe": f"64618015700000000{digit}",
            "bankName": "STP",
            "beneficiaryName": owner_label,
        },
        "bank_br_pix": {
            "pixKey": f"{owner_label.lower()}@pix.br",
            "bankName": "Banco do Brasil",
            "beneficiaryName": owner_label,
        },
        "bank_mena": {
            "IBAN": f"AE0703312345678901234{digit}0",
            "swiftCode": "EBILAEAD",
            "bankName": "Emirates NBD",
            "accountName": owner_label,
            "beneficiaryAddress": dict(_DEFAULT_ADDRESS),
        },
        "bank_au": {
            "bsbCode": "062000",
            "accountNumber": f"123456{digit}0",
            "bankName": "Commonwealth Bank",
            "accountName": owner_label,
            "beneficiaryAddress": dict(_DEFAULT_ADDRESS),
        },
        "bank_africa": {
            "financialInstitutionId": "inst_ng_1",
            "accountNumber": f"01234567{digit}0",
            "accountName": owner_label,
            "bankName": "Access Bank",
        },
    }
    return details_by_schema[schema_in]


def _setup_onboarding_and_compliance_mocks(mock_state: MockDueState) -> None:
    def handle_create_account(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        due_id = "acct_biz_a" if body["externalId"] == str(mock_state.user_a_id) else "acct_ind_b"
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
    for acct in ("acct_biz_a", "acct_ind_b"):
        respx.post(f"https://api.sandbox.due.network/dev/sumsub/applicants/{acct}/approve").mock(
            return_value=httpx.Response(200, json={"approved": True})
        )

    respx.post(url__regex=r"https://api\.sandbox\.due\.network/v1/kyc/endorsements/.*").mock(
        side_effect=lambda req: httpx.Response(
            200, json={"code": req.url.path.rsplit("/", 1)[-1], "status": "requested"}
        )
    )
    respx.get(url__regex=r"https://api\.sandbox\.due\.network/v1/accounts/[^/]+$").mock(
        side_effect=lambda req: httpx.Response(
            200,
            json={
                "id": req.url.path.rsplit("/", 1)[-1],
                "status": "active",
                "kyc": {"status": "passed"},
                "tos": {"status": "accepted", "acceptedAt": "2026-12-06T10:00:00Z"},
            },
        )
    )
    respx.get("https://api.sandbox.due.network/v1/information_requests").mock(
        return_value=httpx.Response(200, json={"items": []})
    )
    respx.get("https://api.sandbox.due.network/v1/kyc/submissions").mock(
        return_value=httpx.Response(200, json={"items": []})
    )
    respx.get("https://api.sandbox.due.network/v1/kyc/endorsements").mock(
        side_effect=lambda req: httpx.Response(
            200,
            json={
                "items": [
                    {"code": c, "status": "approved"}
                    for c in sorted(
                        mock_state.approved_endorsements.get(
                            req.headers.get("Due-Account-Id", ""), set()
                        )
                    )
                ]
            },
        )
    )


def _setup_wallet_va_and_recipient_mocks(mock_state: MockDueState) -> None:
    def handle_create_vault(_request: httpx.Request) -> httpx.Response:
        mock_state.seq["vault"] += 1
        n = mock_state.seq["vault"]
        return httpx.Response(200, json={"id": f"key_v{n}", "address": f"0x{'a' * 39}{n}"})

    def handle_link_wallet(_request: httpx.Request) -> httpx.Response:
        mock_state.seq["wallet"] += 1
        return httpx.Response(200, json={"id": f"wlt_{mock_state.seq['wallet']}"})

    def handle_create_va(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        acct = request.headers["Due-Account-Id"]
        owner_label = "Alpha" if acct == "acct_biz_a" else "Beta"
        mock_state.seq["va"] += 1
        va_id = f"va_{mock_state.seq['va']}"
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
        mock_state.vas_by_account.setdefault(acct, []).append(va_obj)
        return httpx.Response(200, json=va_obj)

    def handle_create_recipient(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        mock_state.seq["recipient"] += 1
        return httpx.Response(
            200,
            json={
                "id": f"rcp_due_{mock_state.seq['recipient']}",
                "label": body["name"],
                "isExternal": body["isExternal"],
                "isActive": True,
                "details": body["details"],
            },
        )

    respx.post("https://api.sandbox.due.network/v1/vaults").mock(side_effect=handle_create_vault)
    respx.post("https://api.sandbox.due.network/v1/wallets").mock(side_effect=handle_link_wallet)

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
    respx.post("https://api.sandbox.due.network/v1/virtual_accounts").mock(
        side_effect=handle_create_va
    )
    respx.get("https://api.sandbox.due.network/v1/virtual_accounts/list").mock(
        side_effect=lambda req: httpx.Response(
            200,
            json={
                "items": mock_state.vas_by_account.get(req.headers.get("Due-Account-Id", ""), [])
            },
        )
    )
    respx.get(url__regex=r"https://api\.sandbox\.due\.network/v1/virtual_accounts/.+").mock(
        side_effect=lambda req: httpx.Response(
            200,
            json=next(
                (
                    va
                    for va in mock_state.vas_by_account.get(
                        req.headers.get("Due-Account-Id", ""), []
                    )
                    if req.url.path.endswith(va["key"])
                ),
                {},
            ),
        )
    )
    respx.post("https://api.sandbox.due.network/dev/payin").mock(
        return_value=httpx.Response(200, json={"status": "sent"})
    )
    respx.post("https://api.sandbox.due.network/v1/recipients").mock(
        side_effect=handle_create_recipient
    )


def _setup_transfer_mocks(mock_state: MockDueState) -> None:
    def handle_create_transfer(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        mock_state.seq["transfer"] += 1
        tf_id = f"tf_e2e_{mock_state.seq['transfer']}"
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
        mock_state.transfers_by_id[tf_id] = tf_obj
        return httpx.Response(200, json=tf_obj)

    respx.post("https://api.due.network/fx/quote").mock(
        return_value=httpx.Response(200, json={"amountOut": "50.00"})
    )
    respx.post("https://api.sandbox.due.network/v1/transfers/quote").mock(
        return_value=httpx.Response(200, json={"token": make_quote_jwt("50.00")})
    )
    respx.post("https://api.sandbox.due.network/v1/transfers").mock(
        side_effect=handle_create_transfer
    )
    respx.get("https://api.sandbox.due.network/v1/transfers").mock(
        side_effect=lambda req: httpx.Response(
            200,
            json={
                "items": [
                    t
                    for t in mock_state.transfers_by_id.values()
                    if t.get("ownerId") == req.headers.get("Due-Account-Id", "")
                ]
            },
        )
    )
    respx.get(url__regex=r"https://api\.sandbox\.due\.network/v1/transfers/[^/]+$").mock(
        side_effect=lambda req: httpx.Response(
            200, json=mock_state.transfers_by_id.get(req.url.path.rsplit("/", 1)[-1], {})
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


def _onboard_and_approve_accounts(
    client: TestClient, env: TestEnv, actors: tuple[AccountActor, AccountActor]
) -> None:
    for actor in actors:
        env.set_user(actor.user_id, actor.email)
        onb = client.post(
            "/api/onboarding/account",
            json={
                "type": actor.account_type,
                "name": actor.display_name,
                "country": actor.country,
                "category": actor.category,
            },
        )
        assert onb.status_code == 200
        assert onb.json()["due_account_id"] == actor.due_account_id
        assert client.post("/api/dev/kyc/approve").status_code == 200

        status_res = client.get("/api/onboarding/status?sync=true")
        assert status_res.status_code == 200
        assert status_res.json()["kyc_status"] == "approved"
        assert status_res.json()["tos_status"] == "accepted"


def _sync_endorsements_for_accounts(
    client: TestClient,
    env: TestEnv,
    actors: tuple[AccountActor, AccountActor],
    mock_state: MockDueState,
) -> None:
    endorsement_codes = sorted({r["endorsement"] for r in BANK_RAILS if r["endorsement"]})
    for actor in actors:
        env.set_user(actor.user_id, actor.email)
        for code in endorsement_codes:
            assert client.post(f"/api/compliance/endorsements/{code}").status_code == 200
            mock_state.approved_endorsements.setdefault(actor.due_account_id, set()).add(code)
        tasks_res = client.get("/api/compliance/tasks?sync=true")
        assert tasks_res.status_code == 200
        assert all(e["status"] == "approved" for e in tasks_res.json()["endorsements"])


def _provision_wallets_for_accounts(
    client: TestClient, env: TestEnv, actors: tuple[AccountActor, AccountActor]
) -> dict[UUID, dict[str, str]]:
    wallets: dict[UUID, dict[str, str]] = {}
    for actor in actors:
        env.set_user(actor.user_id, actor.email)
        vault_res = client.post("/api/wallets/vault")
        ext_res = client.post(
            "/api/wallets/external",
            json={"address": actor.ext_address, "network_family": "evm"},
        )
        assert vault_res.status_code == 200
        assert ext_res.status_code == 200
        wallets[actor.user_id] = {"vault": vault_res.json()["id"], "external": ext_res.json()["id"]}
    return wallets


def _provision_virtual_accounts_and_payins(
    client: TestClient,
    env: TestEnv,
    actors: tuple[AccountActor, AccountActor],
    wallets: dict[UUID, dict[str, str]],
    mock_state: MockDueState,
) -> dict[UUID, dict[str, dict[str, Any]]]:
    vas_by_user: dict[UUID, dict[str, dict[str, Any]]] = {a.user_id: {} for a in actors}
    for actor in actors:
        env.set_user(actor.user_id, actor.email)
        channels = client.get("/api/meta/channels").json()
        assert len(channels) == len(BANK_RAILS)

        for rail_cfg in BANK_RAILS:
            va_res = client.post(
                "/api/virtual-accounts",
                json={
                    "wallet_id": wallets[actor.user_id]["vault"],
                    "schema_in": rail_cfg["schema_in"],
                    "currency_in": rail_cfg["currency_in"],
                    "currency_out": rail_cfg["currency_out"],
                    "reference": f"{actor.owner_label.lower()}-{rail_cfg['schema_in']}",
                },
            )
            assert va_res.status_code == 200
            va_row = va_res.json()
            if rail_cfg["async_va"]:
                assert va_row["status"] == "pending"
                va_details = _va_details(rail_cfg["schema_in"], actor.owner_label)
                for va_item in mock_state.vas_by_account.get(actor.due_account_id, []):
                    if va_item["id"] == va_row["due_va_id"]:
                        va_item["details"] = va_details
                va_row = client.get(f"/api/virtual-accounts/{va_row['id']}?refresh=true").json()
            assert va_row["status"] == "active"
            vas_by_user[actor.user_id][rail_cfg["schema_in"]] = va_row

        assert len(client.get("/api/virtual-accounts").json()["accounts"]) == len(BANK_RAILS)
        for schema_in in ("bank_us", "bank_sepa"):
            payin = client.post(
                "/api/dev/payin",
                json={
                    "virtual_account_id": vas_by_user[actor.user_id][schema_in]["id"],
                    "amount": "500.00",
                    "reference": f"SEED-{actor.owner_label}-{schema_in}",
                },
            )
            assert payin.status_code == 200
    return vas_by_user


def _register_cross_recipients(
    client: TestClient,
    env: TestEnv,
    actor_a: AccountActor,
    actor_b: AccountActor,
    vas_by_user: dict[UUID, dict[str, dict[str, Any]]],
) -> tuple[dict[str, str], dict[str, str]]:
    rcps_for_a: dict[str, str] = {}
    rcps_for_b: dict[str, str] = {}
    for rail_cfg in BANK_RAILS:
        schema = rail_cfg["schema_in"]
        env.set_user(actor_a.user_id, actor_a.email)
        r_b = client.post(
            "/api/recipients",
            json={
                "name": f"Beta {rail_cfg['currency_in']}",
                "details": {"schema": schema, **vas_by_user[actor_b.user_id][schema]["details"]},
            },
        )
        assert r_b.status_code == 200
        rcps_for_a[schema] = r_b.json()["id"]

        env.set_user(actor_b.user_id, actor_b.email)
        r_a = client.post(
            "/api/recipients",
            json={
                "name": f"Alpha {rail_cfg['currency_in']}",
                "details": {"schema": schema, **vas_by_user[actor_a.user_id][schema]["details"]},
            },
        )
        assert r_a.status_code == 200
        rcps_for_b[schema] = r_a.json()["id"]
    return rcps_for_a, rcps_for_b


def _execute_two_way_transfers(
    client: TestClient,
    env: TestEnv,
    actor_a: AccountActor,
    actor_b: AccountActor,
    wallets: dict[UUID, dict[str, str]],
    rcps_for_a: dict[str, str],
    rcps_for_b: dict[str, str],
    mock_state: MockDueState,
) -> None:
    modes = ("vault_submitted", "funding_address", "fiat_instructions")
    for idx, rail_cfg in enumerate(BANK_RAILS):
        schema = rail_cfg["schema_in"]
        env.set_user(actor_a.user_id, actor_a.email)
        wallet_choices = (
            wallets[actor_a.user_id]["vault"],
            wallets[actor_a.user_id]["external"],
            None,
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
                "source_wallet_id": wallet_choices[idx % 3],
                "memo": f"A-to-B {schema}",
                "external_id": f"e2e-ab-{schema}",
            },
        )
        assert t_ab.status_code == 201
        assert t_ab.json()["execution_mode"] == modes[idx % 3]

        env.set_user(actor_b.user_id, actor_b.email)
        t_ba = client.post(
            "/api/transfers",
            json={
                "quote_token": make_quote_jwt("50.00"),
                "recipient_id": rcps_for_b[schema],
                "source_wallet_id": wallets[actor_b.user_id]["vault"],
                "memo": f"B-to-A {schema}",
                "external_id": f"e2e-ba-{schema}",
            },
        )
        assert t_ba.status_code == 201
        assert t_ba.json()["execution_mode"] == "vault_submitted"

        for tf_id in (
            t_ab.json()["transfer"]["due_transfer_id"],
            t_ba.json()["transfer"]["due_transfer_id"],
        ):
            mock_state.transfers_by_id[tf_id]["status"] = "payment_processed"


def _verify_final_sync_and_isolation(
    client: TestClient,
    env: TestEnv,
    actor_a: AccountActor,
    actor_b: AccountActor,
    wallets: dict[UUID, dict[str, str]],
    vas_by_user: dict[UUID, dict[str, dict[str, Any]]],
) -> None:
    env.set_user(actor_a.user_id, actor_a.email)
    a_transfers = client.get("/api/transfers?sync=true").json()["transfers"]
    assert len(a_transfers) == len(BANK_RAILS)
    assert all(t["status"] == "payment_processed" for t in a_transfers)

    b_va_id = vas_by_user[actor_b.user_id]["bank_us"]["id"]
    assert client.get(f"/api/virtual-accounts/{b_va_id}").status_code == 404
    assert (
        client.get(f"/api/wallets/{wallets[actor_b.user_id]['vault']}/balance").status_code == 404
    )

    env.set_user(actor_b.user_id, actor_b.email)
    b_transfers = client.get("/api/transfers?sync=true").json()["transfers"]
    assert len(b_transfers) == len(BANK_RAILS)
    assert all(t["status"] == "payment_processed" for t in b_transfers)


@respx.mock
async def test_e2e_two_accounts_kyc_all_bank_accounts_and_many_two_way_transfers(
    env: TestEnv,
) -> None:
    """End-to-end: 2 accounts -> KYC/ToS/Endorsements -> all 8 bank VAs -> 16 two-way transfers."""
    prof_a = await env.seed_profile(
        email="alpha@freight.io",
        due_account_id=None,
        kyc_status="not_started",
        tos_status="pending",
    )
    prof_b = await env.seed_profile(
        email="beta@logistics.io",
        due_account_id=None,
        kyc_status="not_started",
        tos_status="pending",
    )

    actor_a = AccountActor(
        user_id=prof_a.id,
        email=prof_a.email,
        due_account_id="acct_biz_a",
        account_type="business",
        display_name="Alpha Freight Corp",
        country="US",
        category="freight_forwarding",
        owner_label="Alpha",
        ext_address="0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa9",
    )
    actor_b = AccountActor(
        user_id=prof_b.id,
        email=prof_b.email,
        due_account_id="acct_ind_b",
        account_type="individual",
        display_name="Beta Logistics",
        country="GB",
        category="employed",
        owner_label="Beta",
        ext_address="0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb9",
    )
    actors = (actor_a, actor_b)

    mock_state = MockDueState(user_a_id=actor_a.user_id)
    _setup_onboarding_and_compliance_mocks(mock_state)
    _setup_wallet_va_and_recipient_mocks(mock_state)
    _setup_transfer_mocks(mock_state)

    with TestClient(app) as client:
        _onboard_and_approve_accounts(client, env, actors)
        _sync_endorsements_for_accounts(client, env, actors, mock_state)
        wallets = _provision_wallets_for_accounts(client, env, actors)
        vas_by_user = _provision_virtual_accounts_and_payins(
            client, env, actors, wallets, mock_state
        )
        rcps_for_a, rcps_for_b = _register_cross_recipients(
            client, env, actor_a, actor_b, vas_by_user
        )
        _execute_two_way_transfers(
            client, env, actor_a, actor_b, wallets, rcps_for_a, rcps_for_b, mock_state
        )
        _verify_final_sync_and_isolation(client, env, actor_a, actor_b, wallets, vas_by_user)
