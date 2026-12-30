from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key as generate_rsa_key
from fastapi import Request
from pydantic import ValidationError
from sqlalchemy.exc import DataError, IntegrityError, OperationalError, SQLAlchemyError

from app.config import Settings
from app.core.errors import (
    AuthenticationError,
    ConflictError,
    DatabaseError,
    InvalidInputError,
    RateLimitError,
    ServiceUnavailableError,
    app_error_handler,
)
from app.core.rate_limit import SlidingWindowRateLimiter, get_client_ip
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_opaque_token,
    hash_opaque_token,
    hash_password,
    verify_due_webhook_signature,
    verify_password,
)
from app.db.session import translate_db_error
from app.schemas.auth import SignupRequest, UpdateProfileRequest
from app.schemas.onboarding import CreateOnboardingAccountRequest
from app.schemas.sandbox import SandboxRejectRequest
from app.schemas.transfers import CreateTransferRequest, FxQuoteRequest, TransferQuoteRequest
from app.schemas.virtual_accounts import CreateVirtualAccountRequest
from app.schemas.wallets import LinkExternalWalletRequest
from app.utils.datetime import is_older_event
from app.utils.validation import canonicalize_email, normalize_wallet_address
from tests.conftest import TEST_JWT_SECRET, make_test_settings


def test_settings_mode_defaults_and_live_validation() -> None:
    with pytest.raises(ValidationError, match="Invalid APP_ENV"):
        Settings(_env_file=None, app_env="prodction")

    dev = Settings(
        _env_file=None,
        app_env="dev",
        due_dev_api_key="dk_dev",
        due_live_api_key="dk_live",
        allowed_origins=" https://a.test , http://localhost:5173 , ",
        enable_sandbox_tools=True,
    )
    assert dev.is_live is False
    assert dev.is_sandbox is True
    assert dev.due_api_key == "dk_dev"
    assert dev.default_settlement_rail == "base-sepolia"
    assert dev.cors_origins == ["https://a.test", "http://localhost:5173"]
    assert isinstance(dev.max_transfer_usd, Decimal)
    assert isinstance(dev.daily_transfer_limit_usd, Decimal)
    assert not hasattr(dev, "supabase_url")

    live_base = {
        "app_env": "live",
        "jwt_secret_key": "x" * 32,
        "database_url": "postgresql+asyncpg://user:pass@127.0.0.1:5432/fandl",
        "due_dev_api_key": "dk_dev",
        "due_live_api_key": "dk_live",
        "due_live_webhook_public_key_pem": "LIVE_PEM",
        "admin_api_key": "admin-live-secret-key",
    }
    live = Settings(_env_file=None, enable_sandbox_tools=True, **live_base)  # type: ignore[arg-type]
    assert live.is_live is True
    assert live.is_sandbox is False
    assert live.due_api_key == "dk_live"
    assert live.default_settlement_rail == "avalanche"
    assert live.default_settlement_currency == "USDC"
    assert live.enable_sandbox_tools is False
    assert live.reconciliation_interval_seconds == 300
    assert live.drift_check_interval_seconds == 1800
    assert dev.reconciliation_interval_seconds == 300
    assert make_test_settings().reconciliation_interval_seconds == 0

    for bad_secret in ("", "short-secret", " " * 40):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, **{**live_base, "jwt_secret_key": bad_secret})  # type: ignore[arg-type]

    for bad_db_url in ("", "   "):
        with pytest.raises(ValidationError, match="DATABASE_URL"):
            Settings(_env_file=None, **{**live_base, "database_url": bad_db_url})  # type: ignore[arg-type]

    with pytest.raises(ValidationError, match="DUE_API_KEY"):
        Settings(_env_file=None, **{**live_base, "due_live_api_key": ""})  # type: ignore[arg-type]

    with pytest.raises(ValidationError, match="DUE_WEBHOOK_PUBLIC_KEY_PEM"):
        Settings(
            _env_file=None,
            **{**live_base, "due_live_webhook_public_key_pem": ""},  # type: ignore[arg-type]
        )

    with pytest.raises(ValidationError, match="ADMIN_API_KEY"):
        Settings(_env_file=None, **{**live_base, "admin_api_key": "short"})  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "overrides",
    [
        {"default_app_fee_bps": -1001},
        {"default_app_fee_bps": 10001},
        {"max_transfer_usd": Decimal("-1")},
        {"daily_transfer_limit_usd": Decimal("-1")},
        {"max_transfer_usd": Decimal("NaN")},
        {"max_transfer_usd": Decimal("Infinity")},
    ],
)
def test_settings_rejects_invalid_fee_and_limit_bounds(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **overrides)  # type: ignore[arg-type]


def test_argon2id_password_hashing_and_jwt_roundtrip() -> None:
    hashed = hash_password("MySecurePass123!")
    assert hashed.startswith("$argon2")
    assert verify_password("MySecurePass123!", hashed) is True
    assert verify_password("WrongPass!", hashed) is False

    settings = make_test_settings()
    uid = uuid4()
    token, ttl = create_access_token(uid, "jane@example.com", settings)
    assert ttl == 15 * 60

    current = decode_access_token(token, settings)
    assert current.id == uid
    assert current.email == "jane@example.com"

    wrong_secret = make_test_settings(jwt_secret_key="different-secret-key-at-least-32-chars!!")
    with pytest.raises(AuthenticationError) as bad_sig:
        decode_access_token(token, wrong_secret)
    assert bad_sig.value.status_code == 401

    wrong_type = jwt.encode(
        {"sub": str(uid), "email": "jane@example.com", "type": "refresh", "exp": 9999999999},
        TEST_JWT_SECRET,
        algorithm="HS256",
    )
    with pytest.raises(AuthenticationError) as bad_type:
        decode_access_token(wrong_type, settings)
    assert bad_type.value.status_code == 401

    raw, digest = generate_opaque_token()
    assert hash_opaque_token(raw) == digest
    assert len(digest) == 64


def test_rate_limiter_eviction_and_multi_header_xff() -> None:
    now = 1000.0
    limiter = SlidingWindowRateLimiter(clock=lambda: now, sweep_threshold=3)

    limiter.check("ip:1.2.3.4", limit=2, window_seconds=10)
    limiter.check("ip:1.2.3.4", limit=2, window_seconds=10)
    with pytest.raises(RateLimitError) as exc_info:
        limiter.check("ip:1.2.3.4", limit=2, window_seconds=10)
    assert exc_info.value.status_code == 429
    assert exc_info.value.code == "rate_limit_exceeded"

    for i in range(5):
        limiter.check(f"stale:{i}", limit=2, window_seconds=10)
    now += 20.0
    limiter.check("fresh:1", limit=2, window_seconds=10)
    assert all(f"stale:{i}" not in limiter._buckets for i in range(5))

    settings = make_test_settings(trusted_proxy_ips="127.0.0.1")
    req = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/auth/login",
            "client": ("127.0.0.1", 50000),
            "headers": [
                (b"x-forwarded-for", b"9.9.9.9"),
                (b"x-forwarded-for", b"203.0.113.7, 127.0.0.1"),
            ],
        }
    )
    assert get_client_ip(req, settings) == "203.0.113.7"

    untrusted_req = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/auth/login",
            "client": ("198.51.100.4", 50000),
            "headers": [(b"x-forwarded-for", b"1.1.1.1")],
        }
    )
    assert get_client_ip(untrusted_req, settings) == "198.51.100.4"


async def test_error_handler_and_db_error_logging_without_leakage(
    caplog: pytest.LogCaptureFixture,
) -> None:
    err = InvalidInputError("invalid_payload", "Bad input", fields={"country": "invalid"})
    req = Request({"type": "http", "method": "GET", "path": "/", "headers": []})
    resp = await app_error_handler(req, err)
    assert resp.status_code == 422
    assert json.loads(resp.body.decode("utf-8")) == {
        "detail": {
            "code": "invalid_payload",
            "message": "Bad input",
            "fields": {"country": "invalid"},
        }
    }

    caplog.set_level(logging.WARNING, logger="app.db.session")
    ie = IntegrityError("INSERT INTO profiles ...", {}, Exception("SECRET_CONSTRAINT"))
    de = DataError("SELECT ...", {}, Exception("SECRET_UUID_SYNTAX"))
    oe = OperationalError("SELECT ...", {}, Exception("SECRET_PG_HOST"))
    ge = SQLAlchemyError("SECRET_INTERNAL_SQL")

    for exc, expected_cls, expected_status, expected_code in (
        (ie, ConflictError, 409, "db_conflict"),
        (de, InvalidInputError, 422, "invalid_db_input"),
        (oe, ServiceUnavailableError, 503, "database_unavailable"),
        (ge, DatabaseError, 500, "database_error"),
    ):
        translated = translate_db_error(exc)
        assert isinstance(translated, expected_cls)
        assert translated.status_code == expected_status
        assert translated.code == expected_code
        assert "SECRET_" not in translated.message

    assert "SECRET_CONSTRAINT" in caplog.text
    assert "SECRET_PG_HOST" in caplog.text


def test_validation_helpers_and_schema_edge_cases() -> None:
    assert canonicalize_email("  Jane.Doe+ship@googlemail.com ") == "janedoe@gmail.com"
    assert normalize_wallet_address("EVM:0x" + "A" * 40) == ("evm", "0x" + "a" * 40)
    assert normalize_wallet_address("starknet:0x123abc") == ("starknet", "0x123abc")
    for bad_addr in ("", "evm:", "starknet:", "0x123", "not-hex"):
        with pytest.raises(InvalidInputError) as addr_err:
            normalize_wallet_address(bad_addr)
        assert addr_err.value.status_code == 422

    for bad_email in ("...@gmail.com", "+tag@gmail.com", "not-an-email"):
        with pytest.raises(ValidationError):
            SignupRequest(email=bad_email, password="StrongPassword123!")

    with pytest.raises(ValidationError):
        UpdateProfileRequest(category="   ")

    with pytest.raises(ValidationError):
        CreateOnboardingAccountRequest(type="individual", name="   ", country="US", category="x")
    with pytest.raises(ValidationError):
        LinkExternalWalletRequest(address="starknet:0x" + "1" * 40, network_family="evm")
    with pytest.raises(ValidationError):
        CreateVirtualAccountRequest(wallet_id=uuid4(), schema_in="   ", currency_in="USD")
    with pytest.raises(ValidationError):
        CreateTransferRequest(
            quote_token="x" * 12, recipient_id=uuid4(), external_id="   ", memo="ok"
        )
    with pytest.raises(ValidationError):
        FxQuoteRequest(currency_in="EUR", currency_out="USD", amount_in="-5")
    with pytest.raises(ValidationError):
        TransferQuoteRequest(
            source={"rail": "ach", "currency": "USD", "amount": "0"},
            destination={"rail": "base-sepolia", "currency": "USDC", "amount": "0"},
        )
    with pytest.raises(ValidationError):
        SandboxRejectRequest(reject_type="SOFT")  # type: ignore[arg-type]

    from app.schemas.sandbox import SandboxPayinRequest
    from app.schemas.transfers import CreateRecipientRequest

    with pytest.raises(ValidationError, match="too large"):
        CreateRecipientRequest(name="Big", details={"blob": "x" * 20_000})
    with pytest.raises(ValidationError, match="too large"):
        SandboxPayinRequest(recipient={"blob": "x" * 20_000})


def test_due_webhook_ed25519_verification_and_scoped_settings() -> None:
    private_key = Ed25519PrivateKey.generate()
    public_pem = (
        private_key.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("utf-8")
    )
    raw_body = b'{"id":"whe_1","type":"bp.kyc.status_changed","data":{"id":"acct_1"}}'
    sig_hex = private_key.sign(raw_body).hex()

    assert verify_due_webhook_signature(raw_body, sig_hex, public_pem) is True
    assert verify_due_webhook_signature(raw_body + b" ", sig_hex, public_pem) is False
    assert verify_due_webhook_signature(raw_body, "not-hex", public_pem) is False
    assert verify_due_webhook_signature(raw_body, "", public_pem) is False
    assert verify_due_webhook_signature(raw_body, sig_hex, "") is False

    rsa_pem = (
        generate_rsa_key(public_exponent=65537, key_size=2048)
        .public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("utf-8")
    )
    assert verify_due_webhook_signature(raw_body, sig_hex, rsa_pem) is False

    dev = Settings(
        _env_file=None,
        app_env="dev",
        due_dev_webhook_public_key_pem="DEV_PEM",
        due_live_webhook_public_key_pem="LIVE_PEM",
    )
    assert dev.due_webhook_public_key_pem == "DEV_PEM"

    live = Settings(
        _env_file=None,
        app_env="live",
        jwt_secret_key="x" * 32,
        database_url="postgresql+asyncpg://user:pass@127.0.0.1:5432/fandl",
        due_live_api_key="dk_live",
        admin_api_key="admin-live-secret-key",
        due_dev_webhook_public_key_pem="DEV_PEM",
        due_live_webhook_public_key_pem="LIVE_PEM",
    )
    assert live.due_webhook_public_key_pem == "LIVE_PEM"


def test_rate_limiter_max_buckets_cap_and_live_docs_disabled() -> None:
    from app.main import create_app

    now = 100.0
    limiter = SlidingWindowRateLimiter(clock=lambda: now, sweep_threshold=100, max_buckets=3)
    for i in range(5):
        now += 1.0
        limiter.check(f"ip:{i}", limit=5, window_seconds=60)
    assert len(limiter._buckets) == 3
    assert "ip:0" not in limiter._buckets and "ip:1" not in limiter._buckets

    live = Settings(
        _env_file=None,
        app_env="live",
        jwt_secret_key="x" * 32,
        database_url="postgresql+asyncpg://user:pass@127.0.0.1:5432/fandl",
        due_live_api_key="dk_live",
        due_live_webhook_public_key_pem="LIVE_PEM",
        admin_api_key="admin-live-secret-key",
    )
    live_app = create_app(live)
    assert live_app.docs_url is None
    assert live_app.openapi_url is None


def test_is_older_event_utc_comparison() -> None:
    t1 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    t2 = t1 + timedelta(seconds=5)
    t1_naive = t1.replace(tzinfo=None)

    assert is_older_event(t1, t2) is True
    assert is_older_event(t1_naive, t2) is True
    assert is_older_event(t2, t1) is False
    assert is_older_event(t1, t1) is False
    assert is_older_event(None, t1) is False
    assert is_older_event(t1, None) is False
