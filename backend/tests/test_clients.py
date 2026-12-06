import asyncio
import base64
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
import respx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException

from app.clients.due import DueClient, close_due_client, get_due_client
from app.clients.supabase import SupabaseClient
from app.clients.vault import VaultClient
from app.config import Settings
from app.core.errors import DueAPIError
from app.core.security import generate_ec_p256_keypair


@respx.mock
async def test_due_client_headers_params_errors_and_pooling() -> None:
    missing_key = DueClient(Settings(due_api_key=""))
    with pytest.raises(DueAPIError) as exc_info:
        await missing_key.get("/v1/channels")
    assert exc_info.value.status_code == 503
    assert exc_info.value.code == "due_not_configured"
    await missing_key.aclose()

    route_channels = respx.get("https://api.sandbox.due.network/v1/channels").mock(
        return_value=httpx.Response(200, json=[{"id": "ch_1"}])
    )
    route_del = respx.delete("https://api.sandbox.due.network/v1/recipients/rcp_1").mock(
        return_value=httpx.Response(204)
    )
    route_fx_get = respx.get("https://api.due.network/fx/markets").mock(
        return_value=httpx.Response(200, json={"pairs": ["EUR/USD"]})
    )
    route_fx_post = respx.post("https://api.due.network/fx/quote").mock(
        return_value=httpx.Response(200, json={"amountOut": "108.50"})
    )
    route_json_err = respx.get("https://api.sandbox.due.network/v1/bad").mock(
        return_value=httpx.Response(
            422,
            json={
                "dueCode": "INVALID_FIELD",
                "message": "Bad country",
                "data": {"country": "invalid"},
                "requestId": "req_99",
            },
        )
    )
    route_text_err = respx.get("https://api.sandbox.due.network/v1/html_err").mock(
        return_value=httpx.Response(502, text="Bad Gateway HTML")
    )

    settings = Settings(
        due_api_url="https://api.sandbox.due.network",
        due_fx_url="https://api.due.network/fx",
        due_api_key="dk_live_test",
    )
    async with DueClient(settings) as due:
        out = await due.get(
            "/v1/channels",
            params={"onlyAvailable": "true", "empty": None},
            account_id="acct_1",
            delegated_user_id="del_1",
        )
        assert out == [{"id": "ch_1"}]
        req = route_channels.calls.last.request
        assert req.headers["Authorization"] == "Bearer dk_live_test"
        assert req.headers["Due-Account-Id"] == "acct_1"
        assert req.headers["Due-Delegated-User-Id"] == "del_1"
        assert dict(req.url.params) == {"onlyAvailable": "true"}

        first_pool = due._client
        assert first_pool is not None and not first_pool.is_closed

        # 204 empty response -> {} and same pooled client
        assert await due.delete("/v1/recipients/rcp_1", account_id="acct_1") == {}
        assert route_del.called
        assert due._client is first_pool

        # FX requests use due_fx_url with NO Authorization header
        assert await due.fx_get("/markets", params={"a": "1", "b": None}) == {"pairs": ["EUR/USD"]}
        fx_req = route_fx_get.calls.last.request
        assert "Authorization" not in fx_req.headers
        assert dict(fx_req.url.params) == {"a": "1"}

        assert await due.fx_post("/quote", json_body={"currencyIn": "EUR"}) == {
            "amountOut": "108.50"
        }
        assert "Authorization" not in route_fx_post.calls.last.request.headers

        with pytest.raises(DueAPIError) as json_err:
            await due.get("/v1/bad")
        assert json_err.value.status_code == 422
        assert json_err.value.code == "INVALID_FIELD"
        assert json_err.value.fields == {"country": "invalid"}
        assert json_err.value.request_id == "req_99"
        assert route_json_err.called

        with pytest.raises(DueAPIError) as text_err:
            await due.get("/v1/html_err")
        assert text_err.value.status_code == 502
        assert text_err.value.code == "due_api_error"
        assert text_err.value.message == "Bad Gateway HTML"
        assert route_text_err.called

    assert first_pool.is_closed
    assert due._client is None

    await close_due_client()
    singleton = get_due_client()
    assert singleton is get_due_client()
    await close_due_client()


@respx.mock
async def test_vault_client_pattern1_pattern2_and_errors() -> None:
    priv, priv_pem, pub_pem = generate_ec_p256_keypair()
    unconfigured = VaultClient(
        due=DueClient(Settings(due_api_key="dk_1")),
        settings=Settings(due_vault_credential_id="", due_vault_private_key_pem=""),
    )
    with pytest.raises(DueAPIError) as cfg_err:
        await unconfigured.create_vault()
    assert cfg_err.value.status_code == 503
    assert cfg_err.value.code == "vault_signing_not_configured"
    await unconfigured._due.aclose()

    due = DueClient(Settings(due_api_url="https://api.sandbox.due.network", due_api_key="dk_1"))
    vault = VaultClient(
        due=due,
        settings=Settings(
            due_vault_credential_id="passkey_1",
            due_vault_private_key_pem=priv_pem,
        ),
    )

    # Pattern 1: register_first_credential
    respx.post("https://api.sandbox.due.network/v1/vaults/credentials/init").mock(
        return_value=httpx.Response(
            200,
            json={"challenge": "chal_1", "clientDataHash": "hash_abc"},
        )
    )
    cred_route = respx.post("https://api.sandbox.due.network/v1/vaults/credentials").mock(
        return_value=httpx.Response(200, json={"id": "passkey_1", "approveUntil": None})
    )
    reg = await vault.register_first_credential(
        name="F&L Key",
        private_key=priv,
        public_pem=pub_pem,
    )
    assert reg["id"] == "passkey_1"
    cred_payload = json.loads(cred_route.calls.last.request.content.decode("utf-8"))
    assert cred_payload["challenge"] == "chal_1"
    expected_msg = json.dumps(
        {"clientDataHash": "hash_abc", "publicKey": pub_pem},
        separators=(",", ":"),
    ).encode("utf-8")
    pub = serialization.load_pem_public_key(pub_pem.encode("utf-8"))
    assert isinstance(pub, ec.EllipticCurvePublicKey)
    pub.verify(bytes.fromhex(cred_payload["signature"]), expected_msg, ec.ECDSA(hashes.SHA256()))

    # Pattern 2: direct 200 without 403 challenge
    respx.post("https://api.sandbox.due.network/v1/vaults").mock(
        return_value=httpx.Response(200, json={"id": "key_direct", "address": "0xabc"})
    )
    assert (await vault.create_vault(delegated_user_id="del_9"))["id"] == "key_direct"

    # Pattern 2: 403 ACTION_SIGNATURE_REQUIRED -> valid base64url retry -> 200
    raw_cd = b'{"type":"webauthn.get","challenge":"c123"}'
    b64_cd = base64.urlsafe_b64encode(raw_cd).rstrip(b"=").decode("utf-8")
    sign_route = respx.post("https://api.sandbox.due.network/v1/vaults/sign").mock(
        side_effect=[
            httpx.Response(
                403,
                json={
                    "code": "ACTION_SIGNATURE_REQUIRED",
                    "data": {
                        "challengeIdentifier": "chid_s1",
                        "factors": {"Key": {"clientData": b64_cd}},
                    },
                },
            ),
            httpx.Response(200, json={"signature": "0xsig99"}),
        ]
    )
    signed = await vault.sign_hash(vault_key_id="key_direct", hash_hex="0xdeadbeef")
    assert signed == "0xsig99"
    retry_body = json.loads(sign_route.calls[1].request.content.decode("utf-8"))
    assert retry_body["payload"] == {"keyId": "key_direct", "hash": "0xdeadbeef"}
    assert retry_body["signature"]["challengeIdentifier"] == "chid_s1"
    assertion = retry_body["signature"]["firstFactor"]["credentialAssertion"]
    assert assertion["credId"] == "passkey_1"

    # Non-challenge 403 re-raised as-is
    respx.post("https://api.sandbox.due.network/v1/vaults/sign").mock(
        return_value=httpx.Response(403, json={"code": "FORBIDDEN", "message": "No access"})
    )
    with pytest.raises(DueAPIError) as other_403:
        await vault.sign_hash(vault_key_id="key_direct", hash_hex="0x11")
    assert other_403.value.code == "FORBIDDEN"

    # Malformed challenge 403 missing clientData -> 502 vault_challenge_malformed
    respx.post("https://api.sandbox.due.network/v1/vaults/sign").mock(
        return_value=httpx.Response(
            403,
            json={"code": "ACTION_SIGNATURE_REQUIRED", "data": {"challengeIdentifier": "chid_bad"}},
        )
    )
    with pytest.raises(DueAPIError) as malformed_403:
        await vault.sign_hash(vault_key_id="key_direct", hash_hex="0x11")
    assert malformed_403.value.status_code == 502
    assert malformed_403.value.code == "vault_challenge_malformed"

    await due.aclose()


async def test_supabase_client_locking_lifecycle_and_helpers(
    monkeypatch: pytest.MonkeyPatch,
    env,
) -> None:
    unconfigured = SupabaseClient(Settings(supabase_url="", supabase_service_role_key=""))
    with pytest.raises(HTTPException) as sb_err:
        await unconfigured.raw()
    assert sb_err.value.status_code == 503

    created: list[tuple[str, str, object]] = []
    postgrest_aclose = AsyncMock()
    auth_close = AsyncMock()
    fake_async_client = SimpleNamespace(
        _postgrest=SimpleNamespace(aclose=postgrest_aclose),
        auth=SimpleNamespace(close=auth_close),
    )

    async def slow_acreate(url: str, key: str, options: object = None) -> object:
        await asyncio.sleep(0.01)
        created.append((url, key, options))
        return fake_async_client

    monkeypatch.setattr("app.clients.supabase.acreate_client", slow_acreate)
    sb = SupabaseClient(
        Settings(
            supabase_url="https://uruyalkqyuiosbasufpu.supabase.co",
            supabase_service_role_key="sb_secret",
        )
    )
    c1, c2, c3 = await asyncio.gather(sb.raw(), sb.raw(), sb.raw())
    assert c1 is c2 is c3 is fake_async_client
    assert len(created) == 1
    assert created[0][2].auto_refresh_token is False  # type: ignore[attr-defined]
    assert created[0][2].persist_session is False  # type: ignore[attr-defined]

    await sb.aclose()
    postgrest_aclose.assert_awaited_once()
    auth_close.assert_awaited_once()
    assert sb._client is None

    # Non-owned client should NOT be closed by aclose()
    injected = SupabaseClient(env.settings, client=fake_async_client)  # type: ignore[arg-type]
    await injected.aclose()
    postgrest_aclose.assert_awaited_once()
    auth_close.assert_awaited_once()

    # Query/Auth helpers over env.sb_client
    env.fake_db.auth.tokens["tok_ok"] = SimpleNamespace(
        user=SimpleNamespace(id="user-1", email="jane@example.com")
    )
    user_resp = await env.sb_client.get_user_from_token("tok_ok")
    assert user_resp.user.id == "user-1"

    await env.sb_client.insert_one(
        "endorsements",
        {
            "user_id": "user-1",
            "code": "sepa",
            "status": "requested",
            "created_at": "2026-12-04T01:00:00Z",
        },
    )
    await env.sb_client.insert_one(
        "endorsements",
        {
            "user_id": "user-1",
            "code": "ach",
            "status": "approved",
            "created_at": "2026-12-04T02:00:00Z",
        },
    )
    await env.sb_client.upsert_one(
        "endorsements",
        {
            "user_id": "user-1",
            "code": "sepa",
            "status": "approved",
            "created_at": "2026-12-04T03:00:00Z",
        },
        on_conflict="user_id,code",
    )
    assert (
        await env.sb_client.count("endorsements", {"user_id": "user-1", "status": "approved"}) == 2
    )
    one = await env.sb_client.fetch_one("endorsements", {"user_id": "user-1"}, neq={"code": "ach"})
    assert one is not None and one["code"] == "sepa"

    many = await env.sb_client.fetch_many(
        "endorsements",
        {"user_id": "user-1"},
        in_filters={"code": ["sepa", "ach"]},
        gte_filters={"created_at": "2026-12-04T02:00:00Z"},
        order_by="created_at",
        desc=True,
        limit=1,
    )
    assert len(many) == 1 and many[0]["code"] == "sepa"

    updated = await env.sb_client.update("endorsements", {"status": "revoked"}, {"code": "ach"})
    assert len(updated) == 1 and updated[0]["status"] == "revoked"
