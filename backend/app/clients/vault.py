import json
from typing import Any

from app.clients.due import DueClient, get_due_client, require_field
from app.config import Settings, get_settings
from app.core.errors import DueAPIError
from app.core.security import (
    load_ec_private_key,
    sign_ecdsa_p256_base64url,
    sign_ecdsa_p256_hex,
)


class VaultClient:
    """Helper for Due MPC Vault Pattern 1 (credential init) and Pattern 2 (403 challenge)."""

    def __init__(
        self,
        due: DueClient | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._due = due or get_due_client()
        self._settings = settings or get_settings()

    def _require_signing_config(self) -> tuple[str, Any]:
        cred_id = self._settings.due_vault_credential_id.strip()
        pem = self._settings.due_vault_private_key_pem
        if not cred_id or not pem:
            raise DueAPIError(
                503,
                "vault_signing_not_configured",
                "DUE_VAULT_CREDENTIAL_ID and DUE_VAULT_PRIVATE_KEY_PEM must be set.",
            )
        return cred_id, load_ec_private_key(pem)

    async def register_first_credential(
        self,
        *,
        name: str,
        private_key: Any,
        public_pem: str,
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
        return await self._due.post(
            "/v1/vaults/credentials",
            json_body={
                "kind": "Key",
                "signature": signature_hex,
                "publicKey": public_pem,
                "challenge": challenge,
            },
        )

    async def _challenge_response(
        self,
        path: str,
        body: dict[str, Any],
        *,
        delegated_user_id: str | None = None,
    ) -> dict[str, Any]:
        """Execute Pattern 2 challenge-response flow against a /v1/vaults endpoint."""
        cred_id, private_key = self._require_signing_config()
        try:
            return await self._due.post(
                path,
                json_body=body,
                delegated_user_id=delegated_user_id,
            )
        except DueAPIError as exc:
            if exc.status_code != 403 or exc.code != "ACTION_SIGNATURE_REQUIRED":
                raise
            data = exc.raw.get("data")
            data_dict = data if isinstance(data, dict) else {}
            challenge_id = data_dict.get("challengeIdentifier")
            factors = data_dict.get("factors")
            key_factor = factors.get("Key") if isinstance(factors, dict) else None
            client_data = key_factor.get("clientData") if isinstance(key_factor, dict) else None
            if not challenge_id or not client_data:
                raise DueAPIError(
                    502,
                    "vault_challenge_malformed",
                    "Due vault challenge response missing challengeIdentifier or clientData.",
                ) from exc

            sig = sign_ecdsa_p256_base64url(private_key, str(client_data))
            signed_body = {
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
            return await self._due.post(
                path,
                json_body=signed_body,
                delegated_user_id=delegated_user_id,
            )

    async def create_vault(self, *, delegated_user_id: str | None = None) -> dict[str, Any]:
        """Create a new MPC Vault wallet (`id`: key_..., `address`: 0x...)."""
        return await self._challenge_response(
            "/v1/vaults",
            {},
            delegated_user_id=delegated_user_id,
        )

    async def sign_hash(
        self,
        *,
        vault_key_id: str,
        hash_hex: str,
        delegated_user_id: str | None = None,
    ) -> str:
        """Sign an intent signable hash using a Due MPC Vault key."""
        resp = await self._challenge_response(
            "/v1/vaults/sign",
            {"payload": {"keyId": vault_key_id, "hash": hash_hex}},
            delegated_user_id=delegated_user_id,
        )
        return str(require_field(resp, "signature", context="vault sign"))
