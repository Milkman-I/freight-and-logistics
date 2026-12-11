import httpx
import respx

from bot.api_client import AdminApiClient
from bot.config import BotSettings
from bot.handlers import (
    format_bps_pct,
    format_dashboard,
    format_fee_summary,
    format_user_card,
    is_authorized,
)


def test_allowed_telegram_user_ids_only() -> None:
    cfg = BotSettings(_env_file=None)
    for uid in (286806475, 8409672611, 5922700968, 1467849910):
        assert is_authorized(uid, cfg) is True
    assert is_authorized(999999999, cfg) is False
    assert is_authorized(None, cfg) is False


def test_user_card_shows_email_and_hides_uuid() -> None:
    user_uuid = "0f3fda9f-ae6f-47f1-a38a-2ab17be71b44"
    card = format_user_card(
        {
            "id": user_uuid,
            "email": "mohamed@freightandlogistics.online",
            "full_name": "Mohammed Rashid",
            "account_type": "business",
            "country": "US",
            "kyc_status": "approved",
            "effective_app_fee_bps": 250,
            "effective_app_fee_amount": 0.0,
        },
        {"app_fee_bps": 250, "app_fee_amount": 0.0},
    )
    assert "mohamed@freightandlogistics.online" in card
    assert "2.50%" in card
    assert "250 bps" in card
    assert "$25.00" in card
    assert user_uuid not in card
    assert format_bps_pct(0) == "0%"
    assert format_bps_pct(50) == "0.50%"

    defaults = {"app_fee_bps": 250, "app_fee_amount": 0.0}
    sample_users = [
        {"email": "a@x.com", "kyc_status": "approved", "effective_app_fee_bps": 250, "effective_app_fee_amount": 0.0},
        {"email": "b@x.com", "kyc_status": "not_started", "effective_app_fee_bps": 50, "effective_app_fee_amount": 0.0},
    ]
    dash = format_dashboard(sample_users, defaults)
    assert "Total Users: <b>2</b>" in dash
    assert "Custom Rates: <b>1</b>" in dash
    summary = format_fee_summary(sample_users, defaults)
    assert "b@x.com" in summary
    assert "a@x.com" not in summary


@respx.mock
async def test_admin_api_client_list_and_update() -> None:
    client = AdminApiClient("https://api.freight-logistics.xyz", "secret-admin-key")
    respx.get("https://api.freight-logistics.xyz/api/admin/users").mock(
        return_value=httpx.Response(
            200,
            json={
                "defaults": {"app_fee_bps": 250, "app_fee_amount": 0.0},
                "users": [
                    {
                        "id": "u-1",
                        "email": "alice@freight.xyz",
                        "effective_app_fee_bps": 250,
                        "effective_app_fee_amount": 0.0,
                    }
                ],
            },
        )
    )
    respx.patch("https://api.freight-logistics.xyz/api/admin/users/u-1/fees").mock(
        return_value=httpx.Response(
            200,
            json={
                "user": {
                    "id": "u-1",
                    "email": "alice@freight.xyz",
                    "app_fee_bps": 50,
                    "effective_app_fee_bps": 50,
                    "effective_app_fee_amount": 0.0,
                }
            },
        )
    )

    listed = await client.list_users()
    assert listed["users"][0]["email"] == "alice@freight.xyz"

    updated = await client.update_user_fees("u-1", app_fee_bps=50, update_bps=True)
    assert updated["user"]["app_fee_bps"] == 50

    respx.patch("https://api.freight-logistics.xyz/api/admin/users/u-1/status").mock(
        return_value=httpx.Response(
            200,
            json={"user": {"id": "u-1", "email": "alice@freight.xyz", "status": "blocked"}},
        )
    )
    blocked = await client.update_user_status("u-1", "blocked")
    assert blocked["user"]["status"] == "blocked"
