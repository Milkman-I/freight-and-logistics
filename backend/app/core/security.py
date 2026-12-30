import hashlib
import secrets
from datetime import UTC, datetime
from functools import lru_cache
from uuid import UUID, uuid4

import jwt
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from jwt import InvalidTokenError
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from pwdlib.hashers.argon2 import Argon2Hasher

from app.config import Settings
from app.core.errors import AuthenticationError, ServiceUnavailableError
from app.schemas.auth import CurrentUser

_JWT_ALGORITHM = "HS256"
_PASSWORD_HASHER = PasswordHash((Argon2Hasher(),))


# --- Password Hashing ---


def hash_password(plain: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _PASSWORD_HASHER.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    try:
        return bool(_PASSWORD_HASHER.verify(plain, hashed))
    except (UnknownHashError, ValueError):
        return False


@lru_cache(maxsize=1)
def get_dummy_password_hash() -> str:
    """Return a lazily cached Argon2id hash for constant-time missing-user login checks."""
    return hash_password("dummy-constant-time-password-placeholder")


# --- Access JWTs ---


def _require_jwt_secret(settings: Settings) -> str:
    secret = settings.jwt_secret_key.strip()
    if not secret:
        raise ServiceUnavailableError(
            "auth_not_configured",
            "JWT authentication is not configured on this server.",
        )
    return secret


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


# --- Opaque Tokens ---


def hash_opaque_token(raw_token: str) -> str:
    """Return the SHA-256 hex digest of an opaque token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_opaque_token() -> tuple[str, str]:
    """Generate a high-entropy opaque token and its SHA-256 hex digest."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_opaque_token(raw)


# --- Webhook Signatures ---


@lru_cache(maxsize=8)
def _load_ed25519_public_key(public_key_pem: str) -> Ed25519PublicKey | None:
    """Parse and cache an Ed25519 public key from PEM text."""
    try:
        key = serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
    except (ValueError, TypeError):
        return None
    return key if isinstance(key, Ed25519PublicKey) else None


def verify_due_webhook_signature(
    raw_body: bytes,
    signature_hex: str,
    public_key_pem: str,
) -> bool:
    """Verify Due's Ed25519 X-Webhook-Signature header over exact raw request bytes."""
    sig_clean = signature_hex.strip()
    pem_clean = public_key_pem.strip()
    if not sig_clean or not pem_clean:
        return False
    key = _load_ed25519_public_key(pem_clean)
    if key is None:
        return False
    try:
        signature = bytes.fromhex(sig_clean)
        key.verify(signature, raw_body)
        return True
    except (ValueError, TypeError, InvalidSignature):
        return False
