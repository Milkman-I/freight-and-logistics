from typing import Any

from app.banks import get_bank_rail, list_bank_rails
from app.clients.due import DueClient, get_due_client
from app.config import Settings, get_settings
from app.core.auth import CurrentUser, require_due_account
from app.schemas.transfers import FxQuoteRequest
from app.utils.validation import validate_country_code, validate_schema_name


def get_runtime_config(*, settings: Settings | None = None) -> dict[str, Any]:
    """Return non-secret runtime configuration for the frontend."""
    settings = settings or get_settings()
    return {
        "default_settlement_rail": settings.default_settlement_rail,
        "default_settlement_currency": settings.default_settlement_currency,
        "default_payout_rail": settings.default_payout_rail,
        "default_payout_currency": settings.default_payout_currency,
        "is_sandbox": settings.is_sandbox,
        "enable_sandbox_tools": settings.enable_sandbox_tools and settings.is_sandbox,
    }


async def list_categories(
    account_type: str, next_cursor: str | None = None, *, due: DueClient | None = None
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
    return await due.get(f"/v1/countries/subdivisions/{validate_country_code(country)}")


async def list_channels(
    *, only_available: bool = False, due_account_id: str | None = None, due: DueClient | None = None
) -> Any:
    """List all payment channels directly from Due."""
    due = due or get_due_client()
    params = {"onlyAvailable": "true"} if (only_available and due_account_id) else None
    return await due.get("/v1/channels", params=params, account_id=due_account_id)


async def list_schemas(*, due: DueClient | None = None) -> Any:
    """List recipient and account schemas from Due."""
    due = due or get_due_client()
    return await due.get("/v1/schemas")


async def list_institutions(
    user: CurrentUser, country: str, schema: str, *, due: DueClient | None = None
) -> Any:
    """List financial institutions for a country and schema using the user's Due account."""
    due = due or get_due_client()
    country_code = validate_country_code(country)
    schema_name = validate_schema_name(schema)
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


def list_banks() -> list[dict[str, Any]]:
    """Return metadata, recipient field specs, and compliance notes for all 11 bank rails."""
    return [bank.to_metadata_dict() for bank in list_bank_rails()]


def get_bank(schema: str) -> dict[str, Any]:
    """Return metadata, recipient field specs, and compliance notes for a bank schema."""
    return get_bank_rail(validate_schema_name(schema)).to_metadata_dict()
