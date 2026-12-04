"""One-time CLI to generate an EC P-256 keypair and register a Due MPC Vault credential."""

import argparse
import asyncio
import pathlib
import sys

from app.clients.due import DueClient
from app.clients.vault import VaultClient
from app.config import get_settings
from app.core.security import generate_ec_p256_keypair


def _update_env_file(env_path: pathlib.Path, cred_id: str, private_pem: str) -> None:
    escaped_pem = private_pem.replace("\n", "\\n")
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    updated: list[str] = []
    seen_id = False
    seen_pem = False
    for line in lines:
        if line.startswith("DUE_VAULT_CREDENTIAL_ID="):
            updated.append(f"DUE_VAULT_CREDENTIAL_ID={cred_id}")
            seen_id = True
        elif line.startswith("DUE_VAULT_PRIVATE_KEY_PEM="):
            updated.append(f'DUE_VAULT_PRIVATE_KEY_PEM="{escaped_pem}"')
            seen_pem = True
        else:
            updated.append(line)
    if not seen_id:
        updated.append(f"DUE_VAULT_CREDENTIAL_ID={cred_id}")
    if not seen_pem:
        updated.append(f'DUE_VAULT_PRIVATE_KEY_PEM="{escaped_pem}"')
    env_path.write_text("\n".join(updated) + "\n", encoding="utf-8")


async def _run(name: str, write_env: bool, env_file: pathlib.Path) -> None:
    settings = get_settings()
    if not settings.due_api_key.strip():
        print("ERROR: DUE_API_KEY must be set in .env or environment.", file=sys.stderr)
        sys.exit(1)

    async with DueClient(settings) as due:
        existing = await due.get("/v1/vaults/credentials")
        if isinstance(existing, list) and len(existing) > 0:
            print(
                f"NOTE: {len(existing)} credential(s) already exist on Due. "
                "New credentials require approval from an existing credential."
            )

        private_key, private_pem, public_pem = generate_ec_p256_keypair()
        vault_client = VaultClient(due=due, settings=settings)
        cred = await vault_client.register_first_credential(
            name=name,
            private_key=private_key,
            public_pem=public_pem,
        )
    cred_id = str(cred["id"])
    approved = cred.get("approveUntil") is None
    print(f"Registered vault credential: id={cred_id} approved={approved}")

    if write_env:
        _update_env_file(env_file, cred_id, private_pem)
        print(f"Updated {env_file} with DUE_VAULT_CREDENTIAL_ID and DUE_VAULT_PRIVATE_KEY_PEM.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize Due MPC Vault credential.")
    parser.add_argument("--name", default="F&L Platform Key", help="Credential label")
    parser.add_argument("--write-env", action="store_true", help="Write values into .env")
    parser.add_argument("--env-file", default=".env", help="Path to .env file")
    args = parser.parse_args()
    asyncio.run(_run(args.name, args.write_env, pathlib.Path(args.env_file)))


if __name__ == "__main__":
    main()
