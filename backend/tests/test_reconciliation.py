from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import respx

from app.db.transfers import get_user_transfer, save_transfer
from app.services.reconciliation import ReconciliationService
from tests.conftest import DUE_SANDBOX_URL, TestEnv


async def test_sweep_expired_transfers_updates_only_expired_awaiting_rows(env: TestEnv) -> None:
    user = await env.seed_profile(email="sweep@example.com", due_account_id="acct_sweep")
    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)

    expired_tf = await save_transfer(
        user_id=user.id,
        due_transfer_id="tf_exp_1",
        direction="out",
        amount=Decimal("100"),
        currency="USDC",
        status="awaiting_funds",
        fee=Decimal("0"),
        app_fee=Decimal("0"),
        expires_at=now - timedelta(minutes=5),
    )
    future_tf = await save_transfer(
        user_id=user.id,
        due_transfer_id="tf_fut_1",
        direction="out",
        amount=Decimal("100"),
        currency="USDC",
        status="awaiting_funds",
        fee=Decimal("0"),
        app_fee=Decimal("0"),
        expires_at=now + timedelta(minutes=30),
    )
    stale_null_tf = await env.seed_transfer(
        user.id,
        due_transfer_id="tf_null_old",
        status="awaiting_funds",
        created_at=now - timedelta(hours=25),
    )
    fresh_null_tf = await env.seed_transfer(
        user.id,
        due_transfer_id="tf_null_fresh",
        status="awaiting_funds",
        created_at=now - timedelta(hours=2),
    )

    with respx.mock(base_url=DUE_SANDBOX_URL, assert_all_called=True) as mock:
        mock.get("/v1/transfers/tf_exp_1").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": "tf_exp_1",
                    "status": "expired",
                    "source": {"currency": "USDC", "amount": "100"},
                    "destination": {"currency": "USD", "amount": "100"},
                },
            )
        )
        mock.get("/v1/transfers/tf_null_old").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": "tf_null_old",
                    "status": "expired",
                    "source": {"currency": "USDC", "amount": "100"},
                    "destination": {"currency": "USD", "amount": "100"},
                },
            )
        )
        svc = ReconciliationService(due=env.due_client, settings=env.settings)
        swept = await svc.sweep_expired_transfers(now=now)

    assert swept == 2
    refreshed_exp = await get_user_transfer(user.id, expired_tf.id)
    refreshed_fut = await get_user_transfer(user.id, future_tf.id)
    refreshed_null_old = await get_user_transfer(user.id, stale_null_tf.id)
    refreshed_null_fresh = await get_user_transfer(user.id, fresh_null_tf.id)
    assert refreshed_exp is not None and refreshed_exp.status == "expired"
    assert refreshed_fut is not None and refreshed_fut.status == "awaiting_funds"
    assert refreshed_null_old is not None and refreshed_null_old.status == "expired"
    assert refreshed_null_fresh is not None and refreshed_null_fresh.status == "awaiting_funds"


async def test_retry_failed_webhook_deliveries_only_retries_failed_events(env: TestEnv) -> None:
    # No endpoint ID configured -> returns 0 with zero Due calls
    svc_unconfigured = ReconciliationService(due=env.due_client, settings=env.settings)
    assert await svc_unconfigured.retry_failed_webhook_deliveries() == 0

    env.patch_settings(due_webhook_endpoint_id="whk_123")
    with respx.mock(base_url=DUE_SANDBOX_URL, assert_all_called=True) as mock:
        mock.get("/v1/webhook_endpoints/whk_123/events").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {"id": "whe_ok", "status": "delivered", "responseStatus": 200},
                        {"id": "whe_fail_1", "status": "failed", "error": "Timeout"},
                        {"id": "whe_fail_2", "status": "delivered", "responseStatus": 500},
                    ]
                },
            )
        )
        mock.post("/v1/webhook_endpoints/whk_123/events/whe_fail_1/retry").mock(
            return_value=httpx.Response(200, json={"retried": True})
        )
        mock.post("/v1/webhook_endpoints/whk_123/events/whe_fail_2/retry").mock(
            return_value=httpx.Response(200, json={"retried": True})
        )
        svc = ReconciliationService(due=env.due_client, settings=env.settings)
        result = await svc.run_once()

    assert result == {"retried_webhooks": 2, "swept_transfers": 0}


async def test_reconciliation_retry_caps_and_retention_pruning(env: TestEnv) -> None:
    from app.db.auth_tokens import create_password_reset_token, create_refresh_token
    from app.db.webhooks import save_webhook_event

    user = await env.seed_profile(email="prune@example.com")
    now = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)

    # Seed already-processed webhook event locally so reconciliation skips retrying it
    await save_webhook_event(
        kind="transfer.status_changed",
        payload={"id": "whe_done"},
        provider_event_id="whe_done",
        processed=True,
    )
    env.patch_settings(due_webhook_endpoint_id="whk_cap")
    with respx.mock(base_url=DUE_SANDBOX_URL, assert_all_called=True) as mock:
        mock.get("/v1/webhook_endpoints/whk_cap/events").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {"id": "whe_done", "status": "failed"},
                        {"id": "whe_too_many", "status": "failed", "retryCount": 5},
                        {
                            "id": "whe_too_old",
                            "status": "failed",
                            "occurredAt": (now - timedelta(hours=30)).isoformat(),
                        },
                        {
                            "id": "whe_eligible",
                            "status": "failed",
                            "retryCount": 2,
                            "occurredAt": (now - timedelta(hours=1)).isoformat(),
                        },
                    ]
                },
            )
        )
        mock.post("/v1/webhook_endpoints/whk_cap/events/whe_eligible/retry").mock(
            return_value=httpx.Response(200, json={"retried": True})
        )
        svc = ReconciliationService(due=env.due_client, settings=env.settings)
        assert await svc.retry_failed_webhook_deliveries(now=now) == 1

    # Retention pruning removes old expired tokens and old processed webhook events
    await create_refresh_token(
        user_id=user.id,
        token_hash="old_refresh",
        family_id=user.id,
        expires_at=now - timedelta(days=10),
    )
    await create_password_reset_token(
        user_id=user.id,
        token_hash="old_reset",
        expires_at=now - timedelta(days=10),
    )
    pruned = await svc.prune_expired_records(now=now)
    assert pruned["pruned_auth_tokens"] == 2
