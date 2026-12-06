import re
from typing import Any

from app.clients.due import DueClient, get_due_client
from app.config import Settings, get_settings
from app.core.auth import CurrentUser, require_due_account
from app.core.errors import DueAPIError
from app.schemas.transfers import FxQuoteRequest

_COUNTRY_RE = re.compile(r"^[A-Za-z]{2}$")
_SCHEMA_RE = re.compile(r"^[A-Za-z0-9_-]+$")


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
    """List payment channels, scoped to the user's Due account when available."""
    due = due or get_due_client()
    params = {"onlyAvailable": "true"} if (only_available and due_account_id) else None
    return await due.get("/v1/channels", params=params, account_id=due_account_id)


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
