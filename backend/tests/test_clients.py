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

from app.clients.due import (
    DueClient,
    close_due_client,
    extract_items,
    get_due_client,
    require_field,
)
from app.clients.supabase import SupabaseClient
from app.clients.vault import VaultClient
from app.config import Settings
from app.core.errors import DueAPIError
from app.core.security import generate_ec_p256_keypair
from tests.conftest import FakeSupabase


@respx.mock
async def test_due_client_headers_params_errors_and_pooling() -> None:
    missing_key = DueClient(Settings(_env_file=None, due_api_key=""))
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
    respx.get("https://api.sandbox.due.network/v1/bad").mock(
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
    respx.get("https://api.sandbox.due.network/v1/unauth").mock(
        return_value=httpx.Response(401, json={"message": "Bad API key"})
    )
    respx.get("https://api.sandbox.due.network/v1/html_err").mock(
        return_value=httpx.Response(502, text="Bad Gateway HTML")
    )
    respx.get("https://api.sandbox.due.network/v1/bad_200").mock(
        return_value=httpx.Response(200, text="<html>not json</html>")
    )
    respx.get("https://api.sandbox.due.network/v1/timeout").mock(
        side_effect=httpx.ReadTimeout("timed out")
    )
    respx.get("https://api.sandbox.due.network/v1/net_err").mock(
        side_effect=httpx.ConnectError("refused")
    )

    settings = Settings(
        _env_file=None,
        due_api_url="https://api.sandbox.due.network",
        due_fx_url="https://api.due.network/fx",
        due_api_key="dk_live_test",
    )
    async with DueClient(settings) as due:
        out = await due.get(
            "/v1/channels",
            params={"onlyAvailable": "true", "empty": None},
            account_id="acct_1",
        )
        assert out == [{"id": "ch_1"}]
        req = route_channels.calls.last.request
        assert req.headers["Authorization"] == "Bearer dk_live_test"
        assert req.headers["Due-Account-Id"] == "acct_1"
        assert "Due-Delegated-User-Id" not in req.headers
        assert dict(req.url.params) == {"onlyAvailable": "true"}

        first_pool = due._client
        assert first_pool is not None and not first_pool.is_closed

        assert await due.delete("/v1/recipients/rcp_1", account_id="acct_1") == {}
        assert route_del.called
        assert due._client is first_pool

        assert await due.fx_get("/markets", params={"a": "1", "b": None}) == {"pairs": ["EUR/USD"]}
        assert "Authorization" not in route_fx_get.calls.last.request.headers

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

        with pytest.raises(DueAPIError) as e401:
            await due.get("/v1/unauth")
        assert e401.value.status_code == 502
        assert e401.value.code == "due_upstream_unauthorized"

        with pytest.raises(DueAPIError) as text_err:
            await due.get("/v1/html_err")
        assert text_err.value.status_code == 502

        with pytest.raises(DueAPIError) as bad_json:
            await due.get("/v1/bad_200")
        assert bad_json.value.status_code == 502
        assert bad_json.value.code == "due_invalid_json"

        with pytest.raises(DueAPIError) as eto:
            await due.get("/v1/timeout")
        assert eto.value.status_code == 504
        assert eto.value.code == "due_timeout"

        with pytest.raises(DueAPIError) as enet:
            await due.get("/v1/net_err")
        assert enet.value.status_code == 502
        assert enet.value.code == "due_network_error"

    assert first_pool.is_closed
    assert due._client is None

    await close_due_client()
    singleton = get_due_client()
    assert singleton is get_due_client()
    await close_due_client()

    assert extract_items([{"id": "1"}, "bad"]) == [{"id": "1"}]
    assert extract_items({"items": [{"id": "2"}]}) == [{"id": "2"}]
    assert extract_items("unexpected") == []
    with pytest.raises(DueAPIError) as missing_field:
        require_field({}, "id", context="test")
    assert missing_field.value.status_code == 502


@respx.mock
async def test_vault_client_pattern1_pattern2_and_errors() -> None:
    priv, priv_pem, pub_pem = generate_ec_p256_keypair()
    unconfigured = VaultClient(
        due=DueClient(Settings(_env_file=None, due_api_key="dk_1")),
        settings=Settings(_env_file=None, due_vault_credential_id="", due_vault_private_key_pem=""),
    )
    unconfigured_route = respx.post("https://api.sandbox.due.network/v1/vaults").mock(
        return_value=httpx.Response(200, json={"id": "should_not_reach"})
    )
    with pytest.raises(DueAPIError) as cfg_err:
        await unconfigured.create_vault()
    assert cfg_err.value.status_code == 503
    assert cfg_err.value.code == "vault_signing_not_configured"
    assert unconfigured_route.call_count == 0
    await unconfigured._due.aclose()

    due = DueClient(
        Settings(_env_file=None, due_api_url="https://api.sandbox.due.network", due_api_key="dk_1")
    )
    vault = VaultClient(
        due=due,
        settings=Settings(
            _env_file=None,
            due_vault_credential_id="passkey_1",
            due_vault_private_key_pem=priv_pem,
        ),
    )

    # Pattern 1: register_first_credential
    respx.post("https://api.sandbox.due.network/v1/vaults/credentials/init").mock(
        return_value=httpx.Response(200, json={"challenge": "chal_1", "clientDataHash": "hash_abc"})
    )
    cred_route = respx.post("https://api.sandbox.due.network/v1/vaults/credentials").mock(
        return_value=httpx.Response(200, json={"id": "passkey_1", "approveUntil": None})
    )
    reg = await vault.register_first_credential(name="F&L", private_key=priv, public_pem=pub_pem)
    assert reg["id"] == "passkey_1"
    cred_payload = json.loads(cred_route.calls.last.request.content.decode("utf-8"))
    expected_msg = json.dumps(
        {"clientDataHash": "hash_abc", "publicKey": pub_pem}, separators=(",", ":")
    ).encode("utf-8")
    pub = serialization.load_pem_public_key(pub_pem.encode("utf-8"))
    assert isinstance(pub, ec.EllipticCurvePublicKey)
    pub.verify(bytes.fromhex(cred_payload["signature"]), expected_msg, ec.ECDSA(hashes.SHA256()))

    # Pattern 2: 403 ACTION_SIGNATURE_REQUIRED challenge-response on create_vault and sign_hash
    client_data_b64 = (
        base64.urlsafe_b64encode(b'{"challenge":"sign_me"}').rstrip(b"=").decode("utf-8")
    )
    create_vault_route = respx.post("https://api.sandbox.due.network/v1/vaults").mock(
        side_effect=[
            httpx.Response(
                403,
                json={
                    "code": "ACTION_SIGNATURE_REQUIRED",
                    "data": {
                        "challengeIdentifier": "chid_v1",
                        "factors": {"Key": {"clientData": client_data_b64}},
                    },
                },
            ),
            httpx.Response(200, json={"id": "key_created", "address": "0xvault1"}),
        ]
    )
    created_vault = await vault.create_vault()
    assert created_vault == {"id": "key_created", "address": "0xvault1"}
    vault_retry_body = json.loads(create_vault_route.calls[1].request.content.decode("utf-8"))
    assert vault_retry_body["signature"]["challengeIdentifier"] == "chid_v1"
    assertion = vault_retry_body["signature"]["firstFactor"]["credentialAssertion"]
    assert assertion["credId"] == "passkey_1"
    assert assertion["clientData"] == client_data_b64

    sign_route = respx.post("https://api.sandbox.due.network/v1/vaults/sign").mock(
        side_effect=[
            httpx.Response(
                403,
                json={
                    "code": "ACTION_SIGNATURE_REQUIRED",
                    "data": {
                        "challengeIdentifier": "chid_s1",
                        "factors": {"Key": {"clientData": client_data_b64}},
                    },
                },
            ),
            httpx.Response(200, json={"signature": "0xsig99"}),
        ]
    )
    assert await vault.sign_hash(vault_key_id="key_direct", hash_hex="0xdeadbeef") == "0xsig99"
    retry_body = json.loads(sign_route.calls[1].request.content.decode("utf-8"))
    assert retry_body["payload"] == {"keyId": "key_direct", "hash": "0xdeadbeef"}
    assert retry_body["signature"]["challengeIdentifier"] == "chid_s1"

    # Non-challenge 403 re-raised as-is
    respx.post("https://api.sandbox.due.network/v1/vaults/sign").mock(
        return_value=httpx.Response(403, json={"code": "FORBIDDEN", "message": "No access"})
    )
    with pytest.raises(DueAPIError) as other_403:
        await vault.sign_hash(vault_key_id="key_direct", hash_hex="0x11")
    assert other_403.value.code == "FORBIDDEN"

    # Malformed challenge 403 -> 502 vault_challenge_malformed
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
    monkeypatch: pytest.MonkeyPatch, env
) -> None:
    unconfigured = SupabaseClient(
        Settings(_env_file=None, supabase_url="", supabase_service_role_key="")
    )
    with pytest.raises(DueAPIError) as sb_err:
        await unconfigured.fetch_many("profiles")
    assert sb_err.value.status_code == 503

    created: list[tuple[str, str, object]] = []
    postgrest_aclose = AsyncMock()
    auth_close = AsyncMock()
    fake_backend = FakeSupabase({"profiles": [{"id": "user-1", "email": "jane@example.com"}]})
    fake_backend.auth.tokens["tok_1"] = SimpleNamespace(user=SimpleNamespace(id="user-1"))
    fake_async_client = SimpleNamespace(
        table=fake_backend.table,
        _postgrest=SimpleNamespace(aclose=postgrest_aclose),
        auth=SimpleNamespace(get_user=fake_backend.auth.get_user, close=auth_close),
    )

    async def slow_acreate(url: str, key: str, options: object = None) -> object:
        await asyncio.sleep(0.01)
        created.append((url, key, options))
        return fake_async_client

    monkeypatch.setattr("app.clients.supabase.acreate_client", slow_acreate)
    sb = SupabaseClient(
        Settings(
            _env_file=None,
            supabase_url="https://example.supabase.co",
            supabase_service_role_key="sb_secret",
        )
    )
    rows, auth_res, one_row = await asyncio.gather(
        sb.fetch_many("profiles"),
        sb.get_user_from_token("tok_1"),
        sb.fetch_one("profiles", {"id": "user-1"}),
    )
    assert len(created) == 1
    assert len(rows) == 1 and rows[0]["id"] == "user-1"
    assert auth_res.user.id == "user-1"
    assert one_row is not None and one_row["email"] == "jane@example.com"
    await sb.aclose()
    postgrest_aclose.assert_awaited_once()
    auth_close.assert_awaited_once()

    injected = SupabaseClient(env.settings, client=fake_async_client)  # type: ignore[arg-type]
    await injected.aclose()
    postgrest_aclose.assert_awaited_once()

    await env.sb_client.upsert_one(
        "endorsements",
        {
            "user_id": "user-1",
            "code": "sepa",
            "status": "requested",
            "created_at": "2026-12-04T01:00:00Z",
        },
        on_conflict="user_id,code",
    )
    await env.sb_client.upsert_one(
        "endorsements",
        {
            "user_id": "user-1",
            "code": "ach",
            "status": "approved",
            "created_at": "2026-12-04T02:00:00Z",
        },
        on_conflict="user_id,code",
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
    one = await env.sb_client.fetch_one("endorsements", {"user_id": "user-1", "code": "sepa"})
    assert one is not None and one["status"] == "approved"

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
