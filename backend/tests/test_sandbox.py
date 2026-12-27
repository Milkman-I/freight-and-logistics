import json
from uuid import uuid4

import httpx
import respx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.core.auth import get_current_user
from app.core.errors import DueAPIError, due_api_error_handler, sqlalchemy_error_handler
from app.routers import sandbox as sandbox_router
from app.schemas.auth import CurrentUser
from tests.conftest import TestEnv, make_test_settings


def _make_sandbox_app(user: CurrentUser) -> FastAPI:
    test_app = FastAPI()
    test_app.add_exception_handler(DueAPIError, due_api_error_handler)  # type: ignore[arg-type]
    test_app.add_exception_handler(SQLAlchemyError, sqlalchemy_error_handler)  # type: ignore[arg-type]
    test_app.include_router(sandbox_router.router)
    test_app.dependency_overrides[get_current_user] = lambda: user
    return test_app


@respx.mock
async def test_sandbox_routes_guards_and_payin(env: TestEnv) -> None:
    profile = await env.seed_profile(
        email="jane@example.com",
        due_account_id="acct_sb1",
        kyc_status="not_started",
        tos_status="pending",
    )
    user = CurrentUser(id=profile.id, email=profile.email)

    va_us = await env.seed_virtual_account(
        profile.id,
        due_va_key="k_us1",
        schema_in="bank_us",
        currency_in="USD",
        details={"routingNumber": "021000021", "accountNumber": "123456"},
    )
    va_none_details = await env.seed_virtual_account(
        profile.id,
        due_va_key="k_pend_none",
        schema_in="bank_us",
        currency_in="USD",
        status="pending",
        details=None,
    )
    va_empty_details = await env.seed_virtual_account(
        profile.id,
        due_va_key="k_pend_empty",
        schema_in="bank_us",
        currency_in="USD",
        status="pending",
        details={},
    )

    app = _make_sandbox_app(user)
    with TestClient(app) as client:
        # Guard 1: enable_sandbox_tools=False -> 404
        disabled = make_test_settings(
            **{**env.settings.model_dump(), "enable_sandbox_tools": False}
        )
        env._monkeypatch.setattr("app.routers.sandbox.get_settings", lambda: disabled)
        assert client.post("/api/dev/kyc/approve").status_code == 404

        # Guard 2: live URL even if enable_sandbox_tools=True -> 404
        prod = make_test_settings(
            **{
                **env.settings.model_dump(),
                "enable_sandbox_tools": True,
                "due_api_url": "https://api.due.network",
            }
        )
        env._monkeypatch.setattr("app.routers.sandbox.get_settings", lambda: prod)
        assert client.post("/api/dev/kyc/approve").status_code == 404

        # Enabled in sandbox
        env._monkeypatch.setattr("app.routers.sandbox.get_settings", lambda: env.settings)
        respx.post("https://api.sandbox.due.network/dev/sumsub/applicants/acct_sb1/approve").mock(
            return_value=httpx.Response(200, json={"ok": True})
        )
        respx.post(
            "https://api.sandbox.due.network/dev/sumsub/applicants/acct_sb1/applicantReviewed/RED"
        ).mock(return_value=httpx.Response(200, json={"rejected": "RETRY"}))
        payin_route = respx.post("https://api.sandbox.due.network/dev/payin").mock(
            return_value=httpx.Response(200, json={"id": "payin_1"})
        )

        assert client.post("/api/dev/kyc/approve").json() == {
            "due_account_id": "acct_sb1",
            "result": {"ok": True},
        }
        assert client.post("/api/dev/kyc/reject", json={"reject_type": "RETRY"}).json() == {
            "due_account_id": "acct_sb1",
            "result": {"rejected": "RETRY"},
        }
        assert (
            client.post("/api/dev/kyc/reject", json={"reject_type": "INVALID"}).status_code == 422
        )

        # Payin on bank_us VA auto-maps rail to "ach"
        payin = client.post(
            "/api/dev/payin",
            json={"virtual_account_id": str(va_us.id), "amount": "250.00", "reference": "INV-1"},
        )
        assert payin.status_code == 200
        sent = json.loads(payin_route.calls.last.request.content.decode("utf-8"))
        assert sent["currency"] == "USD"
        assert sent["rail"] == "ach"
        assert sent["recipient"] == {"routingNumber": "021000021", "accountNumber": "123456"}

        # Pending VA with None details -> 409
        pend_none = client.post(
            "/api/dev/payin", json={"virtual_account_id": str(va_none_details.id)}
        )
        assert pend_none.status_code == 409
        assert pend_none.json()["detail"]["code"] == "virtual_account_pending"

        # Pending VA with empty {} details -> 409
        pend_empty = client.post(
            "/api/dev/payin", json={"virtual_account_id": str(va_empty_details.id)}
        )
        assert pend_empty.status_code == 409
        assert pend_empty.json()["detail"]["code"] == "virtual_account_pending"

        # Conflicting virtual_account_id + recipient -> 422
        conflict = client.post(
            "/api/dev/payin",
            json={
                "virtual_account_id": str(va_us.id),
                "recipient": {"iban": "DE89370400440532013000"},
            },
        )
        assert conflict.status_code == 422
        assert conflict.json()["detail"]["code"] == "conflicting_payin_target"

        # Missing valid UUID VA -> 404
        assert (
            client.post("/api/dev/payin", json={"virtual_account_id": str(uuid4())}).status_code
            == 404
        )

        # Invalid UUID virtual_account_id -> 422
        assert (
            client.post("/api/dev/payin", json={"virtual_account_id": "not-a-uuid"}).status_code
            == 422
        )

        # Direct recipient without virtual_account_id works cleanly
        direct = client.post(
            "/api/dev/payin",
            json={
                "currency": "eur",
                "rail": "sepa",
                "amount": "50.00",
                "recipient": {"iban": "DE89370400440532013000"},
            },
        )
        assert direct.status_code == 200
        sent_direct = json.loads(payin_route.calls.last.request.content.decode("utf-8"))
        assert sent_direct["currency"] == "EUR"
        assert sent_direct["recipient"] == {"iban": "DE89370400440532013000"}
