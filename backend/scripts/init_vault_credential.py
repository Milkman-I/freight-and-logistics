"""One-time CLI to generate an EC P-256 keypair and register a Due MPC Vault credential."""

import argparse
import asyncio
import os
import pathlib
import sys

from app.clients.due import DueClient, extract_items, require_field
from app.clients.vault import VaultClient
from app.config import get_settings
from app.core.security import generate_ec_p256_keypair


def _update_env_file(
    env_path: pathlib.Path,
    cred_id: str,
    private_pem: str,
    *,
    is_live: bool,
) -> tuple[str, str]:
    prefix = "DUE_LIVE_VAULT_" if is_live else "DUE_DEV_VAULT_"
    id_key = f"{prefix}CREDENTIAL_ID"
    pem_key = f"{prefix}PRIVATE_KEY_PEM"

    escaped_pem = private_pem.replace("\n", "\\n")
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    updated: list[str] = []
    seen_id = False
    seen_pem = False
    for line in lines:
        if line.startswith(f"{id_key}="):
            updated.append(f"{id_key}={cred_id}")
            seen_id = True
        elif line.startswith(f"{pem_key}="):
            updated.append(f'{pem_key}="{escaped_pem}"')
            seen_pem = True
        else:
            updated.append(line)
    if not seen_id:
        updated.append(f"{id_key}={cred_id}")
    if not seen_pem:
        updated.append(f'{pem_key}="{escaped_pem}"')
    env_path.write_text("\n".join(updated) + "\n", encoding="utf-8")
    if os.name != "nt":
        os.chmod(env_path, 0o600)
    return id_key, pem_key


async def _run(name: str, *, write_env: bool, env_file: pathlib.Path) -> None:
    settings = get_settings()
    if not settings.due_api_key.strip():
        print("ERROR: DUE_API_KEY must be set in .env or environment.", file=sys.stderr)
        sys.exit(1)

    async with DueClient(settings) as due:
        existing = await due.get("/v1/vaults/credentials")
        existing_items = extract_items(existing)
        if existing_items:
            print(
                f"NOTE: {len(existing_items)} credential(s) already exist on Due. "
                "New credentials require approval from an existing credential."
            )

        private_key, private_pem, public_pem = generate_ec_p256_keypair()
        vault_client = VaultClient(due=due, settings=settings)
        cred = await vault_client.register_first_credential(
            name=name,
            private_key=private_key,
            public_pem=public_pem,
        )
    cred_id = str(require_field(cred, "id", context="register vault credential"))
    approved = cred.get("approveUntil") is None
    print(f"Registered vault credential: id={cred_id} approved={approved}")

    if write_env:
        id_key, pem_key = _update_env_file(
            env_file,
            cred_id,
            private_pem,
            is_live=settings.is_live,
        )
        print(f"Updated {env_file} with {id_key} and {pem_key}.")


def main() -> None:
    """CLI entrypoint for initializing a Due MPC Vault credential."""
    parser = argparse.ArgumentParser(description="Initialize Due MPC Vault credential.")
    parser.add_argument("--name", default="F&L Platform Key", help="Credential label")
    parser.add_argument("--write-env", action="store_true", help="Write values into .env")
    parser.add_argument("--env-file", default=".env", help="Path to .env file")
    args = parser.parse_args()
    asyncio.run(_run(args.name, write_env=args.write_env, env_file=pathlib.Path(args.env_file)))


if __name__ == "__main__":
    main()
