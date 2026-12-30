from __future__ import annotations

import ssl
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import aiosmtplib
import httpx
import pytest
import respx
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient

from app.clients.email import EmailClient
from app.core.auth import get_optional_due_account_id, require_verified_user
from app.core.errors import PermissionDeniedError
from app.core.security import hash_opaque_token
from app.db.auth_tokens import create_refresh_token
from app.schemas.auth import CurrentUser
from tests.conftest import DEFAULT_TEST_PASSWORD, DUE_SANDBOX_URL, TestEnv


def test_signup_login_logout_and_canonical_gmail_dedupe(env: TestEnv, client: TestClient) -> None:
    res = client.post(
        "/api/auth/signup",
        json={
            "email": "Jane.Doe+ship@googlemail.com",
            "password": DEFAULT_TEST_PASSWORD,
            "full_name": "Jane Doe",
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["refresh_token"]
    assert "password_hash" not in body["user"]
    assert body["user"]["must_reset_password"] is False

    # Canonical Gmail duplicate fails 409
    dup = client.post(
        "/api/auth/signup",
        json={"email": "janedoe@gmail.com", "password": DEFAULT_TEST_PASSWORD},
    )
    assert dup.status_code == 409
    assert dup.json()["detail"]["code"] == "email_already_registered"

    # Login with canonical alias succeeds; wrong password fails 401
    login = client.post(
        "/api/auth/login",
        json={"email": "janedoe@gmail.com", "password": DEFAULT_TEST_PASSWORD},
    )
    assert login.status_code == 200
    assert login.json()["access_token"]

    bad_pw = client.post(
        "/api/auth/login",
        json={"email": "janedoe@gmail.com", "password": "WrongPassword!"},
    )
    assert bad_pw.status_code == 401
    assert bad_pw.json()["detail"]["code"] == "invalid_credentials"

    # Logout revokes refresh token and is idempotent
    refresh_tok = login.json()["refresh_token"]
    assert client.post("/api/auth/logout", json={"refresh_token": refresh_tok}).status_code == 200
    assert client.post("/api/auth/logout", json={"refresh_token": refresh_tok}).status_code == 200
    assert client.post("/api/auth/refresh", json={"refresh_token": refresh_tok}).status_code == 401


def test_refresh_rotation_and_reuse_revokes_entire_family(env: TestEnv, client: TestClient) -> None:
    signup = client.post(
        "/api/auth/signup",
        json={"email": "rotate@example.com", "password": DEFAULT_TEST_PASSWORD},
    )
    tok1 = signup.json()["refresh_token"]

    rotated = client.post("/api/auth/refresh", json={"refresh_token": tok1})
    assert rotated.status_code == 200
    tok2 = rotated.json()["refresh_token"]
    assert tok2 != tok1

    # Replaying old rotated token revokes the entire token family (including tok2)
    replayed = client.post("/api/auth/refresh", json={"refresh_token": tok1})
    assert replayed.status_code == 401
    assert replayed.json()["detail"]["code"] == "invalid_refresh_token"

    revoked_new = client.post("/api/auth/refresh", json={"refresh_token": tok2})
    assert revoked_new.status_code == 401
    assert revoked_new.json()["detail"]["code"] == "invalid_refresh_token"


async def test_migrated_user_forced_password_reset_blocks_login_and_refresh(
    env: TestEnv, client: TestClient
) -> None:
    user = await env.seed_profile(
        email="legacy@example.com",
        password=None,
        must_reset_password=True,
    )
    raw_refresh = "migrated-existing-refresh-token-value"
    await create_refresh_token(
        user_id=user.id,
        token_hash=hash_opaque_token(raw_refresh),
        family_id=uuid4(),
        expires_at=datetime.now(UTC) + timedelta(days=7),
    )

    # Blocked on both /login and /refresh with 403 password_reset_required
    login_res = client.post(
        "/api/auth/login",
        json={"email": "legacy@example.com", "password": DEFAULT_TEST_PASSWORD},
    )
    assert login_res.status_code == 403
    assert login_res.json()["detail"]["code"] == "password_reset_required"

    refresh_res = client.post("/api/auth/refresh", json={"refresh_token": raw_refresh})
    assert refresh_res.status_code == 403
    assert refresh_res.json()["detail"]["code"] == "password_reset_required"

    # Request reset token (capture delivered URL via DI)
    captured_urls: list[str] = []

    async def capture_email(_self: EmailClient, _email: str, reset_url: str) -> None:
        captured_urls.append(reset_url)

    env.monkeypatch.setattr(EmailClient, "send_password_reset", capture_email)
    forgot = client.post("/api/auth/forgot-password", json={"email": "legacy@example.com"})
    assert forgot.status_code == 200
    assert len(captured_urls) == 1
    reset_token = captured_urls[0].split("token=", 1)[1]

    # Complete reset -> unlocks login, invalidates old refresh & reset tokens
    reset_ok = client.post(
        "/api/auth/reset-password",
        json={"token": reset_token, "new_password": "BrandNewPassword123!"},
    )
    assert reset_ok.status_code == 200

    assert (
        client.post(
            "/api/auth/reset-password",
            json={"token": reset_token, "new_password": "AnotherPassword123!"},
        ).status_code
        == 400
    )
    assert client.post("/api/auth/refresh", json={"refresh_token": raw_refresh}).status_code == 401

    unlocked = client.post(
        "/api/auth/login",
        json={"email": "legacy@example.com", "password": "BrandNewPassword123!"},
    )
    assert unlocked.status_code == 200
    assert unlocked.json()["user"]["must_reset_password"] is False


async def test_forgot_password_smtp_uses_verified_tls_and_hides_smtp_errors(
    env: TestEnv, client: TestClient
) -> None:
    await env.seed_profile(email="smtp-user@example.com")
    env.patch_settings(smtp_host="smtp.example.com", smtp_port=587, smtp_use_tls=True)

    send_mock = AsyncMock()
    env.monkeypatch.setattr(aiosmtplib, "send", send_mock)

    res = client.post("/api/auth/forgot-password", json={"email": "smtp-user@example.com"})
    assert res.status_code == 200
    send_mock.assert_awaited_once()
    assert send_mock.await_args is not None
    assert send_mock.await_args.kwargs["use_tls"] is False
    assert send_mock.await_args.kwargs["start_tls"] is True
    assert isinstance(send_mock.await_args.kwargs["tls_context"], ssl.SSLContext)

    # Port 465 (e.g. Hostinger SMTP) must use implicit TLS instead of STARTTLS
    env.patch_settings(smtp_host="smtp.hostinger.com", smtp_port=465, smtp_use_tls=True)
    send_465 = AsyncMock()
    env.monkeypatch.setattr(aiosmtplib, "send", send_465)
    res_465 = client.post("/api/auth/forgot-password", json={"email": "smtp-user@example.com"})
    assert res_465.status_code == 200
    assert send_465.await_args is not None
    assert send_465.await_args.kwargs["use_tls"] is True
    assert send_465.await_args.kwargs["start_tls"] is False
    assert isinstance(send_465.await_args.kwargs["tls_context"], ssl.SSLContext)

    # SMTP failure must still return generic 200 (never leak user existence via 500)
    env.monkeypatch.setattr(
        aiosmtplib, "send", AsyncMock(side_effect=aiosmtplib.SMTPException("relay down"))
    )
    res_fail = client.post("/api/auth/forgot-password", json={"email": "smtp-user@example.com"})
    assert res_fail.status_code == 200


async def test_me_profile_and_post_onboarding_lock(env: TestEnv, client: TestClient) -> None:
    user = await env.seed_profile(
        email="profile@example.com",
        due_account_id=None,
        account_type=None,
        country=None,
        category=None,
    )
    headers = env.bearer_headers(user.id, user.email)

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert "password_hash" not in me.json()

    # Before Due account creation, onboarding fields can be updated
    upd = client.patch(
        "/api/auth/me",
        headers=headers,
        json={
            "full_name": "Updated Name",
            "account_type": "business",
            "country": "de",
            "category": "logistics",
        },
    )
    assert upd.status_code == 200
    assert upd.json()["country"] == "DE"

    # After due_account_id is set, onboarding fields are locked (403)
    await env.seed_profile(
        user_id=user.id,
        email=user.email,
        due_account_id="acct_locked",
        account_type="business",
        country="DE",
        category="logistics",
    )
    locked = client.patch("/api/auth/me", headers=headers, json={"country": "US"})
    assert locked.status_code == 403
    assert locked.json()["detail"]["code"] == "onboarding_profile_locked"

    # full_name remains editable
    name_ok = client.patch("/api/auth/me", headers=headers, json={"full_name": "New Name"})
    assert name_ok.status_code == 200
    assert name_ok.json()["full_name"] == "New Name"


async def test_auth_rate_limiting_and_deactivated_login(env: TestEnv, client: TestClient) -> None:
    user = await env.seed_profile(email="deact@example.com", status="deactivated")

    # Wrong password on deactivated account returns 401 (never leaks account_blocked)
    wrong_pw = client.post(
        "/api/auth/login",
        json={"email": "deact@example.com", "password": "WrongPassword!"},
    )
    assert wrong_pw.status_code == 401
    assert wrong_pw.json()["detail"]["code"] == "invalid_credentials"

    # Correct password on deactivated account returns 403 account_blocked
    deact = client.post(
        "/api/auth/login",
        json={"email": "deact@example.com", "password": DEFAULT_TEST_PASSWORD},
    )
    assert deact.status_code == 403
    assert deact.json()["detail"]["code"] == "account_blocked"

    # Deactivated user with existing JWT is blocked on GET /api/wallets & /api/meta/schemas
    headers = env.bearer_headers(user.id, user.email)
    assert client.get("/api/wallets", headers=headers).status_code == 403
    assert client.get("/api/meta/schemas", headers=headers).status_code == 403

    env.patch_settings(auth_rate_limit_enabled=True, auth_login_rate_limit=2)
    for _ in range(2):
        r = client.post(
            "/api/auth/reset-password",
            json={"token": "invalid-reset-token-12345", "new_password": DEFAULT_TEST_PASSWORD},
        )
        assert r.status_code == 400
    throttled = client.post(
        "/api/auth/reset-password",
        json={"token": "invalid-reset-token-12345", "new_password": DEFAULT_TEST_PASSWORD},
    )
    assert throttled.status_code == 429
    assert throttled.json()["detail"]["code"] == "rate_limit_exceeded"


async def test_change_password_logout_all_and_reset_token_invalidation(
    env: TestEnv, client: TestClient
) -> None:
    signup = client.post(
        "/api/auth/signup",
        json={"email": "sec@example.com", "password": DEFAULT_TEST_PASSWORD},
    )
    assert signup.status_code == 201
    access1 = signup.json()["access_token"]
    refresh1 = signup.json()["refresh_token"]

    # Second login creates a second session family
    login2 = client.post(
        "/api/auth/login",
        json={"email": "sec@example.com", "password": DEFAULT_TEST_PASSWORD},
    )
    refresh2 = login2.json()["refresh_token"]

    # logout-all revokes both refresh tokens
    out_all = client.post(
        "/api/auth/logout-all",
        headers={"Authorization": f"Bearer {access1}"},
    )
    assert out_all.status_code == 200
    assert client.post("/api/auth/refresh", json={"refresh_token": refresh1}).status_code == 401
    assert client.post("/api/auth/refresh", json={"refresh_token": refresh2}).status_code == 401

    # Fresh login, then change-password revokes old refresh & returns fresh tokens
    login3 = client.post(
        "/api/auth/login",
        json={"email": "sec@example.com", "password": DEFAULT_TEST_PASSWORD},
    )
    access3 = login3.json()["access_token"]
    refresh3 = login3.json()["refresh_token"]

    bad_cur = client.post(
        "/api/auth/change-password",
        headers={"Authorization": f"Bearer {access3}"},
        json={"current_password": "WrongPassword!", "new_password": "UpdatedPassword123!"},
    )
    assert bad_cur.status_code == 401

    changed = client.post(
        "/api/auth/change-password",
        headers={"Authorization": f"Bearer {access3}"},
        json={"current_password": DEFAULT_TEST_PASSWORD, "new_password": "UpdatedPassword123!"},
    )
    assert changed.status_code == 200
    assert changed.json()["refresh_token"] != refresh3
    assert client.post("/api/auth/refresh", json={"refresh_token": refresh3}).status_code == 401

    # Requesting a second forgot-password invalidates the first reset token
    captured_urls: list[str] = []

    async def capture_email(_self: EmailClient, _email: str, reset_url: str) -> None:
        captured_urls.append(reset_url)

    env.monkeypatch.setattr(EmailClient, "send_password_reset", capture_email)
    assert (
        client.post("/api/auth/forgot-password", json={"email": "sec@example.com"}).status_code
        == 200
    )
    assert (
        client.post("/api/auth/forgot-password", json={"email": "sec@example.com"}).status_code
        == 200
    )
    tok_old = captured_urls[0].split("token=", 1)[1]
    tok_new = captured_urls[1].split("token=", 1)[1]
    assert (
        client.post(
            "/api/auth/reset-password",
            json={"token": tok_old, "new_password": "AnotherPassword123!"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/auth/reset-password",
            json={"token": tok_new, "new_password": "AnotherPassword123!"},
        ).status_code
        == 200
    )


@respx.mock
async def test_require_verified_user_blocks_due_deactivated_account(env: TestEnv) -> None:
    user = await env.seed_profile(
        email="deact-sync@example.com",
        due_account_id="acct_deact",
        kyc_status="under_review",
        tos_status="pending",
    )
    respx.get(f"{DUE_SANDBOX_URL}/v1/accounts/acct_deact").mock(
        return_value=httpx.Response(
            200,
            json={
                "status": "deactivated",
                "kyc": {"status": "passed"},
                "tos": {"status": "accepted"},
            },
        )
    )
    with pytest.raises(PermissionDeniedError) as exc_info:
        await require_verified_user(CurrentUser(id=user.id, email=user.email), due=env.due_client)
    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "account_blocked"

    assert await get_optional_due_account_id(None) is None
    assert (
        await get_optional_due_account_id(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials="bad-jwt")
        )
        is None
    )


async def test_cross_user_idor_isolation_across_all_resources(
    env: TestEnv, client: TestClient
) -> None:
    victim = await env.seed_profile(email="victim@example.com", due_account_id="acct_victim")
    attacker = await env.seed_profile(email="attacker@example.com", due_account_id="acct_attacker")

    wallet = await env.seed_wallet(victim.id, due_wallet_id="wlt_v", address="0x" + "1" * 40)
    va = await env.seed_virtual_account(victim.id, wallet_id=wallet.id, due_va_key="va_v")
    rcp = await env.seed_recipient(victim.id, due_recipient_id="rcp_v")
    tf = await env.seed_transfer(victim.id, wallet_id=wallet.id, recipient_id=rcp.id)
    await env.seed_submission(victim.id, "ksub_victim")
    await env.seed_rfi(victim.id, "ir_victim")

    headers = env.bearer_headers(attacker.id, attacker.email)
    assert client.get(f"/api/wallets/{wallet.id}/balance", headers=headers).status_code == 404
    assert client.get(f"/api/virtual-accounts/{va.id}", headers=headers).status_code == 404
    assert (
        client.get(f"/api/virtual-accounts/{va.id}/micro-deposits", headers=headers).status_code
        == 404
    )
    assert client.get(f"/api/recipients/{rcp.id}", headers=headers).status_code == 404
    assert client.delete(f"/api/recipients/{rcp.id}", headers=headers).status_code == 404
    assert client.get(f"/api/transfers/{tf.id}", headers=headers).status_code == 404
    assert (
        client.post(f"/api/transfers/{tf.id}/funding-address", headers=headers).status_code == 404
    )
    assert (
        client.get(f"/api/transfers/{tf.id}/information-requests", headers=headers).status_code
        == 404
    )
    assert (
        client.post("/api/compliance/submissions/ksub_victim/link", headers=headers).status_code
        == 404
    )
    assert client.post("/api/compliance/rfi/ir_victim/link", headers=headers).status_code == 404
