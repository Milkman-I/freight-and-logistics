import base64
import binascii
import json
from typing import Any


def decode_jwt_payload(token: str) -> dict[str, Any]:
    """Decode JWT payload (unverified locally; Due validates signature) to pre-check amounts."""
    parts = token.split(".")
    if len(parts) != 3:
        return {}
    try:
        padded = parts[1] + "=" * (-len(parts[1]) % 4)
        decoded = json.loads(base64.urlsafe_b64decode(padded))
        return decoded if isinstance(decoded, dict) else {}
    except (ValueError, TypeError, binascii.Error):
        return {}
