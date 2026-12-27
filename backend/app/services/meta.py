from typing import Any, cast

from app.banks import get_bank_rail, list_bank_rails
from app.clients.due import DueClient, get_due_client
from app.config import Settings, get_settings
from app.core.auth import require_due_account
from app.schemas.auth import CurrentUser
from app.schemas.meta import JsonValue, RuntimeConfigResponse
from app.schemas.transfers import FxQuoteRequest
from app.utils.validation import validate_country_code, validate_schema_name


def get_runtime_config(*, settings: Settings | None = None) -> RuntimeConfigResponse:
    """Return non-secret runtime configuration for the frontend."""
    resolved_settings = settings or get_settings()
    return RuntimeConfigResponse(
        default_settlement_rail=resolved_settings.default_settlement_rail,
        default_settlement_currency=resolved_settings.default_settlement_currency,
        default_payout_rail=resolved_settings.default_payout_rail,
        default_payout_currency=resolved_settings.default_payout_currency,
        is_sandbox=resolved_settings.is_sandbox,
        enable_sandbox_tools=(
            resolved_settings.enable_sandbox_tools and resolved_settings.is_sandbox
        ),
    )


async def list_categories(
    account_type: str, next_cursor: str | None = None, *, due: DueClient | None = None
) -> JsonValue:
    """List Due account categories for individual or business onboarding."""
    client = due or get_due_client()
    return cast(
        JsonValue,
        await client.get(
            "/v1/account_categories",
            params={"accountType": account_type, "next": next_cursor},
        ),
    )


async def list_countries(*, due: DueClient | None = None) -> JsonValue:
    """List supported countries from Due."""
    client = due or get_due_client()
    return cast(JsonValue, await client.get("/v1/countries"))


async def list_country_subdivisions(country: str, *, due: DueClient | None = None) -> JsonValue:
    """List subdivisions (states/provinces) for a 2-letter ISO country code."""
    client = due or get_due_client()
    return cast(
        JsonValue,
        await client.get(f"/v1/countries/subdivisions/{validate_country_code(country)}"),
    )


async def list_channels(
    *,
    only_available: bool = False,
    due_account_id: str | None = None,
    due: DueClient | None = None,
) -> JsonValue:
    """List all payment channels directly from Due."""
    client = due or get_due_client()
    params = {"onlyAvailable": "true"} if (only_available and due_account_id) else None
    return cast(
        JsonValue,
        await client.get("/v1/channels", params=params, account_id=due_account_id),
    )


async def list_schemas(*, due: DueClient | None = None) -> JsonValue:
    """List recipient and account schemas from Due."""
    client = due or get_due_client()
    return cast(JsonValue, await client.get("/v1/schemas"))


def list_banks() -> list[dict[str, Any]]:
    """Return metadata, recipient field specs, and compliance notes for all 11 bank rails."""
    return [bank.to_metadata_dict() for bank in list_bank_rails()]


def get_bank(schema: str) -> dict[str, Any]:
    """Return metadata, recipient field specs, and compliance notes for a bank schema."""
    return get_bank_rail(validate_schema_name(schema)).to_metadata_dict()


async def list_institutions(
    user: CurrentUser, country: str, schema: str, *, due: DueClient | None = None
) -> JsonValue:
    """List financial institutions for a country and schema using the user's Due account."""
    client = due or get_due_client()
    country_code = validate_country_code(country)
    schema_name = validate_schema_name(schema)
    _, due_account_id = await require_due_account(user)
    return cast(
        JsonValue,
        await client.get(
            f"/v1/financial_institutions/{country_code}/{schema_name}",
            account_id=due_account_id,
        ),
    )


async def list_fx_markets(*, due: DueClient | None = None) -> JsonValue:
    """List public FX markets and ask rates."""
    client = due or get_due_client()
    return cast(JsonValue, await client.fx_get("/markets"))


async def create_fx_quote(payload: FxQuoteRequest, *, due: DueClient | None = None) -> JsonValue:
    """Create a 30-second executable FX quote."""
    client = due or get_due_client()
    body: dict[str, str] = {
        "currencyIn": payload.currency_in.upper(),
        "currencyOut": payload.currency_out.upper(),
    }
    if payload.amount_in is not None:
        body["amountIn"] = payload.amount_in
    if payload.amount_out is not None:
        body["amountOut"] = payload.amount_out
    return cast(JsonValue, await client.fx_post("/quote", json_body=body))
