import base64

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def verify_due_webhook_signature(
    raw_body: bytes,
    signature_hex: str,
    public_key_pem: str,
) -> bool:
    """Verify Due's Ed25519 X-Webhook-Signature header over exact raw request bytes."""
    if not signature_hex or not public_key_pem.strip():
        return False
    try:
        key = serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
        if not isinstance(key, Ed25519PublicKey):
            return False
        signature = bytes.fromhex(signature_hex.strip())
        key.verify(signature, raw_body)
        return True
    except (ValueError, TypeError, InvalidSignature):
        return False


def generate_ec_p256_keypair() -> tuple[ec.EllipticCurvePrivateKey, str, str]:
    """Generate an EC P-256 keypair returning (private_key, private_pkcs8_pem, public_spki_pem)."""
    private_key = ec.generate_private_key(ec.SECP256R1())
    private_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("utf-8")
    public_pem = (
        private_key.public_key()
        .public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("utf-8")
    )
    return private_key, private_pem, public_pem


def load_ec_private_key(pem_str: str) -> ec.EllipticCurvePrivateKey:
    """Load an EC P-256 private key from PEM string."""
    key = serialization.load_pem_private_key(pem_str.encode("utf-8"), password=None)
    if not isinstance(key, ec.EllipticCurvePrivateKey):
        raise TypeError("Vault signing key must be an EC private key")
    return key


def sign_ecdsa_p256_hex(private_key: ec.EllipticCurvePrivateKey, data: bytes) -> str:
    """Pattern 1 signing: SHA-256 ECDSA signature formatted as lowercase hex."""
    return private_key.sign(data, ec.ECDSA(hashes.SHA256())).hex()


def sign_ecdsa_p256_base64url(private_key: ec.EllipticCurvePrivateKey, client_data_b64: str) -> str:
    """Pattern 2 signing: decode base64url clientData, sign raw bytes once, encode base64url."""
    padded = client_data_b64 + "=" * (-len(client_data_b64) % 4)
    raw_client_data = base64.urlsafe_b64decode(padded)
    sig = private_key.sign(raw_client_data, ec.ECDSA(hashes.SHA256()))
    return base64.urlsafe_b64encode(sig).rstrip(b"=").decode("utf-8")
