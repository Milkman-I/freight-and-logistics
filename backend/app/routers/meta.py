from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase_auth.errors import AuthError

from app.clients.due import get_due_client
from app.clients.supabase import get_supabase_client
from app.core.auth import CurrentUser, get_current_user, get_user_profile
from app.schemas.transfers import FxQuoteRequest

router = APIRouter(tags=["meta", "fx"])
_opt_bearer = HTTPBearer(auto_error=False)


async def _optional_due_account_id(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_opt_bearer)],
) -> str | None:
    if not credentials or not credentials.credentials:
        return None
    try:
        user_resp = await get_supabase_client().get_user_from_token(credentials.credentials)
        uid = getattr(getattr(user_resp, "user", None), "id", None)
        if not uid:
            return None
        profile = await get_user_profile(str(uid))
        return profile.get("due_account_id")
    except (AuthError, HTTPException, httpx.HTTPError, RuntimeError, ValueError):
        return None


@router.get("/api/meta/categories")
async def list_categories(
    account_type: str = Query(default="individual", pattern="^(individual|business)$"),
    next_cursor: str | None = Query(default=None, alias="next"),
) -> Any:
    return await get_due_client().get(
        "/v1/account_categories/",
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
    due_account_id: Annotated[str | None, Depends(_optional_due_account_id)] = None,
) -> Any:
    params = {"onlyAvailable": "true"} if (only_available and due_account_id) else None
    return await get_due_client().get(
        "/v1/channels",
        params=params,
        account_id=due_account_id,
    )


@router.get("/api/meta/schemas")
async def list_schemas(
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> Any:
    _ = user
    return await get_due_client().get("/v1/schemas")


@router.get("/api/meta/institutions/{country}/{schema}")
async def list_institutions(
    country: str,
    schema: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> Any:
    _ = user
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
