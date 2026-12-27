import re

from app.core.enums import NetworkFamily
from app.core.errors import DueAPIError

_COUNTRY_RE = re.compile(r"^[A-Za-z]{2}$")
_SCHEMA_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_EVM_ADDR_RE = re.compile(r"^0x[a-f0-9]{40}$")
_STARKNET_ADDR_RE = re.compile(r"^0x[a-f0-9]{1,64}$")
_GMAIL_DOMAINS = frozenset({"gmail.com", "googlemail.com"})


def canonicalize_email(raw_email: str) -> str:
    """Normalize an email address, collapsing Gmail/Googlemail dots and plus tags."""
    cleaned = raw_email.strip().lower()
    if "@" not in cleaned:
        return cleaned
    local, domain = cleaned.split("@", 1)
    if domain in _GMAIL_DOMAINS:
        local = local.split("+", 1)[0].replace(".", "")
        return f"{local}@gmail.com"
    return cleaned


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


def normalize_wallet_address(raw_address: str) -> tuple[NetworkFamily, str]:
    """Split an optionally prefixed wallet address into (network_family, bare_address)."""
    addr = raw_address.strip().lower()
    if addr.startswith("starknet:"):
        family = NetworkFamily.STARKNET
        bare = addr.split(":", 1)[1]
    elif addr.startswith("evm:"):
        family = NetworkFamily.EVM
        bare = addr.split(":", 1)[1]
    else:
        family = NetworkFamily.EVM
        bare = addr

    pattern = _STARKNET_ADDR_RE if family == NetworkFamily.STARKNET else _EVM_ADDR_RE
    if not bare or not pattern.match(bare):
        raise DueAPIError(
            422,
            "invalid_wallet_address",
            f"Invalid {family} wallet address format.",
        )
    return family, bare
