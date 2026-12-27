import base64
import binascii
import hashlib
import secrets
from datetime import UTC, datetime
from uuid import UUID, uuid4

import jwt
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from jwt import InvalidTokenError
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from pwdlib.hashers.argon2 import Argon2Hasher

from app.config import Settings
from app.core.errors import AuthenticationError, DueUpstreamError, ServiceUnavailableError
from app.schemas.auth import CurrentUser

_JWT_ALGORITHM = "HS256"
_PASSWORD_HASHER = PasswordHash((Argon2Hasher(),))


def _require_jwt_secret(settings: Settings) -> str:
    secret = settings.jwt_secret_key.strip()
    if not secret:
        raise ServiceUnavailableError(
            "auth_not_configured",
            "JWT authentication is not configured on this server.",
        )
    return secret


def hash_password(plain: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _PASSWORD_HASHER.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    try:
        return bool(_PASSWORD_HASHER.verify(plain, hashed))
    except (UnknownHashError, ValueError):
        return False


DUMMY_PASSWORD_HASH: str = hash_password("dummy-constant-time-password-placeholder")


def create_access_token(user_id: UUID, email: str, settings: Settings) -> tuple[str, int]:
    """Mint a signed HS256 access JWT returning (encoded_token, ttl_seconds)."""
    secret = _require_jwt_secret(settings)
    ttl_seconds = settings.jwt_access_token_ttl_minutes * 60
    now_ts = int(datetime.now(UTC).timestamp())
    payload = {
        "sub": str(user_id),
        "email": email,
        "type": "access",
        "iat": now_ts,
        "exp": now_ts + ttl_seconds,
        "jti": uuid4().hex,
    }
    encoded = jwt.encode(payload, secret, algorithm=_JWT_ALGORITHM)
    return encoded, ttl_seconds


def decode_access_token(token: str, settings: Settings) -> CurrentUser:
    """Verify an HS256 access JWT and return the authenticated CurrentUser."""
    secret = _require_jwt_secret(settings)
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[_JWT_ALGORITHM],
            options={"require": ["sub", "exp", "type"]},
        )
    except InvalidTokenError as exc:
        raise AuthenticationError(
            "invalid_token",
            "Invalid or expired session token.",
        ) from exc

    if payload.get("type") != "access":
        raise AuthenticationError(
            "invalid_token",
            "Invalid or expired session token.",
        )

    sub = payload.get("sub")
    if not isinstance(sub, str):
        raise AuthenticationError(
            "invalid_token",
            "Invalid or expired session token.",
        )

    try:
        user_id = UUID(sub)
    except ValueError as exc:
        raise AuthenticationError(
            "invalid_token",
            "Invalid or expired session token.",
        ) from exc

    raw_email = payload.get("email")
    email = raw_email if isinstance(raw_email, str) else ""
    return CurrentUser(id=user_id, email=email)


def hash_opaque_token(raw_token: str) -> str:
    """Return the SHA-256 hex digest of an opaque token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_opaque_token() -> tuple[str, str]:
    """Generate a high-entropy opaque token and its SHA-256 hex digest."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_opaque_token(raw)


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
    if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(key.curve, ec.SECP256R1):
        raise TypeError("Vault signing key must be an EC P-256 private key")
    return key


def sign_ecdsa_p256_hex(private_key: ec.EllipticCurvePrivateKey, data: bytes) -> str:
    """Pattern 1 signing: SHA-256 ECDSA signature formatted as lowercase hex."""
    return private_key.sign(data, ec.ECDSA(hashes.SHA256())).hex()


def sign_ecdsa_p256_base64url(private_key: ec.EllipticCurvePrivateKey, client_data_b64: str) -> str:
    """Pattern 2 signing: decode base64url clientData, sign raw bytes once, encode base64url."""
    if not client_data_b64:
        raise DueUpstreamError(
            502,
            "vault_challenge_malformed",
            "Invalid base64url clientData in Due vault challenge.",
        )
    padded = client_data_b64 + "=" * (-len(client_data_b64) % 4)
    try:
        raw_client_data = base64.b64decode(padded.encode("ascii"), altchars=b"-_", validate=True)
    except (binascii.Error, ValueError) as exc:
        raise DueUpstreamError(
            502,
            "vault_challenge_malformed",
            "Invalid base64url clientData in Due vault challenge.",
        ) from exc
    sig = private_key.sign(raw_client_data, ec.ECDSA(hashes.SHA256()))
    return base64.urlsafe_b64encode(sig).rstrip(b"=").decode("utf-8")
