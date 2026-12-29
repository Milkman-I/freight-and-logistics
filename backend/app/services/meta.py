from typing import Any

from app.banks import get_bank_rail, list_bank_rails
from app.clients.due import DueClient, get_due_client
from app.config import Settings, get_settings
from app.core.auth import require_due_account
from app.schemas.auth import CurrentUser
from app.schemas.meta import JsonValue, RuntimeConfigResponse
from app.schemas.transfers import FxQuoteRequest
from app.utils.validation import validate_country_code, validate_schema_name


class MetaService:
    """Read-only metadata, bank catalog, and FX quote operations backed by Due."""

    def __init__(
        self,
        due: DueClient | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._due = due or get_due_client()
        self._settings = settings or get_settings()

    # --- Runtime Config & Catalog ---

    def get_runtime_config(self) -> RuntimeConfigResponse:
        """Return non-secret runtime configuration for the frontend."""
        return RuntimeConfigResponse(
            default_settlement_rail=self._settings.default_settlement_rail,
            default_settlement_currency=self._settings.default_settlement_currency,
            default_payout_rail=self._settings.default_payout_rail,
            default_payout_currency=self._settings.default_payout_currency,
            is_sandbox=self._settings.is_sandbox,
            enable_sandbox_tools=(
                self._settings.enable_sandbox_tools and self._settings.is_sandbox
            ),
        )

    async def list_categories(
        self,
        account_type: str,
        next_cursor: str | None = None,
    ) -> JsonValue:
        """List Due account categories for individual or business onboarding."""
        return await self._due.meta.list_categories(account_type, next_cursor=next_cursor)

    async def list_countries(self) -> JsonValue:
        """List supported countries from Due."""
        return await self._due.meta.list_countries()

    async def list_country_subdivisions(self, country: str) -> JsonValue:
        """List subdivisions (states/provinces) for a 2-letter ISO country code."""
        return await self._due.meta.list_subdivisions(validate_country_code(country))

    async def list_channels(
        self,
        *,
        only_available: bool = False,
        due_account_id: str | None = None,
    ) -> JsonValue:
        """List all payment channels directly from Due."""
        return await self._due.meta.list_channels(
            only_available=only_available, account_id=due_account_id
        )

    async def list_schemas(self) -> JsonValue:
        """List recipient and account schemas from Due."""
        return await self._due.meta.list_schemas()

    # --- Banks & Institutions ---

    @staticmethod
    def list_banks() -> list[dict[str, Any]]:
        """Return metadata, recipient field specs, and compliance notes for all bank rails."""
        return [bank.to_metadata_dict() for bank in list_bank_rails()]

    @staticmethod
    def get_bank(schema: str) -> dict[str, Any]:
        """Return metadata, recipient field specs, and compliance notes for a bank schema."""
        return get_bank_rail(validate_schema_name(schema)).to_metadata_dict()

    async def list_institutions(self, user: CurrentUser, country: str, schema: str) -> JsonValue:
        """List financial institutions for a country and schema using the user's Due account."""
        country_code = validate_country_code(country)
        schema_name = validate_schema_name(schema)
        _, due_account_id = await require_due_account(user)
        return await self._due.meta.list_institutions(due_account_id, country_code, schema_name)

    # --- FX Markets & Quotes ---

    async def list_fx_markets(self) -> JsonValue:
        """List public FX markets and ask rates."""
        return await self._due.fx.list_markets()

    async def create_fx_quote(self, payload: FxQuoteRequest) -> JsonValue:
        """Create a 30-second executable FX quote."""
        body: dict[str, str] = {
            "currencyIn": payload.currency_in.upper(),
            "currencyOut": payload.currency_out.upper(),
        }
        if payload.amount_in is not None:
            body["amountIn"] = payload.amount_in
        if payload.amount_out is not None:
            body["amountOut"] = payload.amount_out
        return await self._due.fx.create_quote(body)


def get_meta_service() -> MetaService:
    """FastAPI dependency provider for MetaService."""
    return MetaService()
