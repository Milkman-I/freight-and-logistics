import base64
import json
import logging
from decimal import Decimal
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import Request
from pydantic import ValidationError
from sqlalchemy.exc import DataError, IntegrityError, OperationalError, SQLAlchemyError

from app.config import Settings
from app.core.errors import DueAPIError, due_api_error_handler, sqlalchemy_error_handler
from app.core.rate_limit import SlidingWindowRateLimiter, get_client_ip
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_ec_p256_keypair,
    generate_opaque_token,
    hash_opaque_token,
    hash_password,
    load_ec_private_key,
    sign_ecdsa_p256_base64url,
    sign_ecdsa_p256_hex,
    verify_password,
)
from app.db.session import translate_db_error
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    SignupRequest,
    UpdateProfileRequest,
)
from app.schemas.onboarding import CreateOnboardingAccountRequest
from app.schemas.sandbox import SandboxRejectRequest
from app.schemas.transfers import (
    CreateTransferRequest,
    FxQuoteRequest,
    TransferQuoteRequest,
)
from app.schemas.virtual_accounts import CreateVirtualAccountRequest
from app.schemas.wallets import LinkExternalWalletRequest
from app.utils.validation import canonicalize_email, normalize_wallet_address


def test_pattern1_and_pattern2_ecdsa_signing() -> None:
    priv, priv_pem, pub_pem = generate_ec_p256_keypair()
    loaded = load_ec_private_key(priv_pem)
    assert loaded.private_numbers().private_value == priv.private_numbers().private_value

    pub = serialization.load_pem_public_key(pub_pem.encode("utf-8"))
    assert isinstance(pub, ec.EllipticCurvePublicKey)

    payload = b'{"clientDataHash":"abc","publicKey":"pem"}'
    hex_sig = sign_ecdsa_p256_hex(loaded, payload)
    pub.verify(bytes.fromhex(hex_sig), payload, ec.ECDSA(hashes.SHA256()))

    raw_challenge = b'{"type":"key.get","challenge":"xyz"}'
    b64u_no_pad = base64.urlsafe_b64encode(raw_challenge).rstrip(b"=").decode("utf-8")
    b64u_sig = sign_ecdsa_p256_base64url(loaded, b64u_no_pad)
    sig_bytes = base64.urlsafe_b64decode(b64u_sig + "=" * (-len(b64u_sig) % 4))
    pub.verify(sig_bytes, raw_challenge, ec.ECDSA(hashes.SHA256()))

    b64u_padded = base64.urlsafe_b64encode(raw_challenge).decode("utf-8")
    b64u_sig2 = sign_ecdsa_p256_base64url(loaded, b64u_padded)
    sig_bytes2 = base64.urlsafe_b64decode(b64u_sig2 + "=" * (-len(b64u_sig2) % 4))
    pub.verify(sig_bytes2, raw_challenge, ec.ECDSA(hashes.SHA256()))


def test_load_ec_private_key_rejects_non_ec_non_p256_and_malformed_pem() -> None:
    ed_priv = Ed25519PrivateKey.generate()
    ed_pem = ed_priv.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("utf-8")
    with pytest.raises(TypeError, match="EC P-256 private key"):
        load_ec_private_key(ed_pem)

    # Non-P-256 EC curve (SECP384R1) must also be rejected
    p384_priv = ec.generate_private_key(ec.SECP384R1())
    p384_pem = p384_priv.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("utf-8")
    with pytest.raises(TypeError, match="EC P-256 private key"):
        load_ec_private_key(p384_pem)

    # Malformed PEM raises ValueError
    with pytest.raises(ValueError):
        load_ec_private_key("-----BEGIN PRIVATE KEY-----\nnot-valid-pem\n-----END PRIVATE KEY-----")


def test_sign_ecdsa_p256_base64url_rejects_malformed_base64() -> None:
    priv, _, _ = generate_ec_p256_keypair()
    for bad_challenge in ("", "a", "!!!not-base64!!!"):
        with pytest.raises(DueAPIError) as exc_info:
            sign_ecdsa_p256_base64url(priv, bad_challenge)
        assert exc_info.value.status_code == 502
        assert exc_info.value.code == "vault_challenge_malformed"


def test_argon2id_password_hashing_and_opaque_tokens() -> None:
    hashed = hash_password("SuperSecretPassword123!")
    assert hashed.startswith("$argon2id$")
    assert verify_password("SuperSecretPassword123!", hashed) is True
    assert verify_password("WrongPassword123!", hashed) is False

    raw, digest = generate_opaque_token()
    assert len(raw) >= 40
    assert digest == hash_opaque_token(raw)
    assert len(digest) == 64


def test_access_jwt_roundtrip_and_errors() -> None:
    settings = Settings(_env_file=None, jwt_secret_key="a-very-strong-test-jwt-secret-key-32b")
    uid = uuid4()
    token, ttl = create_access_token(uid, "jane@example.com", settings)
    assert ttl == settings.jwt_access_token_ttl_minutes * 60

    current_user = decode_access_token(token, settings)
    assert current_user.id == uid
    assert current_user.email == "jane@example.com"

    # Missing jwt_secret_key -> 503 auth_not_configured
    empty_settings = Settings(_env_file=None, jwt_secret_key="")
    with pytest.raises(DueAPIError) as exc_create:
        create_access_token(uid, "jane@example.com", empty_settings)
    assert exc_create.value.status_code == 503
    assert exc_create.value.code == "auth_not_configured"

    with pytest.raises(DueAPIError) as exc_decode:
        decode_access_token(token, empty_settings)
    assert exc_decode.value.status_code == 503
    assert exc_decode.value.code == "auth_not_configured"


def test_canonicalize_email_and_normalize_wallet_address() -> None:
    assert canonicalize_email("  J.Doe+newsletter@GoogleMail.com ") == "jdoe@gmail.com"
    assert canonicalize_email("first.last+tag@gmail.com") == "firstlast@gmail.com"
    assert canonicalize_email("  Alice.Smith+tag@Company.COM ") == "alice.smith+tag@company.com"

    evm_addr = "0xAbCdEf0123456789aBcDeF0123456789AbCdEf01"
    assert normalize_wallet_address(evm_addr) == ("evm", evm_addr.lower())
    assert normalize_wallet_address(f"  EVM:{evm_addr} ") == ("evm", evm_addr.lower())
    assert normalize_wallet_address("starknet:0x00AB12") == ("starknet", "0x00ab12")

    for bad_addr in (
        "",
        "   ",
        "evm:",
        "starknet:",
        "0x1234",
        "evm:0x" + "z" * 40,
        "starknet:0x" + "a" * 65,
        "not-an-address",
    ):
        with pytest.raises(DueAPIError) as exc_info:
            normalize_wallet_address(bad_addr)
        assert exc_info.value.status_code == 422
        assert exc_info.value.code == "invalid_wallet_address"


def test_settings_modes_normalization_and_validation() -> None:
    with pytest.raises(ValidationError, match="Invalid APP_ENV"):
        Settings(_env_file=None, app_env="prodction")

    s = Settings(
        _env_file=None,
        allowed_origins=" https://app.example.com , http://localhost:5173 , ",
        due_api_url="https://api.sandbox.due.network",
        due_vault_private_key_pem="line1\\nline2\\n",
    )
    assert s.cors_origins == ["https://app.example.com", "http://localhost:5173"]
    assert s.is_sandbox is True
    assert s.due_vault_private_key_pem == "line1\nline2"

    dev = Settings(
        _env_file=None,
        app_env="dev",
        due_api_key="",
        due_dev_api_key="dk_dev",
        due_live_api_key="dk_live",
        enable_sandbox_tools=True,
    )
    assert dev.is_live is False
    assert dev.is_sandbox is True
    assert dev.due_api_url == "https://api.sandbox.due.network"
    assert dev.due_app_url == "https://app.sandbox.due.network"
    assert dev.default_settlement_rail == "base-sepolia"
    assert dev.due_api_key == "dk_dev"
    assert dev.enable_sandbox_tools is True

    live = Settings(
        _env_file=None,
        app_env="live",
        jwt_secret_key="s" * 32,
        due_dev_api_key="dk_dev",
        due_live_api_key="dk_live",
        due_api_url="https://api.sandbox.due.network",
        enable_sandbox_tools=True,
    )
    assert live.is_live is True
    assert live.is_sandbox is False
    assert live.due_api_key == "dk_live"
    assert live.enable_sandbox_tools is False


def test_settings_hardening_monetary_jwt_and_removed_supabase() -> None:
    defaults = Settings(_env_file=None)
    assert isinstance(defaults.default_app_fee_amount, Decimal)
    assert isinstance(defaults.max_transfer_usd, Decimal)
    assert isinstance(defaults.daily_transfer_limit_usd, Decimal)
    assert defaults.default_app_fee_amount == Decimal("0")
    assert defaults.max_transfer_usd == Decimal("0")
    assert defaults.daily_transfer_limit_usd == Decimal("0")

    assert "supabase_url" not in Settings.model_fields
    assert "supabase_service_role_key" not in Settings.model_fields
    assert not hasattr(defaults, "supabase_url")
    assert not hasattr(defaults, "supabase_service_role_key")

    assert "database_url" in Settings.model_fields
    assert "jwt_secret_key" in Settings.model_fields
    assert defaults.trusted_proxies == {"127.0.0.1", "::1"}

    custom = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://user:pass@localhost:5432/fandl",
        jwt_secret_key="dev-secret",
        trusted_proxy_ips=" 127.0.0.1 , 10.0.0.1 , ",
        default_app_fee_bps=-1000,
        default_app_fee_amount="1.25",
        max_transfer_usd="5000.50",
        daily_transfer_limit_usd="10000",
    )
    assert custom.database_url == "postgresql+asyncpg://user:pass@localhost:5432/fandl"
    assert custom.jwt_secret_key == "dev-secret"
    assert custom.trusted_proxies == {"127.0.0.1", "10.0.0.1"}
    assert custom.default_app_fee_amount == Decimal("1.25")
    assert custom.max_transfer_usd == Decimal("5000.50")
    assert custom.daily_transfer_limit_usd == Decimal("10000")

    # default_app_fee_bps bounds [-1000, 10000]
    assert Settings(_env_file=None, default_app_fee_bps=10000).default_app_fee_bps == 10000
    for bad_bps in (-1001, 10001):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, default_app_fee_bps=bad_bps)

    # Monetary fields reject negative and non-finite Decimals
    for field_name in (
        "default_app_fee_amount",
        "max_transfer_usd",
        "daily_transfer_limit_usd",
    ):
        for bad_val in ("-0.01", "-1", Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")):
            with pytest.raises(ValidationError):
                Settings(_env_file=None, **{field_name: bad_val})

    # Live mode requires jwt_secret_key >= 32 chars
    for bad_secret in ("", "   ", "x" * 31, "  " + "x" * 31 + "  "):
        with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
            Settings(_env_file=None, app_env="live", jwt_secret_key=bad_secret)


async def test_due_api_error_and_sqlalchemy_error_handlers() -> None:
    err = DueAPIError(
        422,
        "invalid_payload",
        "Bad input",
        fields={"country": "invalid"},
        request_id="req_1",
        raw={"extra": 1},
    )
    req = Request({"type": "http", "method": "GET", "path": "/", "headers": []})
    resp = await due_api_error_handler(req, err)
    assert resp.status_code == 422
    assert json.loads(resp.body.decode("utf-8")) == {
        "detail": {
            "code": "invalid_payload",
            "message": "Bad input",
            "fields": {"country": "invalid"},
        }
    }

    db_exc = IntegrityError("INSERT INTO profiles ...", {}, Exception("UNIQUE constraint failed"))
    db_resp = await sqlalchemy_error_handler(req, db_exc)
    assert db_resp.status_code == 409
    db_body = json.loads(db_resp.body.decode("utf-8"))
    assert db_body["detail"]["code"] == "db_conflict"
    assert "INSERT" not in db_body["detail"]["message"]


def test_get_client_ip_handles_multiple_x_forwarded_for_headers() -> None:
    settings = Settings(_env_file=None, trusted_proxy_ips="127.0.0.1,10.0.0.1")
    # Client prepends spoofed X-Forwarded-For header; trusted proxy appends second header
    req = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/auth/login",
            "client": ("127.0.0.1", 12345),
            "headers": [
                (b"x-forwarded-for", b"1.1.1.1"),
                (b"x-forwarded-for", b"203.0.113.42, 10.0.0.1"),
            ],
        }
    )
    assert get_client_ip(req, settings) == "203.0.113.42"


def test_schema_validation_and_adversarial_inputs() -> None:
    # Onboarding
    assert (
        CreateOnboardingAccountRequest(
            type="individual", name="Jane", country="US", category="employed"
        ).country
        == "US"
    )
    for bad_country in ("USA", "12", "U$", "../"):
        with pytest.raises(ValidationError):
            CreateOnboardingAccountRequest(
                type="individual", name="Jane", country=bad_country, category="employed"
            )
    with pytest.raises(ValidationError):
        CreateOnboardingAccountRequest(type="corp", name="Jane", country="US", category="employed")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        CreateOnboardingAccountRequest(
            type="individual", name="", country="US", category="employed"
        )

    # Wallets
    with pytest.raises(ValidationError, match="does not match network_family"):
        LinkExternalWalletRequest(
            address="starknet:0x1111111111111111111111111111111111111111",
            network_family="evm",
        )
    with pytest.raises(ValidationError):
        LinkExternalWalletRequest(address="0x123", network_family="evm")
    with pytest.raises(ValidationError):
        LinkExternalWalletRequest(address="not-hex", network_family="starknet")

    # Virtual accounts
    with pytest.raises(ValidationError):
        CreateVirtualAccountRequest(wallet_id="", schema_in="bank_us", currency_in="USD")
    with pytest.raises(ValidationError):
        CreateVirtualAccountRequest(wallet_id="w1", schema_in="bank_us", currency_in="US")

    # Transfers & FX
    with pytest.raises(ValidationError):
        CreateTransferRequest(quote_token="short", recipient_id="r1", external_id="e1")
    with pytest.raises(ValidationError):
        CreateTransferRequest(
            quote_token="x" * 12,
            recipient_id="r1",
            external_id="e1",
            memo="m" * 141,
        )
    for bad_amt in ("NaN", "Infinity", "-5", "abc"):
        with pytest.raises(ValidationError):
            FxQuoteRequest(currency_in="EUR", currency_out="USD", amount_in=bad_amt)
        with pytest.raises(ValidationError):
            TransferQuoteRequest(
                source={"rail": "ach", "currency": "USD", "amount": bad_amt},
                destination={"rail": "base-sepolia", "currency": "USDC"},
            )
    with pytest.raises(ValidationError):
        TransferQuoteRequest(
            source={"rail": "ach", "currency": "USD", "amount": "0"},
            destination={"rail": "base-sepolia", "currency": "USDC", "amount": "0"},
        )
    with pytest.raises(ValidationError):
        SandboxRejectRequest(reject_type="SOFT")

    # Auth schemas: degenerate Gmail canonicalization & whitespace-only category
    for bad_email in ("...@gmail.com", "+tag@gmail.com", "..+tag@googlemail.com"):
        with pytest.raises(ValidationError):
            SignupRequest(email=bad_email, password="StrongPassword123!")
        with pytest.raises(ValidationError):
            LoginRequest(email=bad_email, password="StrongPassword123!")
        with pytest.raises(ValidationError):
            ForgotPasswordRequest(email=bad_email)

    assert UpdateProfileRequest(category="  freight_forwarder  ").category == "freight_forwarder"
    assert UpdateProfileRequest(category=None).category is None
    with pytest.raises(ValidationError):
        UpdateProfileRequest(category="   ")


def test_sliding_window_rate_limiter_evicts_stale_buckets() -> None:
    now = [100.0]
    limiter = SlidingWindowRateLimiter(clock=lambda: now[0], sweep_threshold=4)

    for i in range(4):
        limiter.check(f"stale:{i}", limit=5, window_seconds=60)
    assert len(limiter._buckets) == 4

    # Advance partially: add an active key before the first batch expires
    now[0] = 140.0
    limiter.check("active:1", limit=5, window_seconds=60)
    assert len(limiter._buckets) == 5

    # Advance past the first batch's 60s window while keeping active:1 unexpired
    now[0] = 165.0
    limiter.check("fresh:1", limit=5, window_seconds=60)

    # All 4 stale buckets are evicted; active:1 and fresh:1 remain
    assert set(limiter._buckets.keys()) == {"active:1", "fresh:1"}

    # Advance past everything -> only newest bucket remains after sweep
    now[0] = 300.0
    limiter.check("newest:1", limit=5, window_seconds=60)
    assert set(limiter._buckets.keys()) == {"newest:1"}


def test_translate_db_error_logs_server_side_without_leaking_details(
    caplog: pytest.LogCaptureFixture,
) -> None:
    cases: list[tuple[SQLAlchemyError, int, str, int, str]] = [
        (
            IntegrityError(
                "INSERT INTO profiles (email) VALUES (:e)", {}, Exception("UNIQUE fail")
            ),
            409,
            "db_conflict",
            logging.WARNING,
            "INSERT INTO profiles",
        ),
        (
            DataError("UPDATE wallets SET amount = :a", {}, Exception("numeric overflow")),
            422,
            "invalid_db_input",
            logging.WARNING,
            "UPDATE wallets",
        ),
        (
            OperationalError("SELECT 1 FROM transfers", {}, Exception("connection refused")),
            503,
            "database_unavailable",
            logging.ERROR,
            "SELECT 1 FROM transfers",
        ),
        (
            SQLAlchemyError("internal_secret_table_boom"),
            500,
            "database_error",
            logging.ERROR,
            "internal_secret_table_boom",
        ),
    ]

    for exc, expected_status, expected_code, expected_level, secret_marker in cases:
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger="app.db.session"):
            api_err = translate_db_error(exc)

        assert api_err.status_code == expected_status
        assert api_err.code == expected_code
        assert secret_marker not in api_err.message
        assert len(caplog.records) == 1
        rec = caplog.records[0]
        assert rec.levelno == expected_level
        assert type(exc).__name__ in rec.getMessage()
        assert secret_marker in rec.getMessage()
        if expected_level == logging.ERROR:
            assert rec.exc_info is not None
