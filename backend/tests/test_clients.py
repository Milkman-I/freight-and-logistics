import base64
import json
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from typing import Any

import httpx
import pytest
import respx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.clients.due import (
    DueClient,
    close_due_client,
    extract_items,
    get_due_client,
    require_field,
)
from app.clients.vault import VaultClient
from app.config import Settings
from app.core.due_errors import DueErrorCode
from app.core.errors import DueAPIError
from app.core.security import generate_ec_p256_keypair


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
async def test_due_client_429_retry_after_float_http_date_and_clamping(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorded_delays: list[float] = []

    async def fake_sleep(delay: float) -> None:
        recorded_delays.append(delay)

    monkeypatch.setattr("app.clients.due.asyncio.sleep", fake_sleep)

    future_http_date = format_datetime(datetime.now(UTC) + timedelta(seconds=3), usegmt=True)
    past_http_date = format_datetime(datetime.now(UTC) - timedelta(seconds=30), usegmt=True)

    respx.get("https://api.sandbox.due.network/v1/rate_float").mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "0.5"}, json={"message": "slow"}),
            httpx.Response(429, headers={"Retry-After": "99.5"}, json={"message": "slow"}),
            httpx.Response(429, headers={"Retry-After": "-2"}, json={"message": "slow"}),
            httpx.Response(200, json={"ok": True}),
        ]
    )
    respx.get("https://api.sandbox.due.network/v1/rate_date").mock(
        side_effect=[
            httpx.Response(
                429, headers={"Retry-After": future_http_date}, json={"message": "slow"}
            ),
            httpx.Response(429, headers={"Retry-After": past_http_date}, json={"message": "slow"}),
            httpx.Response(429, headers={"Retry-After": "garbage"}, json={"message": "slow"}),
            httpx.Response(200, json={"ok": True}),
        ]
    )

    settings = Settings(
        _env_file=None,
        due_api_url="https://api.sandbox.due.network",
        due_api_key="dk_retry_test",
    )
    async with DueClient(settings) as due:
        assert await due.get("/v1/rate_float") == {"ok": True}
        assert recorded_delays == [0.5, 5.0, 0.0]

        recorded_delays.clear()
        assert await due.get("/v1/rate_date") == {"ok": True}
        assert len(recorded_delays) == 3
        assert 0.0 < recorded_delays[0] <= 5.0
        assert recorded_delays[1] == 0.0
        # attempt index 2 fallback -> 0.25 * (2 ** 2) == 1.0
        assert recorded_delays[2] == pytest.approx(1.0)


@respx.mock
async def test_due_client_paginate_items_repeated_cursor_guard(
    caplog: pytest.LogCaptureFixture,
) -> None:
    route = respx.get("https://api.sandbox.due.network/v1/items").mock(
        side_effect=[
            httpx.Response(200, json={"items": [{"id": "1"}], "next": "cur_a"}),
            httpx.Response(200, json={"items": [{"id": "2"}], "next": "cur_a"}),
            httpx.Response(200, json={"items": [{"id": "3"}], "next": "cur_b"}),
        ]
    )
    settings = Settings(
        _env_file=None,
        due_api_url="https://api.sandbox.due.network",
        due_api_key="dk_page_test",
    )
    with caplog.at_level("WARNING"):
        async with DueClient(settings) as due:
            items = await due.paginate_items("/v1/items", max_pages=10)

    assert items == [{"id": "1"}, {"id": "2"}]
    assert route.call_count == 2
    assert any("repeated cursor" in rec.message.lower() for rec in caplog.records)


@respx.mock
async def test_due_client_post_or_recover() -> None:
    settings = Settings(
        _env_file=None,
        due_api_url="https://api.sandbox.due.network",
        due_api_key="dk_recover_test",
    )
    respx.post("https://api.sandbox.due.network/v1/ok").mock(
        return_value=httpx.Response(200, json={"id": "created_1"})
    )
    respx.post("https://api.sandbox.due.network/v1/non_dict").mock(
        return_value=httpx.Response(200, json=["not", "a", "dict"])
    )
    respx.post("https://api.sandbox.due.network/v1/conflict_found").mock(
        return_value=httpx.Response(
            400,
            json={
                "code": DueErrorCode.VIRTUAL_ACCOUNT_ALREADY_EXISTS.value,
                "message": "Already exists",
            },
        )
    )
    respx.post("https://api.sandbox.due.network/v1/conflict_missing").mock(
        return_value=httpx.Response(409, json={"code": "conflict", "message": "Duplicate"})
    )
    respx.post("https://api.sandbox.due.network/v1/other_err").mock(
        return_value=httpx.Response(422, json={"code": "INVALID_FIELD", "message": "Bad"})
    )

    recover_called = 0

    async def recover_hit() -> dict[str, Any] | None:
        nonlocal recover_called
        recover_called += 1
        return {"id": "existing_1"}

    async def recover_miss() -> dict[str, Any] | None:
        nonlocal recover_called
        recover_called += 1
        return None

    async with DueClient(settings) as due:
        ok = await due.post_or_recover(
            "/v1/ok",
            json_body={"a": 1},
            conflict_codes=(DueErrorCode.VIRTUAL_ACCOUNT_ALREADY_EXISTS,),
            recover=recover_hit,
        )
        assert ok == {"id": "created_1"}
        assert recover_called == 0

        with pytest.raises(DueAPIError) as bad_type:
            await due.post_or_recover(
                "/v1/non_dict",
                json_body={},
                conflict_codes=(DueErrorCode.VIRTUAL_ACCOUNT_ALREADY_EXISTS,),
                recover=recover_hit,
            )
        assert bad_type.value.status_code == 502
        assert bad_type.value.code == "due_malformed_response"

        recovered = await due.post_or_recover(
            "/v1/conflict_found",
            json_body={},
            conflict_codes=(DueErrorCode.VIRTUAL_ACCOUNT_ALREADY_EXISTS,),
            recover=recover_hit,
            account_id="acct_1",
        )
        assert recovered == {"id": "existing_1"}
        assert recover_called == 1

        with pytest.raises(DueAPIError) as miss_err:
            await due.post_or_recover(
                "/v1/conflict_missing",
                json_body={},
                conflict_codes=(DueErrorCode.WALLET_ALREADY_EXISTS,),
                recover=recover_miss,
            )
        assert miss_err.value.status_code == 409
        assert recover_called == 2

        with pytest.raises(DueAPIError) as other_err:
            await due.post_or_recover(
                "/v1/other_err",
                json_body={},
                conflict_codes=(DueErrorCode.WALLET_ALREADY_EXISTS,),
                recover=recover_hit,
            )
        assert other_err.value.status_code == 422
        assert recover_called == 2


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


@respx.mock
async def test_vault_client_malformed_pem_key_caching_and_malformed_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    due = DueClient(
        Settings(_env_file=None, due_api_url="https://api.sandbox.due.network", due_api_key="dk_1")
    )

    # Malformed PEM -> 503 vault_signing_invalid
    bad_pem_vault = VaultClient(
        due=due,
        settings=Settings(
            _env_file=None,
            due_vault_credential_id="passkey_bad",
            due_vault_private_key_pem="not-a-valid-pem",
        ),
    )
    with pytest.raises(DueAPIError) as bad_pem_err:
        await bad_pem_vault.create_vault()
    assert bad_pem_err.value.status_code == 503
    assert bad_pem_err.value.code == "vault_signing_invalid"

    # Non-P256 key (Ed25519) -> TypeError wrapped as 503 vault_signing_invalid
    ed_pem = (
        Ed25519PrivateKey.generate()
        .private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        .decode("utf-8")
    )
    wrong_key_vault = VaultClient(
        due=due,
        settings=Settings(
            _env_file=None,
            due_vault_credential_id="passkey_ed",
            due_vault_private_key_pem=ed_pem,
        ),
    )
    with pytest.raises(DueAPIError) as wrong_key_err:
        await wrong_key_vault.create_vault()
    assert wrong_key_err.value.status_code == 503
    assert wrong_key_err.value.code == "vault_signing_invalid"

    # Valid PEM is parsed once and cached across calls
    _, priv_pem, _ = generate_ec_p256_keypair()
    load_calls = 0
    import app.clients.vault as vault_mod

    real_loader = vault_mod.load_ec_private_key

    def counting_loader(pem: str) -> ec.EllipticCurvePrivateKey:
        nonlocal load_calls
        load_calls += 1
        return real_loader(pem)

    monkeypatch.setattr(vault_mod, "load_ec_private_key", counting_loader)

    respx.post("https://api.sandbox.due.network/v1/vaults").mock(
        return_value=httpx.Response(200, json={"id": "key_1", "address": "0x1"})
    )
    respx.post("https://api.sandbox.due.network/v1/vaults/sign").mock(
        return_value=httpx.Response(200, json={"signature": "0xsig"})
    )

    cached_vault = VaultClient(
        due=due,
        settings=Settings(
            _env_file=None,
            due_vault_credential_id="passkey_ok",
            due_vault_private_key_pem=priv_pem,
        ),
    )
    assert await cached_vault.create_vault() == {"id": "key_1", "address": "0x1"}
    assert await cached_vault.sign_hash(vault_key_id="key_1", hash_hex="0xabc") == "0xsig"
    assert load_calls == 1

    # Non-dict response in _challenge_response -> 502 due_malformed_response
    respx.post("https://api.sandbox.due.network/v1/vaults").mock(
        return_value=httpx.Response(200, json=["unexpected-list"])
    )
    with pytest.raises(DueAPIError) as bad_resp:
        await cached_vault.create_vault()
    assert bad_resp.value.status_code == 502
    assert bad_resp.value.code == "due_malformed_response"

    await due.aclose()
