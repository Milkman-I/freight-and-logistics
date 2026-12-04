import base64
import json

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.config import Settings
from app.core.security import (
    generate_ec_p256_keypair,
    load_ec_private_key,
    sign_ecdsa_p256_base64url,
    sign_ecdsa_p256_hex,
    verify_due_webhook_signature,
)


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


def test_settings_helpers_and_normalization() -> None:
    s = Settings(
        allowed_origins=" https://app.example.com , http://localhost:5173 , ",
        due_api_url="https://api.sandbox.due.network",
        due_vault_private_key_pem="line1\\nline2\\n",
        due_webhook_public_key_pem="pub1\\npub2\\n",
    )
    assert s.cors_origins == ["https://app.example.com", "http://localhost:5173"]
    assert s.is_sandbox is True
    assert s.vault_private_key_pem_normalized == "line1\nline2"
    assert s.webhook_public_key_pem_normalized == "pub1\npub2"

    prod = Settings(due_api_url="https://api.due.network")
    assert prod.is_sandbox is False
