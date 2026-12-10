import re

from app.core.errors import DueAPIError

_COUNTRY_RE = re.compile(r"^[A-Za-z]{2}$")
_SCHEMA_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def validate_country_code(country: str) -> str:
    """Validate and uppercase a 2-letter ISO country code."""
    cleaned = country.strip()
    if not _COUNTRY_RE.match(cleaned):
        raise DueAPIError(422, "invalid_country", "Country must be a 2-letter ISO code.")
    return cleaned.upper()


def validate_schema_name(schema: str) -> str:
    """Validate a Due recipient schema identifier."""
    schema_name = schema.strip()
    if not _SCHEMA_RE.match(schema_name):
        raise DueAPIError(422, "invalid_schema", "Invalid recipient schema identifier.")
    return schema_name


def normalize_wallet_address(raw_address: str) -> tuple[str, str]:
    """Split an optionally prefixed wallet address into (network_family, bare_address)."""
    addr = raw_address.strip().lower()
    if addr.startswith("starknet:"):
        return "starknet", addr.split(":", 1)[1]
    if addr.startswith("evm:"):
        return "evm", addr.split(":", 1)[1]
    return "evm", addr
