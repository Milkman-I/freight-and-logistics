from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.clients.due import get_due_client
from app.core.auth import get_current_user, get_optional_due_account_id
from app.schemas.transfers import FxQuoteRequest

router = APIRouter(tags=["meta", "fx"])


@router.get("/api/meta/categories")
async def list_categories(
    account_type: str = Query(default="individual", pattern="^(individual|business)$"),
    next_cursor: str | None = Query(default=None, alias="next"),
) -> Any:
    return await get_due_client().get(
        "/v1/account_categories",
        params={"accountType": account_type, "next": next_cursor},
    )


@router.get("/api/meta/countries")
async def list_countries() -> Any:
    return await get_due_client().get("/v1/countries")


@router.get("/api/meta/countries/{country}/subdivisions")
async def list_country_subdivisions(country: str) -> Any:
    return await get_due_client().get(f"/v1/countries/subdivisions/{country.upper()}")


@router.get("/api/meta/channels")
async def list_channels(
    only_available: bool = Query(default=True),
    due_account_id: Annotated[str | None, Depends(get_optional_due_account_id)] = None,
) -> Any:
    params = {"onlyAvailable": "true"} if (only_available and due_account_id) else None
    return await get_due_client().get(
        "/v1/channels",
        params=params,
        account_id=due_account_id,
    )


@router.get("/api/meta/schemas", dependencies=[Depends(get_current_user)])
async def list_schemas() -> Any:
    return await get_due_client().get("/v1/schemas")


@router.get(
    "/api/meta/institutions/{country}/{schema}",
    dependencies=[Depends(get_current_user)],
)
async def list_institutions(country: str, schema: str) -> Any:
    return await get_due_client().get(f"/v1/financial_institutions/{country.upper()}/{schema}")


@router.get("/api/fx/markets")
async def fx_markets() -> Any:
    return await get_due_client().fx_get("/markets")


@router.post("/api/fx/quote")
async def fx_quote(payload: FxQuoteRequest) -> Any:
    body: dict[str, str] = {
        "currencyIn": payload.currency_in.upper(),
        "currencyOut": payload.currency_out.upper(),
    }
    if payload.amount_in is not None:
        body["amountIn"] = payload.amount_in
    if payload.amount_out is not None:
        body["amountOut"] = payload.amount_out
    return await get_due_client().fx_post("/quote", json_body=body)
