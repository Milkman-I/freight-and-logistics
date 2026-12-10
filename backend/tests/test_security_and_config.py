import base64
import json

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import Request
from pydantic import ValidationError

from app.config import Settings
from app.core.errors import DueAPIError, due_api_error_handler
from app.core.security import (
    generate_ec_p256_keypair,
    load_ec_private_key,
    sign_ecdsa_p256_base64url,
    sign_ecdsa_p256_hex,
    verify_due_webhook_signature,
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


def test_ed25519_webhook_signature_verification() -> None:
    priv = Ed25519PrivateKey.generate()
    pub_pem = (
        priv.public_key()
        .public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("utf-8")
    )
    raw = json.dumps({"id": "whe_1", "type": "bp.tos_accepted"}).encode("utf-8")
    sig_hex = priv.sign(raw).hex()

    assert verify_due_webhook_signature(raw, sig_hex, pub_pem) is True
    assert verify_due_webhook_signature(raw, f"  {sig_hex}  ", pub_pem) is True
    assert verify_due_webhook_signature(raw + b" ", sig_hex, pub_pem) is False
    assert verify_due_webhook_signature(raw, "deadbeef", pub_pem) is False
    assert verify_due_webhook_signature(raw, "not-hex!", pub_pem) is False
    assert verify_due_webhook_signature(raw, "", pub_pem) is False
    assert verify_due_webhook_signature(raw, sig_hex, "   ") is False

    # Non-Ed25519 public key (EC P-256) must be rejected cleanly
    _, _, ec_pub_pem = generate_ec_p256_keypair()
    assert verify_due_webhook_signature(raw, sig_hex, ec_pub_pem) is False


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


def test_load_ec_private_key_rejects_non_ec_key() -> None:
    ed_priv = Ed25519PrivateKey.generate()
    ed_pem = ed_priv.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("utf-8")
    with pytest.raises(TypeError, match="EC private key"):
        load_ec_private_key(ed_pem)


def test_settings_modes_normalization_and_validation() -> None:
    with pytest.raises(ValidationError, match="Invalid APP_ENV"):
        Settings(_env_file=None, app_env="prodction")

    s = Settings(
        _env_file=None,
        allowed_origins=" https://app.example.com , http://localhost:5173 , ",
        due_api_url="https://api.sandbox.due.network",
        due_vault_private_key_pem="line1\\nline2\\n",
        due_webhook_public_key_pem="pub1\\npub2\\n",
    )
    assert s.cors_origins == ["https://app.example.com", "http://localhost:5173"]
    assert s.is_sandbox is True
    assert s.due_vault_private_key_pem == "line1\nline2"
    assert s.due_webhook_public_key_pem == "pub1\npub2"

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
        due_dev_api_key="dk_dev",
        due_live_api_key="dk_live",
        due_api_url="https://api.sandbox.due.network",
        enable_sandbox_tools=True,
    )
    assert live.is_live is True
    assert live.is_sandbox is False
    assert live.due_api_key == "dk_live"
    assert live.enable_sandbox_tools is False


async def test_due_api_error_and_handler() -> None:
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
