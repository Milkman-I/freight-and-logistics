import base64
import binascii
import json
from typing import Any

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app.clients.due import DueClient, get_due_client, require_field
from app.config import Settings, get_settings
from app.core.due_errors import DueErrorCode
from app.core.errors import DueUpstreamError, ServiceUnavailableError


def _extract_challenge_params(exc: DueUpstreamError) -> tuple[str, str]:
    data = exc.raw.get("data")
    data_dict = data if isinstance(data, dict) else {}
    challenge_id = data_dict.get("challengeIdentifier")
    factors = data_dict.get("factors")
    key_factor = factors.get("Key") if isinstance(factors, dict) else None
    client_data = key_factor.get("clientData") if isinstance(key_factor, dict) else None
    if not challenge_id or not client_data:
        raise DueUpstreamError(
            502,
            "vault_challenge_malformed",
            "Due vault challenge response missing challengeIdentifier or clientData.",
        ) from exc
    return str(challenge_id), str(client_data)


def _build_signed_body(
    body: dict[str, Any],
    *,
    cred_id: str,
    private_key: ec.EllipticCurvePrivateKey,
    challenge_id: str,
    client_data: str,
) -> dict[str, Any]:
    sig = sign_ecdsa_p256_base64url(private_key, client_data)
    return {
        **body,
        "signature": {
            "challengeIdentifier": challenge_id,
            "firstFactor": {
                "kind": "Key",
                "credentialAssertion": {
                    "credId": cred_id,
                    "clientData": client_data,
                    "signature": sig,
                },
            },
        },
    }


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


class VaultClient:
    """Helper for Due MPC Vault Pattern 1 (credential init) and Pattern 2 (403 challenge)."""

    def __init__(self, due: DueClient | None = None, settings: Settings | None = None) -> None:
        self._due = due or get_due_client()
        self._settings = settings or get_settings()
        self._cached_key: tuple[str, ec.EllipticCurvePrivateKey] | None = None

    async def register_first_credential(
        self, *, name: str, private_key: ec.EllipticCurvePrivateKey, public_pem: str
    ) -> dict[str, Any]:
        """Execute Pattern 1 direct JSON signing to register a new vault credential."""
        init = await self._due.post(
            "/v1/vaults/credentials/init",
            json_body={"kind": "Key", "name": name},
        )
        challenge = require_field(init, "challenge", context="vault credential init")
        client_data_hash = require_field(init, "clientDataHash", context="vault credential init")
        compact_json = json.dumps(
            {"clientDataHash": client_data_hash, "publicKey": public_pem},
            separators=(",", ":"),
        )
        signature_hex = sign_ecdsa_p256_hex(private_key, compact_json.encode("utf-8"))
        resp = await self._due.post(
            "/v1/vaults/credentials",
            json_body={
                "kind": "Key",
                "signature": signature_hex,
                "publicKey": public_pem,
                "challenge": challenge,
            },
        )
        if not isinstance(resp, dict):
            raise DueUpstreamError(
                502,
                "due_malformed_response",
                "Due vault credential registration returned an unexpected payload.",
            )
        return resp

    async def create_vault(self) -> dict[str, Any]:
        """Create a new MPC Vault wallet (`id`: key_..., `address`: 0x...)."""
        return await self._challenge_response("/v1/vaults", {})

    async def sign_hash(self, *, vault_key_id: str, hash_hex: str) -> str:
        """Sign an intent signable hash using a Due MPC Vault key."""
        resp = await self._challenge_response(
            "/v1/vaults/sign",
            {"payload": {"keyId": vault_key_id, "hash": hash_hex}},
        )
        return str(require_field(resp, "signature", context="vault sign"))

    def _require_signing_config(self) -> tuple[str, ec.EllipticCurvePrivateKey]:
        cred_id = self._settings.due_vault_credential_id.strip()
        pem = self._settings.due_vault_private_key_pem
        if not cred_id or not pem:
            raise ServiceUnavailableError(
                "vault_signing_not_configured",
                "DUE_VAULT_CREDENTIAL_ID and DUE_VAULT_PRIVATE_KEY_PEM must be set.",
            )
        if self._cached_key is not None and self._cached_key[0] == pem:
            return cred_id, self._cached_key[1]
        try:
            key = load_ec_private_key(pem)
        except (ValueError, TypeError, UnsupportedAlgorithm) as exc:
            raise ServiceUnavailableError(
                "vault_signing_invalid",
                "Configured DUE_VAULT_PRIVATE_KEY_PEM is invalid.",
            ) from exc
        self._cached_key = (pem, key)
        return cred_id, key

    async def _challenge_response(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        """Execute Pattern 2 challenge-response flow against a /v1/vaults endpoint."""
        cred_id, private_key = self._require_signing_config()
        try:
            resp = await self._due.post(path, json_body=body)
        except DueUpstreamError as exc:
            if exc.status_code != 403 or exc.code != DueErrorCode.ACTION_SIGNATURE_REQUIRED:
                raise
            challenge_id, client_data = _extract_challenge_params(exc)
            signed_body = _build_signed_body(
                body,
                cred_id=cred_id,
                private_key=private_key,
                challenge_id=challenge_id,
                client_data=client_data,
            )
            resp = await self._due.post(path, json_body=signed_body)
        if not isinstance(resp, dict):
            raise DueUpstreamError(
                502,
                "due_malformed_response",
                f"Due vault response from {path} must be a JSON object.",
            )
        return resp
