import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings
from app.core.auth import get_current_user
from app.core.errors import DueAPIError, due_api_error_handler, sqlalchemy_error_handler
from app.core.rate_limit import reset_auth_rate_limiter
from app.core.security import decode_access_token, hash_opaque_token, hash_password
from app.db import auth_tokens, profiles
from app.routers import auth as auth_router
from app.services.auth import get_password_reset_email_sender
from tests.conftest import TestEnv, make_test_settings


def _make_auth_app() -> FastAPI:
    """Create a minimal FastAPI app with auth routes and unified error handlers."""
    auth_app = FastAPI()
    auth_app.add_exception_handler(DueAPIError, due_api_error_handler)
    auth_app.add_exception_handler(SQLAlchemyError, sqlalchemy_error_handler)
    auth_app.include_router(auth_router.router)
    return auth_app


def test_signup_creates_user_returns_tokens_and_rejects_canonical_gmail_duplicate(
    env: TestEnv,
) -> None:
    app = _make_auth_app()
    with TestClient(app) as client:
        res = client.post(
            "/api/auth/signup",
            json={
                "email": "  jdoe@gmail.com ",
                "password": "StrongPassword123!",
                "full_name": "Jane Doe",
            },
        )
        assert res.status_code == 201
        body = res.json()
        assert body["token_type"] == "bearer"
        assert body["expires_in"] == env.settings.jwt_access_token_ttl_minutes * 60
        assert body["access_token"]
        assert body["refresh_token"]
        assert body["user"]["email"] == "jdoe@gmail.com"
        assert body["user"]["full_name"] == "Jane Doe"
        assert body["user"]["status"] == "active"
        assert body["user"]["must_reset_password"] is False
        assert body["user"]["app_fee_bps"] == env.settings.default_app_fee_bps
        assert Decimal(str(body["user"]["app_fee_amount"])) == env.settings.default_app_fee_amount
        assert "password_hash" not in body["user"]

        # Access token decodes cleanly to the created user's UUID
        current_user = decode_access_token(body["access_token"], env.settings)
        assert current_user.id == UUID(body["user"]["id"])
        assert current_user.email == "jdoe@gmail.com"

        # Canonical Gmail duplicate (dots + plus tag + googlemail.com) -> 409
        dup = client.post(
            "/api/auth/signup",
            json={
                "email": "J.Doe+1@googlemail.com",
                "password": "AnotherPassword123!",
                "full_name": "Duplicate User",
            },
        )
        assert dup.status_code == 409
        assert dup.json()["detail"]["code"] == "email_already_registered"

        # Degenerate Gmail local parts that collapse to empty -> 422
        for bad_email in ("...@gmail.com", "+tag@gmail.com"):
            bad_res = client.post(
                "/api/auth/signup",
                json={
                    "email": bad_email,
                    "password": "StrongPassword123!",
                    "full_name": "Bad Email",
                },
            )
            assert bad_res.status_code == 422


async def test_login_success_wrong_password_unknown_email_and_deactivated(env: TestEnv) -> None:
    await env.seed_profile(
        email="active@example.com",
        password_hash=hash_password("CorrectPass123!"),
        status="active",
    )
    await env.seed_profile(
        email="blocked@example.com",
        password_hash=hash_password("CorrectPass123!"),
        status="deactivated",
    )

    app = _make_auth_app()
    with TestClient(app) as client:
        ok = client.post(
            "/api/auth/login",
            json={"email": "ACTIVE@example.com", "password": "CorrectPass123!"},
        )
        assert ok.status_code == 200
        data = ok.json()
        assert data["access_token"]
        assert data["refresh_token"]
        assert data["user"]["email"] == "active@example.com"
        assert "password_hash" not in data["user"]

        wrong_pw = client.post(
            "/api/auth/login",
            json={"email": "active@example.com", "password": "WrongPassword!"},
        )
        assert wrong_pw.status_code == 401
        assert wrong_pw.json()["detail"]["code"] == "invalid_credentials"

        unknown = client.post(
            "/api/auth/login",
            json={"email": "nobody@example.com", "password": "CorrectPass123!"},
        )
        assert unknown.status_code == 401
        assert unknown.json()["detail"]["code"] == "invalid_credentials"

        blocked = client.post(
            "/api/auth/login",
            json={"email": "blocked@example.com", "password": "CorrectPass123!"},
        )
        assert blocked.status_code == 403
        assert blocked.json()["detail"]["code"] == "account_blocked"


async def test_migrated_user_forced_password_reset_full_flow(env: TestEnv) -> None:
    """Review Focus #2: migrated user must reset password before login or refresh."""
    migrated = await env.seed_profile(
        email="migrated@example.com",
        password_hash=None,
        must_reset_password=True,
        status="active",
    )
    # Seed a pre-existing refresh token for this migrated user
    raw_existing_rt = "existing-refresh-token-value-1234567890"
    await auth_tokens.create_refresh_token(
        user_id=migrated.id,
        token_hash=hash_opaque_token(raw_existing_rt),
        family_id=UUID("11111111-1111-1111-1111-111111111111"),
        expires_at=datetime.now(UTC) + timedelta(days=7),
    )

    sent_emails: list[tuple[str, str]] = []

    async def fake_sender(to_email: str, reset_url: str, _settings: Settings) -> None:
        sent_emails.append((to_email, reset_url))

    app = _make_auth_app()
    app.dependency_overrides[get_password_reset_email_sender] = lambda: fake_sender

    with TestClient(app) as client:
        # Login blocked with 403 password_reset_required
        r_login = client.post(
            "/api/auth/login",
            json={"email": "migrated@example.com", "password": "AnyPassword123!"},
        )
        assert r_login.status_code == 403
        assert r_login.json()["detail"]["code"] == "password_reset_required"

        # Refresh also blocked with 403 password_reset_required
        r_refresh = client.post(
            "/api/auth/refresh",
            json={"refresh_token": raw_existing_rt},
        )
        assert r_refresh.status_code == 403
        assert r_refresh.json()["detail"]["code"] == "password_reset_required"

        # Forgot-password returns generic message (never leaks raw token)
        r_forgot = client.post(
            "/api/auth/forgot-password",
            json={"email": "migrated@example.com"},
        )
        assert r_forgot.status_code == 200
        assert "reset link" in r_forgot.json()["message"].lower()
        assert len(sent_emails) == 1
        to_email, reset_url = sent_emails[0]
        assert to_email == "migrated@example.com"
        assert "?token=" in reset_url
        raw_reset_token = reset_url.split("?token=", 1)[1]
        assert raw_reset_token not in r_forgot.text

        # Unknown email also returns the same generic 200 without sending email
        r_unknown = client.post(
            "/api/auth/forgot-password",
            json={"email": "unknown@example.com"},
        )
        assert r_unknown.status_code == 200
        assert r_unknown.json() == r_forgot.json()
        assert len(sent_emails) == 1

        # Complete reset-password
        r_reset = client.post(
            "/api/auth/reset-password",
            json={"token": raw_reset_token, "new_password": "BrandNewPassword123!"},
        )
        assert r_reset.status_code == 200
        assert r_reset.json()["message"] == "Password updated successfully."

        # Profile updated: Argon2id hash set and must_reset_password cleared
        updated = await profiles.get_profile(migrated.id)
        assert updated is not None
        assert updated.password_hash is not None
        assert updated.password_hash.startswith("$argon2id$")
        assert updated.must_reset_password is False

        # Prior refresh token was revoked by reset-password
        prior_rt = await auth_tokens.get_refresh_token_by_hash(hash_opaque_token(raw_existing_rt))
        assert prior_rt is not None
        assert prior_rt.revoked_at is not None

        # Reusing the same reset token fails with 400
        r_reuse = client.post(
            "/api/auth/reset-password",
            json={"token": raw_reset_token, "new_password": "AnotherPassword123!"},
        )
        assert r_reuse.status_code == 400
        assert r_reuse.json()["detail"]["code"] == "invalid_or_expired_reset_token"

        # Login now succeeds with the new password
        r_login_ok = client.post(
            "/api/auth/login",
            json={"email": "migrated@example.com", "password": "BrandNewPassword123!"},
        )
        assert r_login_ok.status_code == 200
        assert r_login_ok.json()["user"]["must_reset_password"] is False


async def test_forgot_password_dev_logger_fallback(
    env: TestEnv, caplog: pytest.LogCaptureFixture
) -> None:
    await env.seed_profile(email="devlog@example.com", password_hash=hash_password("Pass12345!"))
    app = _make_auth_app()
    with caplog.at_level(logging.INFO, logger="app.services.auth"), TestClient(app) as client:
        res = client.post("/api/auth/forgot-password", json={"email": "devlog@example.com"})
        assert res.status_code == 200
        assert any("/reset-password?token=" in rec.getMessage() for rec in caplog.records)


def test_refresh_rotation_and_reuse_detection_revokes_entire_family(env: TestEnv) -> None:
    """Review Focus #1: replaying a rotated refresh token revokes the entire token family."""
    app = _make_auth_app()
    with TestClient(app) as client:
        signup = client.post(
            "/api/auth/signup",
            json={"email": "rotate@example.com", "password": "StrongPassword123!"},
        )
        assert signup.status_code == 201
        rt_1 = signup.json()["refresh_token"]

        # First refresh rotates rt_1 -> rt_2
        ref1 = client.post("/api/auth/refresh", json={"refresh_token": rt_1})
        assert ref1.status_code == 200
        rt_2 = ref1.json()["refresh_token"]
        assert rt_2 != rt_1

        # Replaying OLD rt_1 -> 401 AND revokes entire family (including rt_2!)
        replay = client.post("/api/auth/refresh", json={"refresh_token": rt_1})
        assert replay.status_code == 401
        assert replay.json()["detail"]["code"] == "invalid_refresh_token"

        # Now rt_2 is also rejected with 401
        after_compromise = client.post("/api/auth/refresh", json={"refresh_token": rt_2})
        assert after_compromise.status_code == 401
        assert after_compromise.json()["detail"]["code"] == "invalid_refresh_token"


def test_logout_revokes_refresh_token_and_is_idempotent(env: TestEnv) -> None:
    app = _make_auth_app()
    with TestClient(app) as client:
        signup = client.post(
            "/api/auth/signup",
            json={"email": "logout@example.com", "password": "StrongPassword123!"},
        )
        rt = signup.json()["refresh_token"]

        out1 = client.post("/api/auth/logout", json={"refresh_token": rt})
        assert out1.status_code == 200
        assert out1.json() == {"message": "Signed out."}

        # Idempotent repeat logout
        out2 = client.post("/api/auth/logout", json={"refresh_token": rt})
        assert out2.status_code == 200
        assert out2.json() == {"message": "Signed out."}

        # Revoked refresh token cannot refresh
        ref = client.post("/api/auth/refresh", json={"refresh_token": rt})
        assert ref.status_code == 401
        assert ref.json()["detail"]["code"] == "invalid_refresh_token"


async def test_me_get_and_patch_with_post_onboarding_lock(env: TestEnv) -> None:
    app = _make_auth_app()
    with TestClient(app) as client:
        signup = client.post(
            "/api/auth/signup",
            json={
                "email": "profile@example.com",
                "password": "StrongPassword123!",
                "full_name": "Initial Name",
            },
        )
        assert signup.status_code == 201
        token = signup.json()["access_token"]
        user_id = UUID(signup.json()["user"]["id"])
        headers = {"Authorization": f"Bearer {token}"}

        # GET /api/auth/me returns profile without password_hash
        me = client.get("/api/auth/me", headers=headers)
        assert me.status_code == 200
        me_data = me.json()
        assert me_data["id"] == str(user_id)
        assert me_data["full_name"] == "Initial Name"
        assert "password_hash" not in me_data

        # PATCH /api/auth/me rejects whitespace-only category
        bad_cat = client.patch(
            "/api/auth/me",
            headers=headers,
            json={"category": "   "},
        )
        assert bad_cat.status_code == 422

        # PATCH /api/auth/me updates fields, strips category, and uppercases country
        patch_pre = client.patch(
            "/api/auth/me",
            headers=headers,
            json={
                "full_name": "Updated Name",
                "account_type": "business",
                "country": "gb",
                "category": "  freight_forwarder  ",
            },
        )
        assert patch_pre.status_code == 200
        patched = patch_pre.json()
        assert patched["full_name"] == "Updated Name"
        assert patched["account_type"] == "business"
        assert patched["country"] == "GB"
        assert patched["category"] == "freight_forwarder"

        # Simulate onboarding started (due_account_id set)
        await profiles.update_profile(user_id, due_account_id="acct_due_locked_1")

        # Updating full_name is still permitted after onboarding
        patch_name = client.patch(
            "/api/auth/me",
            headers=headers,
            json={"full_name": "Post-Onboarding Name"},
        )
        assert patch_name.status_code == 200
        assert patch_name.json()["full_name"] == "Post-Onboarding Name"

        # Attempting to modify country, account_type, or category -> 403 onboarding_profile_locked
        for locked_payload in (
            {"country": "US"},
            {"account_type": "individual"},
            {"category": "employed"},
        ):
            locked = client.patch("/api/auth/me", headers=headers, json=locked_payload)
            assert locked.status_code == 403
            assert locked.json()["detail"]["code"] == "onboarding_profile_locked"


def test_rate_limiter_enforces_limits_and_trusted_proxy_headers(
    env: TestEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    limited_settings = make_test_settings(
        auth_rate_limit_enabled=True,
        auth_login_rate_limit=2,
        auth_rate_limit_window_seconds=60,
        trusted_proxy_ips="testclient,10.0.0.1",
    )
    for mod_name in ("app.core.rate_limit", "app.services.auth", "app.core.auth"):
        mod = __import__(mod_name, fromlist=["*"])
        if hasattr(mod, "get_settings"):
            monkeypatch.setattr(mod, "get_settings", lambda: limited_settings)
    reset_auth_rate_limiter()

    app = _make_auth_app()
    with TestClient(app) as client:
        # Trusted proxy ("testclient") forwards rightmost untrusted IP 203.0.113.10
        for _ in range(2):
            res = client.post(
                "/api/auth/login",
                json={"email": "user1@example.com", "password": "wrong"},
                headers={"X-Forwarded-For": "1.1.1.1, 203.0.113.10, 10.0.0.1"},
            )
            assert res.status_code == 401

        # 3rd request from same rightmost untrusted IP -> 429 rate_limit_exceeded
        blocked = client.post(
            "/api/auth/login",
            json={"email": "different@example.com", "password": "wrong"},
            headers={"X-Forwarded-For": "9.9.9.9, 203.0.113.10, 10.0.0.1"},
        )
        assert blocked.status_code == 429
        assert blocked.json()["detail"]["code"] == "rate_limit_exceeded"

        # Different untrusted IP succeeds (until its own limit)
        other_ip = client.post(
            "/api/auth/login",
            json={"email": "other@example.com", "password": "wrong"},
            headers={"X-Forwarded-For": "198.51.100.77"},
        )
        assert other_ip.status_code == 401

    # Now verify untrusted peer CANNOT spoof X-Forwarded-For
    untrusted_settings = make_test_settings(
        auth_rate_limit_enabled=True,
        auth_login_rate_limit=2,
        auth_rate_limit_window_seconds=60,
        trusted_proxy_ips="127.0.0.1",  # "testclient" is NOT trusted
    )
    for mod_name in ("app.core.rate_limit", "app.services.auth", "app.core.auth"):
        mod = __import__(mod_name, fromlist=["*"])
        if hasattr(mod, "get_settings"):
            monkeypatch.setattr(mod, "get_settings", lambda: untrusted_settings)
    reset_auth_rate_limiter()

    with TestClient(app) as client:
        for i in range(2):
            res = client.post(
                "/api/auth/login",
                json={"email": f"u{i}@example.com", "password": "wrong"},
                headers={"X-Forwarded-For": f"198.51.100.{i + 1}"},
            )
            assert res.status_code == 401

        # Spoofing a brand-new X-Forwarded-For still hits the peer's rate limit -> 429
        spoofed = client.post(
            "/api/auth/login",
            json={"email": "u3@example.com", "password": "wrong"},
            headers={"X-Forwarded-For": "198.51.100.99"},
        )
        assert spoofed.status_code == 429
        assert spoofed.json()["detail"]["code"] == "rate_limit_exceeded"


async def test_get_current_user_dependency_override_uses_uuid(env: TestEnv) -> None:
    profile = await env.seed_profile(email="override@example.com", full_name="Override User")
    app = _make_auth_app()
    cu = env.set_user(profile.id, profile.email)
    assert isinstance(cu.id, UUID)
    app.dependency_overrides[get_current_user] = lambda: cu

    with TestClient(app) as client:
        res = client.get("/api/auth/me")
        assert res.status_code == 200
        assert res.json()["id"] == str(profile.id)


async def test_refresh_expired_deactivated_and_concurrent_race(
    env: TestEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    active_user = await env.seed_profile(
        email="race@example.com",
        password_hash=hash_password("StrongPass123!"),
        status="active",
    )
    deactivated_user = await env.seed_profile(
        email="deact_ref@example.com",
        password_hash=hash_password("StrongPass123!"),
        status="deactivated",
    )

    expired_raw = "expired-refresh-token-1234567890"
    await auth_tokens.create_refresh_token(
        user_id=active_user.id,
        token_hash=hash_opaque_token(expired_raw),
        family_id=UUID("22222222-2222-2222-2222-222222222222"),
        expires_at=datetime.now(UTC) - timedelta(minutes=1),
    )

    deact_raw = "deactivated-user-refresh-token-1234567890"
    await auth_tokens.create_refresh_token(
        user_id=deactivated_user.id,
        token_hash=hash_opaque_token(deact_raw),
        family_id=UUID("33333333-3333-3333-3333-333333333333"),
        expires_at=datetime.now(UTC) + timedelta(days=7),
    )

    race_family = UUID("44444444-4444-4444-4444-444444444444")
    race_raw = "race-refresh-token-1234567890"
    sibling_raw = "race-sibling-refresh-token-1234567890"
    await auth_tokens.create_refresh_token(
        user_id=active_user.id,
        token_hash=hash_opaque_token(race_raw),
        family_id=race_family,
        expires_at=datetime.now(UTC) + timedelta(days=7),
    )
    await auth_tokens.create_refresh_token(
        user_id=active_user.id,
        token_hash=hash_opaque_token(sibling_raw),
        family_id=race_family,
        expires_at=datetime.now(UTC) + timedelta(days=7),
    )

    app = _make_auth_app()
    with TestClient(app) as client:
        r_exp = client.post("/api/auth/refresh", json={"refresh_token": expired_raw})
        assert r_exp.status_code == 401
        assert r_exp.json()["detail"]["code"] == "invalid_refresh_token"

        r_deact = client.post("/api/auth/refresh", json={"refresh_token": deact_raw})
        assert r_deact.status_code == 403
        assert r_deact.json()["detail"]["code"] == "account_blocked"

        async def _raise_race(*_args: object, **_kwargs: object) -> object:
            raise ValueError("refresh_token_already_revoked")

        monkeypatch.setattr("app.services.auth.rotate_refresh_token", _raise_race)
        r_race = client.post("/api/auth/refresh", json={"refresh_token": race_raw})
        assert r_race.status_code == 401
        assert r_race.json()["detail"]["code"] == "invalid_refresh_token"

    # Family revocation on concurrent race must revoke sibling tokens too
    sibling = await auth_tokens.get_refresh_token_by_hash(hash_opaque_token(sibling_raw))
    assert sibling is not None
    assert sibling.revoked_at is not None


def test_per_email_canonical_rate_limit_across_different_ips(
    env: TestEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    limited_settings = make_test_settings(
        auth_rate_limit_enabled=True,
        auth_login_rate_limit=2,
        auth_rate_limit_window_seconds=60,
        trusted_proxy_ips="testclient",
    )
    for mod_name in ("app.core.rate_limit", "app.services.auth", "app.core.auth"):
        mod = __import__(mod_name, fromlist=["*"])
        if hasattr(mod, "get_settings"):
            monkeypatch.setattr(mod, "get_settings", lambda: limited_settings)
    reset_auth_rate_limiter()

    app = _make_auth_app()
    with TestClient(app) as client:
        r1 = client.post(
            "/api/auth/login",
            json={"email": "jdoe@gmail.com", "password": "wrong"},
            headers={"X-Forwarded-For": "198.51.100.1"},
        )
        assert r1.status_code == 401

        r2 = client.post(
            "/api/auth/login",
            json={"email": "J.Doe+1@googlemail.com", "password": "wrong"},
            headers={"X-Forwarded-For": "198.51.100.2"},
        )
        assert r2.status_code == 401

        # 3rd attempt from yet another IP still hits the canonical per-email limit
        r3 = client.post(
            "/api/auth/login",
            json={"email": "j.d.o.e@gmail.com", "password": "wrong"},
            headers={"X-Forwarded-For": "198.51.100.3"},
        )
        assert r3.status_code == 429
        assert r3.json()["detail"]["code"] == "rate_limit_exceeded"


async def test_forgot_password_smtp_uses_ssl_context_and_swallows_smtp_errors(
    env: TestEnv,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    import smtplib
    import ssl

    await env.seed_profile(email="smtpuser@example.com", password_hash=hash_password("Pass12345!"))
    smtp_settings = make_test_settings(
        smtp_host="smtp.example.com",
        smtp_port=587,
        smtp_username="mailer",
        smtp_password="secret",
        smtp_use_tls=True,
    )
    monkeypatch.setattr("app.services.auth.get_settings", lambda: smtp_settings)

    captured_contexts: list[object] = []
    sent_messages: list[object] = []

    class FakeSMTP:
        def __init__(self, host: str, port: int, timeout: int = 15) -> None:
            self.host = host
            self.port = port
            self.timeout = timeout

        def __enter__(self) -> "FakeSMTP":
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def starttls(self, *, context: object = None) -> None:
            captured_contexts.append(context)

        def login(self, _user: str, _password: str) -> None:
            return None

        def send_message(self, msg: object) -> None:
            sent_messages.append(msg)

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    app = _make_auth_app()
    with TestClient(app) as client:
        res = client.post("/api/auth/forgot-password", json={"email": "smtpuser@example.com"})
        assert res.status_code == 200
        assert len(sent_messages) == 1
        assert len(captured_contexts) == 1
        assert isinstance(captured_contexts[0], ssl.SSLContext)

    # Now simulate an SMTP failure: must still return generic 200 without leaking user existence
    # or logging the reset URL.
    class FailingSMTP(FakeSMTP):
        def send_message(self, _msg: object) -> None:
            raise smtplib.SMTPException("relay denied")

    monkeypatch.setattr(smtplib, "SMTP", FailingSMTP)
    with caplog.at_level(logging.ERROR, logger="app.services.auth"), TestClient(app) as client:
        res_fail = client.post("/api/auth/forgot-password", json={"email": "smtpuser@example.com"})
        assert res_fail.status_code == 200
        assert (
            res_fail.json()["message"]
            == "If an account matches that email, a password reset link has been sent."
        )
        assert any("smtp" in rec.getMessage().lower() for rec in caplog.records)
        assert all("/reset-password?token=" not in rec.getMessage() for rec in caplog.records)


def test_reset_password_rate_limited_and_skips_hashing_for_invalid_token(
    env: TestEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    hash_calls: list[str] = []
    orig_hash = hash_password

    def _spy_hash(plain: str) -> str:
        hash_calls.append(plain)
        return orig_hash(plain)

    monkeypatch.setattr("app.services.auth.hash_password", _spy_hash)

    limited_settings = make_test_settings(
        auth_rate_limit_enabled=True,
        auth_login_rate_limit=2,
        auth_rate_limit_window_seconds=60,
        trusted_proxy_ips="testclient",
    )
    for mod_name in ("app.core.rate_limit", "app.services.auth", "app.core.auth"):
        mod = __import__(mod_name, fromlist=["*"])
        if hasattr(mod, "get_settings"):
            monkeypatch.setattr(mod, "get_settings", lambda: limited_settings)
    reset_auth_rate_limiter()

    app = _make_auth_app()
    with TestClient(app) as client:
        for _ in range(2):
            bad = client.post(
                "/api/auth/reset-password",
                json={"token": "nonexistent-reset-token-12345", "new_password": "NewPassword123!"},
            )
            assert bad.status_code == 400
            assert bad.json()["detail"]["code"] == "invalid_or_expired_reset_token"

        # Invalid token must NOT trigger Argon2id hashing
        assert hash_calls == []

        # 3rd request hits reset_password rate limit -> 429
        limited = client.post(
            "/api/auth/reset-password",
            json={"token": "nonexistent-reset-token-12345", "new_password": "NewPassword123!"},
        )
        assert limited.status_code == 429
        assert limited.json()["detail"]["code"] == "rate_limit_exceeded"


def test_argon2_operations_are_offloaded_via_to_thread(
    env: TestEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    offloaded_funcs: list[str] = []
    real_to_thread = asyncio.to_thread

    async def _spy_to_thread(func: object, /, *args: object, **kwargs: object) -> object:
        offloaded_funcs.append(getattr(func, "__name__", repr(func)))
        return await real_to_thread(func, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr("app.services.auth.asyncio.to_thread", _spy_to_thread)

    app = _make_auth_app()
    with TestClient(app) as client:
        r_signup = client.post(
            "/api/auth/signup",
            json={"email": "thread@example.com", "password": "StrongPassword123!"},
        )
        assert r_signup.status_code == 201
        assert "hash_password" in offloaded_funcs

        offloaded_funcs.clear()
        r_login = client.post(
            "/api/auth/login",
            json={"email": "thread@example.com", "password": "StrongPassword123!"},
        )
        assert r_login.status_code == 200
        assert "verify_password" in offloaded_funcs

        offloaded_funcs.clear()
        r_unknown = client.post(
            "/api/auth/login",
            json={"email": "missing@example.com", "password": "StrongPassword123!"},
        )
        assert r_unknown.status_code == 401
        assert "verify_password" in offloaded_funcs

        sent_urls: list[str] = []

        async def _capture_sender(_email: str, url: str, _settings: Settings) -> None:
            sent_urls.append(url)

        app.dependency_overrides[get_password_reset_email_sender] = lambda: _capture_sender
        r_forgot = client.post("/api/auth/forgot-password", json={"email": "thread@example.com"})
        assert r_forgot.status_code == 200
        raw_reset = sent_urls[0].split("?token=", 1)[1]

        offloaded_funcs.clear()
        r_reset = client.post(
            "/api/auth/reset-password",
            json={"token": raw_reset, "new_password": "UpdatedPassword123!"},
        )
        assert r_reset.status_code == 200
        assert "hash_password" in offloaded_funcs
