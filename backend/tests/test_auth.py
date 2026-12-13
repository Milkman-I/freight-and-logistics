from types import SimpleNamespace

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.core.errors import DueAPIError
from app.main import app


def test_jwt_auth_missing_malformed_forged_and_valid(env) -> None:
    env.fake_db.auth.tokens["valid-tok"] = SimpleNamespace(
        user=SimpleNamespace(id="user-1", email="jane@example.com")
    )
    env.fake_db.auth.tokens["empty-user-tok"] = SimpleNamespace(user=None)
    env.fake_db.auth.tokens["no-email-tok"] = SimpleNamespace(
        user=SimpleNamespace(id="user-1", email=None)
    )

    with TestClient(app) as client:
        # Missing Authorization header -> 401
        r_missing = client.get("/api/onboarding/status")
        assert r_missing.status_code == 401
        assert r_missing.json()["detail"]["code"] == "missing_bearer_token"

        # Non-Bearer scheme / empty Bearer -> 401
        for header in ("Basic abc123", "Bearer ", "Bearer"):
            res = client.get("/api/onboarding/status", headers={"Authorization": header})
            assert res.status_code == 401
            assert res.json()["detail"]["code"] == "missing_bearer_token"

        # Forged / tampered / expired JWT -> 401
        for bad_tok in (
            "wrong-token",
            "eyJhbGciOiJub25lIn0.eyJzdWIiOiJhZG1pbiJ9.",
            "' OR '1'='1",
        ):
            r_bad = client.get(
                "/api/onboarding/status",
                headers={"Authorization": f"Bearer {bad_tok}"},
            )
            assert r_bad.status_code == 401
            assert r_bad.json()["detail"]["code"] == "invalid_token"

        # Supabase Auth returns empty user -> 401
        r_empty = client.get(
            "/api/onboarding/status",
            headers={"Authorization": "Bearer empty-user-tok"},
        )
        assert r_empty.status_code == 401
        assert r_empty.json()["detail"]["code"] == "invalid_token"

        # Valid token with None email succeeds
        r_ok = client.get(
            "/api/onboarding/status",
            headers={"Authorization": "Bearer no-email-tok"},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["kyc_status"] == "not_started"

        # Authenticated user missing row in public.profiles -> 404
        env.fake_db.auth.tokens["no-profile-tok"] = SimpleNamespace(
            user=SimpleNamespace(id="user-ghost", email="ghost@example.com")
        )
        r_ghost = client.get(
            "/api/onboarding/status",
            headers={"Authorization": "Bearer no-profile-tok"},
        )
        assert r_ghost.status_code == 404
        assert r_ghost.json()["detail"]["code"] == "profile_not_found"


def test_transient_auth_outage_returns_503_not_401(env) -> None:
    env.fake_db.auth.tokens["http-err-tok"] = httpx.ConnectError("auth down")
    env.fake_db.auth.tokens["runtime-err-tok"] = RuntimeError("unexpected")

    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}

        for tok in ("http-err-tok", "runtime-err-tok"):
            res = client.get("/api/onboarding/status", headers={"Authorization": f"Bearer {tok}"})
            assert res.status_code == 503
            assert res.json()["detail"]["code"] == "auth_service_unavailable"


async def test_optional_due_account_id_propagates_503(env) -> None:
    from fastapi.security import HTTPAuthorizationCredentials

    from app.core.auth import get_optional_due_account_id

    env.fake_db.auth.tokens["down-tok"] = httpx.ConnectError("auth down")
    assert await get_optional_due_account_id(None) is None
    assert (
        await get_optional_due_account_id(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials="invalid")
        )
        is None
    )
    with pytest.raises(DueAPIError) as exc_info:
        await get_optional_due_account_id(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials="down-tok")
        )
    assert exc_info.value.status_code == 503


@respx.mock
def test_account_and_verification_guards(env) -> None:
    env.set_user("user-1", "jane@example.com")
    account_route = respx.get("https://api.sandbox.due.network/v1/accounts/acct_due_1").mock(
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
    respx.post("https://api.sandbox.due.network/v1/vaults").mock(
        return_value=httpx.Response(
            200, json={"id": "key_1", "address": "0x1111111111111111111111111111111111111111"}
        )
    )
    respx.post("https://api.sandbox.due.network/v1/wallets").mock(
        return_value=httpx.Response(
            200, json={"id": "wlt_1", "address": "evm:0x1111111111111111111111111111111111111111"}
        )
    )

    with TestClient(app) as client:
        # No due_account_id yet -> 409 onboarding_not_started
        r_va = client.get("/api/virtual-accounts")
        assert r_va.status_code == 409
        assert r_va.json()["detail"]["code"] == "onboarding_not_started"

        # Has due_account_id, KYC under_review -> syncs Due (still manual_review) -> 403 kyc_not_approved
        env.seed_profile(kyc_status="under_review", tos_status="pending")
        r_kyc = client.post("/api/wallets/vault")
        assert r_kyc.status_code == 403
        assert r_kyc.json()["detail"]["code"] == "kyc_not_approved"

        # KYC approved, ToS pending -> syncs Due (still pending) -> 403 tos_not_accepted
        env.seed_profile(kyc_status="approved", tos_status="pending")
        r_tos = client.post("/api/wallets/vault")
        assert r_tos.status_code == 403
        assert r_tos.json()["detail"]["code"] == "tos_not_accepted"

        # Stale local profile (under_review/pending) auto-syncs from Due (passed/accepted) and succeeds
        env.seed_profile(kyc_status="under_review", tos_status="pending")
        r_ok = client.post("/api/wallets/vault")
        assert r_ok.status_code == 200
        assert account_route.call_count == 3
        assert env.store["profiles"][0]["kyc_status"] == "approved"
        assert env.store["profiles"][0]["tos_status"] == "accepted"


def test_cross_user_idor_protection_across_resources(env) -> None:
    env.seed_profile(user_id="user-1", due_account_id="acct_u1")
    env.seed_profile(user_id="attacker", email="evil@example.com", due_account_id="acct_evil")
    env.store["wallets"].append(
        {
            "id": "w_u1",
            "user_id": "user-1",
            "kind": "external",
            "due_wallet_id": "wlt_u1",
            "address": "0x1111111111111111111111111111111111111111",
        }
    )
    env.store["virtual_accounts"].append(
        {"id": "va_u1", "user_id": "user-1", "due_va_key": "k_u1", "status": "active"}
    )
    env.store["recipients"].append(
        {"id": "rcp_u1", "user_id": "user-1", "due_recipient_id": "rcp_due_u1", "is_active": True}
    )
    env.store["transfers"].append(
        {"id": "tf_u1", "user_id": "user-1", "due_transfer_id": "due_tf_u1", "direction": "out"}
    )
    env.store["compliance_submissions"].append(
        {"user_id": "user-1", "due_submission_id": "ksub_u1", "status": "open"}
    )
    env.store["information_requests"].append(
        {"user_id": "user-1", "due_rfi_id": "ir_u1", "status": "requested"}
    )

    env.set_user("attacker", "evil@example.com")
    with TestClient(app) as client:
        assert client.get("/api/wallets/w_u1/balance").status_code == 404
        assert client.get("/api/virtual-accounts/va_u1").status_code == 404
        assert client.delete("/api/virtual-accounts/va_u1").status_code == 404
        assert client.get("/api/virtual-accounts/va_u1/micro-deposits").status_code == 404
        assert client.get("/api/recipients/rcp_u1").status_code == 404
        assert client.delete("/api/recipients/rcp_u1").status_code == 404
        assert client.get("/api/transfers/tf_u1").status_code == 404
        assert client.post("/api/transfers/tf_u1/funding-address").status_code == 404
        assert client.post("/api/compliance/submissions/ksub_u1/link").status_code == 404
        assert client.post("/api/compliance/rfi/ir_u1/link").status_code == 404
