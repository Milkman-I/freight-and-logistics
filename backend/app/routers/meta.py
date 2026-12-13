from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query

from app.core.auth import CurrentUser, get_current_user, get_optional_due_account_id
from app.schemas.transfers import FxQuoteRequest
from app.services import meta as svc

router = APIRouter(tags=["meta", "fx"])


@router.get("/api/meta/config")
async def get_runtime_config() -> dict[str, Any]:
    """Return public runtime configuration (default settlement rail and sandbox flags)."""
    return svc.get_runtime_config()


@router.get("/api/meta/categories")
async def list_categories(
    account_type: str = Query(default="individual", pattern="^(individual|business)$"),
    next_cursor: str | None = Query(default=None, alias="next"),
) -> Any:
    """List Due onboarding account categories."""
    return await svc.list_categories(account_type, next_cursor)


@router.get("/api/meta/countries")
async def list_countries() -> Any:
    """List supported countries."""
    return await svc.list_countries()


@router.get("/api/meta/countries/{country}/subdivisions")
async def list_country_subdivisions(
    country: str = Path(min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$"),
) -> Any:
    """List subdivisions for a given 2-letter ISO country code."""
    return await svc.list_country_subdivisions(country)


@router.get("/api/meta/channels")
async def list_channels(
    only_available: bool = Query(default=False),
    due_account_id: Annotated[str | None, Depends(get_optional_due_account_id)] = None,
) -> Any:
    """List all payment channels from Due, scoped to the user's account when authenticated."""
    return await svc.list_channels(only_available=only_available, due_account_id=due_account_id)


@router.get("/api/meta/schemas", dependencies=[Depends(get_current_user)])
async def list_schemas() -> Any:
    """List recipient schemas."""
    return await svc.list_schemas()


@router.get("/api/meta/banks")
async def list_banks() -> list[dict[str, Any]]:
    """List all 11 supported bank rail definitions."""
    return svc.list_banks()


@router.get("/api/meta/banks/{schema}")
async def get_bank(schema: str) -> dict[str, Any]:
    """Get a single bank rail definition by schema or alias."""
    return svc.get_bank(schema)


@router.get("/api/meta/institutions/{country}/{schema}")
async def list_institutions(
    country: str, schema: str, user: Annotated[CurrentUser, Depends(get_current_user)]
) -> Any:
    """List financial institutions for a country and schema."""
    return await svc.list_institutions(user, country, schema)


@router.get("/api/fx/markets")
async def list_fx_markets() -> Any:
    """List public FX markets and ask rates."""
    return await svc.get_fx_markets()


@router.post("/api/fx/quote")
async def create_fx_quote(payload: FxQuoteRequest) -> Any:
    """Create a 30-second executable FX quote."""
    return await svc.create_fx_quote(payload)
