from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import uuid4

import httpx
import jwt
import pytest
import respx
from fastapi import Depends, FastAPI
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.core.auth import (
    get_current_user,
    get_optional_due_account_id,
    get_user_profile,
    require_due_account,
    require_verified_user,
)
from app.core.errors import DueAPIError, due_api_error_handler, sqlalchemy_error_handler
from app.core.security import create_access_token
from app.db.compliance import save_rfi, save_submission
from app.db.profiles import get_profile
from app.main import app as full_app
from app.routers import auth as auth_router
from app.schemas.auth import CurrentUser
from tests.conftest import TestEnv, make_test_settings


def _make_auth_app() -> FastAPI:
    """Create a minimal FastAPI app mounting auth routes and guard probe routes."""
    auth_app = FastAPI()
    auth_app.add_exception_handler(DueAPIError, due_api_error_handler)
    auth_app.add_exception_handler(SQLAlchemyError, sqlalchemy_error_handler)
    auth_app.include_router(auth_router.router)

    @auth_app.get("/_test/profile")
    async def _probe_profile(
        user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> dict[str, str]:
        profile = await get_user_profile(user.id)
        return {"id": str(profile.id), "status": profile.status}

    @auth_app.get("/_test/due-account")
    async def _probe_due_account(
        user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> dict[str, str]:
        profile, due_account_id = await require_due_account(user)
        return {"id": str(profile.id), "due_account_id": due_account_id}

    @auth_app.get("/_test/verified")
    async def _probe_verified(
        user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> dict[str, str]:
        profile, due_account_id = await require_verified_user(user)
        return {
            "id": str(profile.id),
            "due_account_id": due_account_id,
            "kyc_status": profile.kyc_status,
            "tos_status": profile.tos_status,
        }

    return auth_app


async def test_local_jwt_auth_missing_malformed_expired_wrong_secret_wrong_type_and_valid(
    env: TestEnv,
) -> None:
    active_user = await env.seed_profile(email="jane@example.com", status="active")
    blocked_user = await env.seed_profile(email="blocked@example.com", status="deactivated")

    valid_tok, _ = create_access_token(active_user.id, active_user.email, env.settings)
    blocked_tok, _ = create_access_token(blocked_user.id, blocked_user.email, env.settings)
    ghost_tok, _ = create_access_token(uuid4(), "ghost@example.com", env.settings)

    now = int(datetime.now(UTC).timestamp())
    expired_tok = jwt.encode(
        {
            "sub": str(active_user.id),
            "email": active_user.email,
            "type": "access",
            "iat": now - 120,
            "exp": now - 60,
        },
        env.settings.jwt_secret_key,
        algorithm="HS256",
    )
    wrong_secret_tok = jwt.encode(
        {
            "sub": str(active_user.id),
            "email": active_user.email,
            "type": "access",
            "iat": now,
            "exp": now + 300,
        },
        "completely-different-jwt-secret-key-32bytes",
        algorithm="HS256",
    )
    wrong_type_tok = jwt.encode(
        {
            "sub": str(active_user.id),
            "email": active_user.email,
            "type": "refresh",
            "iat": now,
            "exp": now + 300,
        },
        env.settings.jwt_secret_key,
        algorithm="HS256",
    )
    bad_uuid_tok = jwt.encode(
        {
            "sub": "not-a-uuid",
            "email": active_user.email,
            "type": "access",
            "iat": now,
            "exp": now + 300,
        },
        env.settings.jwt_secret_key,
        algorithm="HS256",
    )

    app = _make_auth_app()
    with TestClient(app) as client:
        # Missing Authorization header -> 401 missing_bearer_token
        r_missing = client.get("/_test/profile")
        assert r_missing.status_code == 401
        assert r_missing.json()["detail"]["code"] == "missing_bearer_token"

        # Non-Bearer scheme / empty Bearer -> 401 missing_bearer_token
        for header in ("Basic abc123", "Bearer ", "Bearer"):
            res = client.get("/_test/profile", headers={"Authorization": header})
            assert res.status_code == 401
            assert res.json()["detail"]["code"] == "missing_bearer_token"

        # Malformed / forged / expired / wrong-secret / wrong-type / bad-uuid JWT -> 401
        for bad_tok in (
            "not-a-jwt",
            "eyJhbGciOiJub25lIn0.eyJzdWIiOiJhZG1pbiJ9.",
            expired_tok,
            wrong_secret_tok,
            wrong_type_tok,
            bad_uuid_tok,
        ):
            r_bad = client.get("/_test/profile", headers={"Authorization": f"Bearer {bad_tok}"})
            assert r_bad.status_code == 401
            assert r_bad.json()["detail"]["code"] == "invalid_token"

        # Valid JWT -> 200
        r_ok = client.get("/_test/profile", headers={"Authorization": f"Bearer {valid_tok}"})
        assert r_ok.status_code == 200
        assert r_ok.json() == {"id": str(active_user.id), "status": "active"}

        # Missing profile row -> 404 profile_not_found
        r_ghost = client.get("/_test/profile", headers={"Authorization": f"Bearer {ghost_tok}"})
        assert r_ghost.status_code == 404
        assert r_ghost.json()["detail"]["code"] == "profile_not_found"

        # Deactivated profile -> 403 account_blocked
        r_blocked = client.get("/_test/profile", headers={"Authorization": f"Bearer {blocked_tok}"})
        assert r_blocked.status_code == 403
        assert r_blocked.json()["detail"]["code"] == "account_blocked"


async def test_optional_due_account_id_handles_invalid_valid_and_503(
    env: TestEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await env.seed_profile(
        email="opt@example.com",
        due_account_id="acct_opt_1",
        status="active",
    )
    blocked = await env.seed_profile(
        email="opt_blocked@example.com",
        due_account_id="acct_blocked_1",
        status="deactivated",
    )
    valid_tok, _ = create_access_token(user.id, user.email, env.settings)
    blocked_tok, _ = create_access_token(blocked.id, blocked.email, env.settings)

    assert await get_optional_due_account_id(None) is None
    assert (
        await get_optional_due_account_id(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials="invalid-token")
        )
        is None
    )
    assert (
        await get_optional_due_account_id(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials=blocked_tok)
        )
        is None
    )
    assert (
        await get_optional_due_account_id(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials=valid_tok)
        )
        == "acct_opt_1"
    )

    # Missing jwt_secret_key (503 auth_not_configured) propagates instead of returning None
    unconfigured = make_test_settings(jwt_secret_key="")
    monkeypatch.setattr("app.core.auth.get_settings", lambda: unconfigured)
    with pytest.raises(DueAPIError) as exc_info:
        await get_optional_due_account_id(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials=valid_tok)
        )
    assert exc_info.value.status_code == 503
    assert exc_info.value.code == "auth_not_configured"


@respx.mock
async def test_account_and_verification_guards_with_sync(env: TestEnv) -> None:
    no_due_user = await env.seed_profile(
        email="nodue@example.com",
        due_account_id=None,
        kyc_status="not_started",
        tos_status="pending",
    )
    sync_user = await env.seed_profile(
        email="sync@example.com",
        due_account_id="acct_due_sync_1",
        kyc_status="under_review",
        tos_status="pending",
    )

    no_due_tok, _ = create_access_token(no_due_user.id, no_due_user.email, env.settings)
    sync_tok, _ = create_access_token(sync_user.id, sync_user.email, env.settings)

    account_route = respx.get("https://api.sandbox.due.network/v1/accounts/acct_due_sync_1").mock(
        side_effect=[
            httpx.Response(
                200,
                json={
                    "status": "onboarding",
                    "kyc": {"status": "manual_review"},
                    "tos": {"status": "pending"},
                },
            ),
            httpx.Response(
                200,
                json={
                    "status": "active",
                    "kyc": {"status": "passed"},
                    "tos": {"status": "pending"},
                },
            ),
            httpx.Response(
                200,
                json={
                    "status": "active",
                    "kyc": {"status": "passed"},
                    "tos": {"status": "accepted"},
                },
            ),
        ]
    )

    app = _make_auth_app()
    with TestClient(app) as client:
        # No due_account_id yet -> 409 onboarding_not_started
        r_no_due = client.get(
            "/_test/due-account",
            headers={"Authorization": f"Bearer {no_due_tok}"},
        )
        assert r_no_due.status_code == 409
        assert r_no_due.json()["detail"]["code"] == "onboarding_not_started"

        # 1st sync: KYC still manual_review -> 403 kyc_not_approved
        r_kyc = client.get("/_test/verified", headers={"Authorization": f"Bearer {sync_tok}"})
        assert r_kyc.status_code == 403
        assert r_kyc.json()["detail"]["code"] == "kyc_not_approved"

        # 2nd sync: KYC passed, ToS pending -> 403 tos_not_accepted
        r_tos = client.get("/_test/verified", headers={"Authorization": f"Bearer {sync_tok}"})
        assert r_tos.status_code == 403
        assert r_tos.json()["detail"]["code"] == "tos_not_accepted"

        # 3rd sync: KYC passed + ToS accepted -> 200 and persisted
        r_ok = client.get("/_test/verified", headers={"Authorization": f"Bearer {sync_tok}"})
        assert r_ok.status_code == 200
        assert r_ok.json()["kyc_status"] == "approved"
        assert r_ok.json()["tos_status"] == "accepted"
        assert account_route.call_count == 3

    reloaded = await get_profile(sync_user.id)
    assert reloaded is not None
    assert reloaded.kyc_status == "approved"
    assert reloaded.tos_status == "accepted"


@respx.mock
async def test_require_verified_user_blocks_immediately_when_due_sync_returns_deactivated(
    env: TestEnv,
) -> None:
    """Review Focus #5: deactivated status returned by Due during sync raises 403 immediately."""
    profile = await env.seed_profile(
        email="revoked_on_due@example.com",
        due_account_id="acct_deact_1",
        kyc_status="under_review",
        tos_status="pending",
        status="active",
    )
    user = CurrentUser(id=profile.id, email=profile.email)

    route = respx.get("https://api.sandbox.due.network/v1/accounts/acct_deact_1").mock(
        return_value=httpx.Response(
            200,
            json={
                "status": "deactivated",
                "kyc": {"status": "passed"},
                "tos": {
                    "status": "accepted",
                    "acceptedAt": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
                },
            },
        )
    )

    with pytest.raises(DueAPIError) as exc_info:
        await require_verified_user(user, due=env.due_client)

    assert route.call_count == 1
    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "account_blocked"

    reloaded = await get_profile(profile.id)
    assert reloaded is not None
    assert reloaded.status == "deactivated"


async def test_cross_user_idor_protection_across_resources(env: TestEnv) -> None:
    victim = await env.seed_profile(email="victim@example.com", due_account_id="acct_u1")
    attacker = await env.seed_profile(email="evil@example.com", due_account_id="acct_evil")

    wallet = await env.seed_wallet(
        victim.id,
        kind="external",
        due_wallet_id="wlt_u1",
        address="0x1111111111111111111111111111111111111111",
    )
    va = await env.seed_virtual_account(victim.id, due_va_key="k_u1", status="active")
    rcp = await env.seed_recipient(victim.id, due_recipient_id="rcp_due_u1", is_active=True)
    tf = await env.seed_transfer(victim.id, due_transfer_id="due_tf_u1", direction="out")
    await save_submission(user_id=victim.id, due_submission_id="ksub_u1", status="open")
    await save_rfi(
        user_id=victim.id,
        due_rfi_id="ir_u1",
        kind="due_diligence",
        status="requested",
    )

    env.set_user(attacker.id, attacker.email)
    with TestClient(full_app) as client:
        assert client.get(f"/api/wallets/{wallet.id}/balance").status_code == 404
        assert client.get(f"/api/virtual-accounts/{va.id}").status_code == 404
        assert client.delete(f"/api/virtual-accounts/{va.id}").status_code == 405
        assert client.get(f"/api/virtual-accounts/{va.id}/micro-deposits").status_code == 404
        assert client.get(f"/api/recipients/{rcp.id}").status_code == 404
        assert client.delete(f"/api/recipients/{rcp.id}").status_code == 404
        assert client.get(f"/api/transfers/{tf.id}").status_code == 404
        assert client.post(f"/api/transfers/{tf.id}/funding-address").status_code == 404
        assert client.post("/api/compliance/submissions/ksub_u1/link").status_code == 404
        assert client.post("/api/compliance/rfi/ir_u1/link").status_code == 404
