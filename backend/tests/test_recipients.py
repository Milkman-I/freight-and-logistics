import httpx
import respx
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import TestEnv


@respx.mock
async def test_recipients_crud_sync_and_isolation(env: TestEnv) -> None:
    profile = await env.seed_profile(
        email="jane@example.com",
        due_account_id="acct_rcp1",
        kyc_status="approved",
        tos_status="accepted",
    )
    other_profile = await env.seed_profile(
        email="other@example.com",
        due_account_id="acct_rcp2",
        kyc_status="approved",
        tos_status="accepted",
    )
    other_rcp = await env.seed_recipient(
        other_profile.id,
        due_recipient_id="d_other",
        label="Other Partner",
        schema="bank_us",
        is_active=True,
    )
    env.set_user(profile.id, profile.email)

    respx.post("https://api.sandbox.due.network/v1/recipients").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "rcp_due_1",
                "name": "Euro Partner",
                "isExternal": True,
                "isActive": True,
                "details": {"schema": "bank_sepa", "IBAN": "DE89370400440532013000"},
            },
        )
    )
    list_route = respx.get("https://api.sandbox.due.network/v1/recipients").mock(
        side_effect=[
            httpx.Response(
                200,
                json=[
                    {
                        "id": "rcp_due_2",
                        "label": "US Partner",
                        "isExternal": True,
                        "isActive": True,
                        "details": {"schema": "bank_us", "accountNumber": "123456"},
                    }
                ],
            ),
            httpx.Response(
                200,
                json=[
                    {
                        "id": "rcp_due_2",
                        "label": "US Partner",
                        "isExternal": True,
                        "isActive": False,
                        "details": {"schema": "bank_us", "accountNumber": "123456"},
                    }
                ],
            ),
        ]
    )
    respx.get("https://api.sandbox.due.network/v1/recipients/rcp_due_1").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "rcp_due_1",
                "label": "Euro Partner Updated",
                "isExternal": True,
                "isActive": True,
                "details": {"schema": "bank_sepa", "IBAN": "DE89370400440532013000"},
            },
        )
    )
    delete_route = respx.delete("https://api.sandbox.due.network/v1/recipients/rcp_due_1").mock(
        return_value=httpx.Response(204)
    )

    with TestClient(app) as client:
        # Whitespace-only name rejected with 422
        assert (
            client.post(
                "/api/recipients",
                json={
                    "name": "   ",
                    "details": {"schema": "bank_sepa", "IBAN": "DE89370400440532013000"},
                },
            ).status_code
            == 422
        )

        # Uppercase "BANK_US" schema cannot bypass BankUSRail validation
        bad_us = client.post(
            "/api/recipients",
            json={
                "name": "US Partner",
                "details": {"schema": " BANK_US ", "accountNumber": "123456"},
            },
        )
        assert bad_us.status_code == 422
        assert bad_us.json()["detail"]["code"] == "validation_error"

        created = client.post(
            "/api/recipients",
            json={
                "name": "  Euro Partner  ",
                "details": {"schema": "BANK_SEPA", "IBAN": "de89 3704 0044 0532 0130 00"},
            },
        )
        assert created.status_code == 200
        rcp_id = created.json()["id"]
        assert created.json()["schema"] == "bank_sepa"

        synced = client.get("/api/recipients?sync=true").json()["recipients"]
        assert len(synced) == 2
        assert dict(list_route.calls.last.request.url.params) == {"withDeleted": "true"}

        # Sync propagates Due-side deletion (isActive=False) for rcp_due_2
        after_sync = client.get("/api/recipients?sync=true").json()["recipients"]
        assert [r["due_recipient_id"] for r in after_sync] == ["rcp_due_1"]

        # GET with sync=false returns local row without hitting Due
        local_only = client.get(f"/api/recipients/{rcp_id}?sync=false")
        assert local_only.status_code == 200
        assert local_only.json()["label"] == "Euro Partner"

        refreshed = client.get(f"/api/recipients/{rcp_id}")
        assert refreshed.status_code == 200
        assert refreshed.json()["label"] == "Euro Partner Updated"

        deleted = client.delete(f"/api/recipients/{rcp_id}")
        assert deleted.status_code == 200
        assert deleted.json()["is_active"] is False
        assert client.get("/api/recipients").json()["recipients"] == []
        assert delete_route.call_count == 1

        # Deleting an already-deleted recipient returns 404 without calling Due DELETE again
        deleted_again = client.delete(f"/api/recipients/{rcp_id}")
        assert deleted_again.status_code == 404
        assert deleted_again.json()["detail"]["code"] == "recipient_not_found"
        assert delete_route.call_count == 1

        # Cross-user 404 isolation
        assert client.get(f"/api/recipients/{other_rcp.id}").status_code == 404
        assert client.delete(f"/api/recipients/{other_rcp.id}").status_code == 404
