from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query

from app.core.auth import get_current_user, get_optional_due_account_id, require_active_user
from app.core.enums import AccountType
from app.schemas.auth import CurrentUser
from app.schemas.meta import JsonValue, RuntimeConfigResponse
from app.schemas.transfers import FxQuoteRequest
from app.services.meta import MetaService, get_meta_service

router = APIRouter(tags=["meta", "fx"])


# --- Runtime & Reference Metadata ---


@router.get("/api/meta/config")
async def get_runtime_config(
    svc: Annotated[MetaService, Depends(get_meta_service)],
) -> RuntimeConfigResponse:
    """Return public runtime configuration (default settlement rail and sandbox flags)."""
    return svc.get_runtime_config()


@router.get("/api/meta/categories")
async def list_categories(
    svc: Annotated[MetaService, Depends(get_meta_service)],
    account_type: Annotated[AccountType, Query()] = AccountType.INDIVIDUAL,
    next_cursor: Annotated[str | None, Query(alias="next")] = None,
) -> JsonValue:
    """List Due onboarding account categories."""
    return await svc.list_categories(account_type, next_cursor)


@router.get("/api/meta/countries")
async def list_countries(
    svc: Annotated[MetaService, Depends(get_meta_service)],
) -> JsonValue:
    """List supported countries."""
    return await svc.list_countries()


@router.get("/api/meta/countries/{country}/subdivisions")
async def list_country_subdivisions(
    svc: Annotated[MetaService, Depends(get_meta_service)],
    country: Annotated[str, Path(min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$")],
) -> JsonValue:
    """List subdivisions for a given 2-letter ISO country code."""
    return await svc.list_country_subdivisions(country)


@router.get("/api/meta/channels")
async def list_channels(
    svc: Annotated[MetaService, Depends(get_meta_service)],
    only_available: Annotated[bool, Query()] = False,
    due_account_id: Annotated[str | None, Depends(get_optional_due_account_id)] = None,
) -> JsonValue:
    """List all payment channels from Due, scoped to the user's account when authenticated."""
    return await svc.list_channels(only_available=only_available, due_account_id=due_account_id)


@router.get("/api/meta/schemas", dependencies=[Depends(require_active_user)])
async def list_schemas(
    svc: Annotated[MetaService, Depends(get_meta_service)],
) -> JsonValue:
    """List recipient schemas."""
    return await svc.list_schemas()


# --- Bank Rails & Institutions ---


@router.get("/api/meta/banks")
async def list_banks(
    svc: Annotated[MetaService, Depends(get_meta_service)],
) -> list[dict[str, Any]]:
    """List all 11 supported bank rail definitions."""
    return svc.list_banks()


@router.get("/api/meta/banks/{schema}")
async def get_bank(
    schema: str,
    svc: Annotated[MetaService, Depends(get_meta_service)],
) -> dict[str, Any]:
    """Get a single bank rail definition by schema or alias."""
    return svc.get_bank(schema)


@router.get("/api/meta/institutions/{country}/{schema}")
async def list_institutions(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    svc: Annotated[MetaService, Depends(get_meta_service)],
    country: Annotated[str, Path(min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$")],
    schema: Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")],
) -> JsonValue:
    """List financial institutions for a country and schema."""
    return await svc.list_institutions(user, country, schema)


# --- FX Markets & Quotes ---


@router.get("/api/fx/markets")
async def list_fx_markets(
    svc: Annotated[MetaService, Depends(get_meta_service)],
) -> JsonValue:
    """List public FX markets and ask rates."""
    return await svc.list_fx_markets()


@router.post("/api/fx/quote")
async def create_fx_quote(
    payload: FxQuoteRequest,
    svc: Annotated[MetaService, Depends(get_meta_service)],
) -> JsonValue:
    """Create a 30-second executable FX quote."""
    return await svc.create_fx_quote(payload)
