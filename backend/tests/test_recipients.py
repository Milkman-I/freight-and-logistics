import httpx
import respx
from fastapi.testclient import TestClient

from app.main import app


@respx.mock
def test_recipients_crud_sync_and_isolation(env) -> None:
    env.set_user("user-1", "jane@example.com")
    env.seed_profile(due_account_id="acct_rcp1", kyc_status="approved", tos_status="accepted")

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
    respx.delete("https://api.sandbox.due.network/v1/recipients/rcp_due_1").mock(
        return_value=httpx.Response(204)
    )

    with TestClient(app) as client:
        created = client.post(
            "/api/recipients",
            json={
                "name": "Euro Partner",
                "details": {"schema": "bank_sepa", "IBAN": "DE89370400440532013000"},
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

        refreshed = client.get(f"/api/recipients/{rcp_id}")
        assert refreshed.status_code == 200
        assert refreshed.json()["label"] == "Euro Partner Updated"

        deleted = client.delete(f"/api/recipients/{rcp_id}")
        assert deleted.status_code == 200
        assert deleted.json()["is_active"] is False
        assert client.get("/api/recipients").json()["recipients"] == []

        # Cross-user 404 isolation
        env.store["recipients"].append(
            {
                "id": "rcp_other",
                "user_id": "user-2",
                "due_recipient_id": "d_other",
                "is_active": True,
            }
        )
        assert client.get("/api/recipients/rcp_other").status_code == 404
        assert client.delete("/api/recipients/rcp_other").status_code == 404
