import re
from typing import Any

from app.clients.due import DueClient, get_due_client
from app.config import Settings, get_settings
from app.core.auth import CurrentUser, require_due_account
from app.core.errors import DueAPIError
from app.schemas.transfers import FxQuoteRequest

_COUNTRY_RE = re.compile(r"^[A-Za-z]{2}$")
_SCHEMA_RE = re.compile(r"^[A-Za-z0-9_-]+$")

_RAIL_DISPLAY_NAMES: dict[str, str] = {
    "ach": "US ACH",
    "wire": "FedWire",
    "fednow": "FedNow",
    "sepa": "SEPA",
    "fp": "Faster Payments",
    "mena_local": "Local Bank",
    "aud_local": "Local Bank",
    "bob_local": "Local Bank",
    "ngn_local": "Local Bank",
    "brl_pix": "PIX",
    "spei": "SPEI",
    "chf_sic_ach": "Swiss SIC",
    "chf_sic_rtgs": "Swiss RTGS",
    "cop_breb": "Bre-B",
    "swift": "SWIFT",
    "cad_eft": "EFT",
    "pkr_raast": "Raast",
    "inr_upi": "UPI",
    "hkd_fps": "FPS",
    "try_fast": "FAST",
    "base": "Base",
    "base-sepolia": "Base Sepolia",
    "ethereum": "Ethereum",
    "geth": "Ethereum",
    "sepolia": "Ethereum Sepolia",
    "polygon": "Polygon",
    "arbitrum": "Arbitrum",
    "optimism": "Optimism",
    "solana": "Solana",
    "solana-local": "Solana",
    "tron": "Tron",
    "starknet": "Starknet",
    "starknet-sepolia": "Starknet Sepolia",
}

_CURRENCY_PRIORITY: dict[str, int] = {
    cur: idx
    for idx, cur in enumerate(
        ["USD", "USDC", "EUR", "EURC", "GBP", "AED", "AUD", "CAD", "CHF", "MXN", "BRL", "NGN", "USDT"]
    )
}

_SPEED_RANKS: dict[str, int] = {
    "instant": 0,
    "5 minutes": 1,
    "< 6 hours": 2,
    "up to 24 hours": 3,
    "1-2 days": 4,
    "t+1": 5,
}


def format_rail_display_name(rail: str) -> str:
    """Return a clean human-readable display name for a Due rail code."""
    key = rail.strip().lower()
    if key in _RAIL_DISPLAY_NAMES:
        return _RAIL_DISPLAY_NAMES[key]
    if key.endswith("_local"):
        return "Local Bank"
    if key.endswith("_ewallet"):
        return "E-Wallet"
    return " ".join(part.capitalize() for part in key.replace("-", "_").split("_") if part)


def _speed_rank(speed: Any) -> int:
    if not isinstance(speed, str):
        return 9
    return _SPEED_RANKS.get(speed.strip().lower(), 8)


def _float_or_zero(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _enrich_and_sort_channels(raw: Any) -> Any:
    """Attach clean railDisplayName/displayLabel/speedRank and sort by currency priority, fee, and speed."""
    if isinstance(raw, list):
        items = raw
        wrapper_key: str | None = None
    elif isinstance(raw, dict):
        if isinstance(raw.get("channels"), list):
            items = raw["channels"]
            wrapper_key = "channels"
        elif isinstance(raw.get("items"), list):
            items = raw["items"]
            wrapper_key = "items"
        else:
            return raw
    else:
        return raw

    enriched: list[Any] = []
    for ch in items:
        if not isinstance(ch, dict):
            enriched.append(ch)
            continue
        rail = str(ch.get("rail") or "").strip()
        currency = str(ch.get("currencyCode") or "").strip().upper()
        rail_settings = ch.get("railSettings") if isinstance(ch.get("railSettings"), dict) else {}
        speed = rail_settings.get("speed")
        rail_display = format_rail_display_name(rail) if rail else ""
        display_label = f"{currency} · {rail_display}" if currency and rail_display else (currency or rail_display)
        enriched.append(
            {
                **ch,
                "railDisplayName": rail_display,
                "displayLabel": display_label,
                "speedRank": _speed_rank(speed),
            }
        )

    def _sort_key(ch: Any) -> tuple[int, str, float, float, int, int, str]:
        if not isinstance(ch, dict):
            return (9999, "", 0.0, 0.0, 9, 9, "")
        cur = str(ch.get("currencyCode") or "").strip().upper()
        ch_type = str(ch.get("type") or "")
        type_rank = 0 if ch_type == "deposit" else (1 if ch_type == "static_deposit" else 2)
        return (
            _CURRENCY_PRIORITY.get(cur, 999),
            cur,
            _float_or_zero(ch.get("feeBps")),
            _float_or_zero(ch.get("feeFixed")),
            int(ch.get("speedRank", 9)),
            type_rank,
            str(ch.get("rail") or ""),
        )

    enriched.sort(key=_sort_key)
    if wrapper_key is None:
        return enriched
    return {**raw, wrapper_key: enriched}


def _validate_country(country: str) -> str:
    cleaned = country.strip()
    if not _COUNTRY_RE.match(cleaned):
        raise DueAPIError(422, "invalid_country", "Country must be a 2-letter ISO code.")
    return cleaned.upper()


def get_runtime_config(*, settings: Settings | None = None) -> dict[str, Any]:
    """Return non-secret runtime configuration for the frontend."""
    settings = settings or get_settings()
    return {
        "default_settlement_rail": settings.default_settlement_rail,
        "is_sandbox": settings.is_sandbox,
        "enable_sandbox_tools": settings.enable_sandbox_tools and settings.is_sandbox,
    }


async def list_categories(
    account_type: str,
    next_cursor: str | None = None,
    *,
    due: DueClient | None = None,
) -> Any:
    """List Due account categories for individual or business onboarding."""
    due = due or get_due_client()
    return await due.get(
        "/v1/account_categories",
        params={"accountType": account_type, "next": next_cursor},
    )


async def list_countries(*, due: DueClient | None = None) -> Any:
    """List supported countries from Due."""
    due = due or get_due_client()
    return await due.get("/v1/countries")


async def list_country_subdivisions(country: str, *, due: DueClient | None = None) -> Any:
    """List subdivisions (states/provinces) for a 2-letter ISO country code."""
    due = due or get_due_client()
    return await due.get(f"/v1/countries/subdivisions/{_validate_country(country)}")


async def list_channels(
    *,
    only_available: bool = True,
    due_account_id: str | None = None,
    due: DueClient | None = None,
) -> Any:
    """List payment channels, enriched with clean names and sorted by currency, cost, and speed."""
    due = due or get_due_client()
    params = {"onlyAvailable": "true"} if (only_available and due_account_id) else None
    raw = await due.get("/v1/channels", params=params, account_id=due_account_id)
    return _enrich_and_sort_channels(raw)


async def list_schemas(*, due: DueClient | None = None) -> Any:
    """List recipient and account schemas from Due."""
    due = due or get_due_client()
    return await due.get("/v1/schemas")


async def list_institutions(
    user: CurrentUser,
    country: str,
    schema: str,
    *,
    due: DueClient | None = None,
) -> Any:
    """List financial institutions for a country and schema using the user's Due account."""
    due = due or get_due_client()
    country_code = _validate_country(country)
    schema_name = schema.strip()
    if not _SCHEMA_RE.match(schema_name):
        raise DueAPIError(422, "invalid_schema", "Invalid recipient schema identifier.")
    _, due_account_id = await require_due_account(user)
    return await due.get(
        f"/v1/financial_institutions/{country_code}/{schema_name}",
        account_id=due_account_id,
    )


async def get_fx_markets(*, due: DueClient | None = None) -> Any:
    """List public FX markets and ask rates."""
    due = due or get_due_client()
    return await due.fx_get("/markets")


async def create_fx_quote(payload: FxQuoteRequest, *, due: DueClient | None = None) -> Any:
    """Create a 30-second executable FX quote."""
    due = due or get_due_client()
    body: dict[str, str] = {
        "currencyIn": payload.currency_in.upper(),
        "currencyOut": payload.currency_out.upper(),
    }
    if payload.amount_in is not None:
        body["amountIn"] = payload.amount_in
    if payload.amount_out is not None:
        body["amountOut"] = payload.amount_out
    return await due.fx_post("/quote", json_body=body)
