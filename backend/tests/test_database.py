from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.config import Config
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import command
from app.config import get_settings
from app.core.errors import ConflictError
from app.db.auth_tokens import (
    consume_password_reset_and_set_password,
    create_password_reset_token,
    create_refresh_token,
    get_refresh_token_by_hash,
    get_valid_password_reset_token_by_hash,
    revoke_refresh_family,
    revoke_refresh_token_by_hash,
    rotate_refresh_token,
)
from app.db.compliance import (
    get_user_rfi,
    get_user_submission,
    list_user_endorsements,
    list_user_open_submissions,
    list_user_rfis,
    save_endorsement,
    save_rfi,
    save_submission,
)
from app.db.models import (
    Base,
    ComplianceSubmission,
    Endorsement,
    PasswordResetToken,
    Profile,
    RefreshToken,
    Transfer,
    VirtualAccount,
    Wallet,
)
from app.db.profiles import (
    create_profile,
    get_due_account_ids_for_users,
    get_profile,
    get_profile_by_canonical_email,
    get_profile_by_due_account,
    list_profiles,
    update_profile,
)
from app.db.recipients import (
    deactivate_user_recipient,
    get_user_recipient,
    list_user_active_recipients,
    save_recipient,
)
from app.db.transfers import (
    get_user_transfer,
    get_user_transfer_by_external_id,
    is_transfer_limit_rejected,
    list_expired_awaiting_transfers,
    list_user_active_outbound_amounts_since,
    list_user_transfers,
    save_transfer,
)
from app.db.virtual_accounts import (
    get_active_virtual_account,
    get_user_virtual_account,
    get_va_wallet_sweep_info,
    list_user_virtual_accounts,
    save_virtual_account,
)
from app.db.wallets import (
    get_user_wallet,
    get_user_wallet_by_address,
    get_user_wallet_by_due_id,
    list_user_wallets,
    promote_wallet_primary,
    save_wallet,
)
from app.db.webhooks import (
    get_processed_webhook_event_ids,
    save_webhook_event,
)
from tests.conftest import DEFAULT_TEST_DATABASE_URL, TestEnv


async def test_profile_and_child_check_constraints_enforced(env: TestEnv) -> None:
    user = await env.seed_profile(email="checks@example.com")

    # profiles.status rejects "blocked"
    with pytest.raises(IntegrityError):
        async with env.session_factory() as session, session.begin():
            session.add(
                Profile(
                    email="b@example.com",
                    canonical_email="b@example.com",
                    status="blocked",
                )
            )

    # out-of-range app_fee_bps and unknown kyc_status rejected
    for kwargs in (
        {"app_fee_bps": 10001},
        {"kyc_status": "unknown_state"},
    ):
        with pytest.raises(IntegrityError):
            async with env.session_factory() as session, session.begin():
                session.add(
                    Profile(
                        email=f"{uuid4().hex}@example.com",
                        canonical_email=f"{uuid4().hex}@example.com",
                        **kwargs,
                    )
                )

    # duplicate canonical_email rejected
    with pytest.raises(IntegrityError):
        async with env.session_factory() as session, session.begin():
            session.add(Profile(email="Checks@example.com", canonical_email="checks@example.com"))

    # Endorsement, ComplianceSubmission, VirtualAccount, Transfer CHECK constraints
    with pytest.raises(IntegrityError):
        async with env.session_factory() as session, session.begin():
            session.add(Endorsement(user_id=user.id, code="usd_pr_bank_v1", status="bogus"))

    with pytest.raises(IntegrityError):
        async with env.session_factory() as session, session.begin():
            session.add(
                ComplianceSubmission(user_id=user.id, due_submission_id="sub_bad", status="bogus")
            )

    with pytest.raises(IntegrityError):
        async with env.session_factory() as session, session.begin():
            session.add(
                VirtualAccount(
                    user_id=user.id,
                    due_va_key="va_bad_status",
                    schema_in="bank_us",
                    currency_in="USD",
                    rail_out="base-sepolia",
                    currency_out="USDC",
                    status="bogus",
                )
            )

    with pytest.raises(IntegrityError):
        async with env.session_factory() as session, session.begin():
            session.add(
                Transfer(
                    user_id=user.id,
                    due_transfer_id="tf_neg",
                    direction="out",
                    amount=Decimal("-5"),
                    currency="USD",
                )
            )


async def test_wallet_constraints_primary_fk_and_cascade_delete(env: TestEnv) -> None:
    user = await env.seed_profile(email="wallet-idx@example.com")
    w1 = await env.seed_wallet(
        user.id, kind="external", address="0x" + "1" * 40, due_wallet_id="w1", is_primary=True
    )

    # Invalid wallet kind (removed due_vault) rejected by CHECK constraint
    with pytest.raises(IntegrityError):
        async with env.session_factory() as session, session.begin():
            session.add(
                Wallet(
                    user_id=user.id,
                    kind="due_vault",
                    address="0x" + "2" * 40,
                    due_wallet_id="w2",
                )
            )

    # Duplicate (user_id, address) rejected by unique constraint
    with pytest.raises(IntegrityError):
        async with env.session_factory() as session, session.begin():
            session.add(
                Wallet(
                    user_id=user.id,
                    kind="external",
                    address="0x" + "1" * 40,
                    due_wallet_id="w3",
                )
            )

    # Profile.primary_wallet_id points to w1
    prof = await get_profile(user.id)
    assert prof is not None and prof.primary_wallet_id == w1.id

    # FK cascade delete removes RefreshToken and Wallet rows (cleanly handles primary_wallet_id FK)
    now = datetime.now(UTC)
    await create_refresh_token(
        user_id=user.id,
        token_hash="h_cascade",
        family_id=uuid4(),
        expires_at=now + timedelta(days=1),
    )
    async with env.session_factory() as session, session.begin():
        profile = await session.get(Profile, user.id)
        assert profile is not None
        await session.delete(profile)

    async with env.session_factory() as session:
        assert (await session.scalars(select(Wallet))).all() == []
        assert (await session.scalars(select(RefreshToken))).all() == []


async def test_alembic_upgrade_downgrade_matches_orm_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import os

    db_url = os.environ.get("TEST_DATABASE_URL", DEFAULT_TEST_DATABASE_URL)
    monkeypatch.setenv("DATABASE_URL", db_url)
    get_settings.cache_clear()

    backend_root = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend_root / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_root / "alembic"))

    try:
        engine = create_async_engine(db_url)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
                await conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
        finally:
            await engine.dispose()

        await asyncio.to_thread(command.upgrade, cfg, "head")
        engine = create_async_engine(db_url)
        try:
            async with engine.connect() as conn:
                migrated_tables = await conn.run_sync(
                    lambda sync_c: set(inspect(sync_c).get_table_names())
                )
            assert Base.metadata.tables.keys() <= migrated_tables
        finally:
            await engine.dispose()

        await asyncio.to_thread(command.downgrade, cfg, "base")
        engine = create_async_engine(db_url)
        try:
            async with engine.connect() as conn:
                remaining = await conn.run_sync(
                    lambda sync_c: set(inspect(sync_c).get_table_names())
                )
            assert not (Base.metadata.tables.keys() & remaining)
        finally:
            await engine.dispose()

        await asyncio.to_thread(command.upgrade, cfg, "head")
    finally:
        get_settings.cache_clear()


async def test_profiles_repository_crud_search_and_pagination(env: TestEnv) -> None:
    alice = await create_profile(
        email="Alice@Freight.io",
        canonical_email="alice@freight.io",
        password_hash="hash_a",
        full_name="Alice Freight",
    )
    bob = await create_profile(
        email="bob@logistics.io",
        canonical_email="bob@logistics.io",
        password_hash=None,
        must_reset_password=True,
        full_name="Bob Logistics",
    )

    assert (await get_profile(alice.id)) is not None
    assert (await get_profile_by_canonical_email("bob@logistics.io")) is not None
    assert len(await list_profiles()) == 2
    assert [p.id for p in await list_profiles(search="logistics")] == [bob.id]
    assert len(await list_profiles(limit=1, offset=0)) == 1

    updated = await update_profile(alice.id, due_account_id="acct_alice", app_fee_bps=100)
    assert updated is not None
    assert updated.due_account_id == "acct_alice"
    assert updated.app_fee_bps == 100

    with pytest.raises(ValueError, match="Unknown"):
        await update_profile(alice.id, nonexistent_col="x")


async def test_auth_tokens_repository_rotation_and_password_reset(env: TestEnv) -> None:
    user = await env.seed_profile(
        email="migrated@example.com", password=None, must_reset_password=True
    )
    family_id = uuid4()
    now = datetime.now(UTC)

    tok1 = await create_refresh_token(
        user_id=user.id,
        token_hash="hash_1",
        family_id=family_id,
        expires_at=now + timedelta(days=7),
    )
    tok2 = await rotate_refresh_token(
        tok1.id,
        user_id=user.id,
        family_id=family_id,
        new_token_hash="hash_2",
        expires_at=now + timedelta(days=7),
    )
    assert (await get_refresh_token_by_hash("hash_1")).revoked_at is not None  # type: ignore[union-attr]
    assert tok2.revoked_at is None

    # Re-rotating already-revoked token raises ValueError
    with pytest.raises(ValueError, match="refresh_token_already_revoked"):
        await rotate_refresh_token(
            tok1.id,
            user_id=user.id,
            family_id=family_id,
            new_token_hash="hash_3",
            expires_at=now + timedelta(days=7),
        )

    assert await revoke_refresh_family(family_id) == 1
    assert await revoke_refresh_token_by_hash("hash_2") is False

    # Password reset consumes token atomically, clears must_reset_password, revokes active tokens
    await create_refresh_token(
        user_id=user.id,
        token_hash="hash_active",
        family_id=uuid4(),
        expires_at=now + timedelta(days=7),
    )
    await create_password_reset_token(
        user_id=user.id,
        token_hash="reset_hash_1",
        expires_at=now + timedelta(minutes=30),
    )
    assert await get_valid_password_reset_token_by_hash("reset_hash_1") is not None

    profile = await consume_password_reset_and_set_password(
        "reset_hash_1", new_password_hash="new_argon2_hash"
    )
    assert profile is not None
    assert profile.password_hash == "new_argon2_hash"
    assert profile.must_reset_password is False
    assert (await get_refresh_token_by_hash("hash_active")).revoked_at is not None  # type: ignore[union-attr]
    assert (
        await consume_password_reset_and_set_password("reset_hash_1", new_password_hash="x") is None
    )


async def test_wallets_compliance_va_recipients_and_transfers_repositories(env: TestEnv) -> None:
    user = await env.seed_profile(email="repos@example.com")

    # Atomic wallet save & primary promotion
    w1 = await save_wallet(
        user_id=user.id,
        kind="external",
        due_wallet_id="wlt_1",
        address="0x" + "1" * 40,
        make_primary=True,
    )
    w2 = await save_wallet(
        user_id=user.id,
        kind="external",
        due_wallet_id="wlt_2",
        address="0x" + "2" * 40,
        make_primary=True,
    )
    prof = await get_profile(user.id)
    assert prof is not None and prof.primary_wallet_id == w2.id
    assert (await get_user_wallet(user.id, w1.id)) is not None
    promoted = await promote_wallet_primary(user.id, w1.id)
    assert promoted is not None and promoted.id == w1.id
    prof = await get_profile(user.id)
    assert prof is not None and prof.primary_wallet_id == w1.id
    assert await promote_wallet_primary(user.id, uuid4()) is None
    assert (await get_user_wallet_by_address(user.id, w2.address)) is not None
    assert (await get_user_wallet_by_due_id(user.id, "wlt_2")) is not None
    assert len(await list_user_wallets(user.id)) == 2

    # Compliance upserts preserve due_rfi_id
    await save_submission(
        user_id=user.id, due_submission_id="sub_1", status="open", due_rfi_id="rfi_1"
    )
    sub = await save_submission(user_id=user.id, due_submission_id="sub_1", status="processing")
    assert sub.due_rfi_id == "rfi_1"
    assert await get_user_submission(user.id, "sub_1") is not None
    assert await list_user_open_submissions(user.id) == []

    await save_rfi(user_id=user.id, due_rfi_id="rfi_1", kind="due_diligence", status="requested")
    assert await get_user_rfi(user.id, "rfi_1") is not None
    assert len(await list_user_rfis(user.id)) == 1

    await save_endorsement(user_id=user.id, code="usd_pr_bank_v1", status="approved")
    assert len(await list_user_endorsements(user.id, codes=["usd_pr_bank_v1"])) == 1

    # Virtual account upsert preserves wallet_id
    va = await save_virtual_account(
        user_id=user.id,
        wallet_id=w1.id,
        due_va_key="va_k1",
        schema_in="bank_us",
        currency_in="USD",
        rail_out="base-sepolia",
        currency_out="USDC",
        status="pending",
    )
    va_upd = await save_virtual_account(
        user_id=user.id,
        due_va_id="va_due_k1",
        due_va_key="va_k1",
        schema_in="bank_us",
        currency_in="USD",
        rail_out="base-sepolia",
        currency_out="USDC",
        status="active",
    )
    assert va_upd.wallet_id == w1.id
    assert await get_va_wallet_sweep_info(user.id, "va_due_k1") == (w1.id, "external")
    assert await get_user_virtual_account(user.id, va.id) is not None
    assert (
        await get_active_virtual_account(
            user.id,
            wallet_id=w1.id,
            schema_in="bank_us",
            currency_in="USD",
            rail_out="base-sepolia",
            currency_out="USDC",
        )
        is not None
    )
    assert len(await list_user_virtual_accounts(user.id)) == 1

    # Recipients upsert & deactivate
    rcp = await save_recipient(
        user_id=user.id,
        due_recipient_id="rcp_1",
        label="Euro Partner",
        schema="bank_sepa",
        is_external=True,
        is_active=True,
        details={"schema": "bank_sepa", "IBAN": "DE89370400440532013000"},
    )
    assert len(await list_user_active_recipients(user.id)) == 1
    assert await get_user_recipient(user.id, rcp.id, active_only=True) is not None
    assert (await deactivate_user_recipient(user.id, rcp.id)) is not None
    assert await list_user_active_recipients(user.id) == []

    # Transfers upsert preserves metadata & exclude_transfer_id works
    tf = await save_transfer(
        user_id=user.id,
        due_transfer_id="tf_1",
        direction="out",
        amount=Decimal("250"),
        currency="USDC",
        status="awaiting_funds",
        fee=Decimal("1"),
        app_fee=Decimal("2"),
        wallet_id=w1.id,
        recipient_id=rcp.id,
        external_id="ext_1",
        usd_equivalent=Decimal("250"),
        category="external_sweep",
    )
    tf_upd = await save_transfer(
        user_id=user.id,
        due_transfer_id="tf_1",
        direction="out",
        amount=Decimal("250"),
        currency="USDC",
        status="settled",
        fee=Decimal("1"),
        app_fee=Decimal("2"),
    )
    assert tf_upd.category == "external_sweep"
    assert tf_upd.usd_equivalent == Decimal("250")
    assert await get_user_transfer(user.id, tf.id) is not None
    assert await get_user_transfer_by_external_id(user.id, "ext_1") is not None
    assert len(await list_user_transfers(user.id)) == 1

    since = datetime.now(UTC) - timedelta(hours=1)
    assert (
        len(
            await list_user_active_outbound_amounts_since(
                user.id, since, excluded_statuses=frozenset({"limit_rejected"})
            )
        )
        == 1
    )
    assert (
        await list_user_active_outbound_amounts_since(
            user.id,
            since,
            excluded_statuses=frozenset({"limit_rejected"}),
            exclude_transfer_id=tf.id,
        )
        == []
    )

    # is_transfer_limit_rejected checks only the targeted Due transfer ID
    await save_transfer(
        user_id=user.id,
        due_transfer_id="tf_limit_rej",
        direction="out",
        amount=Decimal("500"),
        currency="USDC",
        status="limit_rejected",
        fee=Decimal("0"),
        app_fee=Decimal("0"),
    )
    assert await is_transfer_limit_rejected(user.id, "tf_limit_rej") is True
    assert await is_transfer_limit_rejected(user.id, "tf_1") is False

    # DB integrity conflict translates to ConflictError("db_conflict")
    with pytest.raises(ConflictError) as conflict:
        await create_profile(
            email="REPOS@example.com", canonical_email="repos@example.com", password_hash="x"
        )
    assert conflict.value.status_code == 409
    assert conflict.value.code == "db_conflict"
    async with env.session_factory() as session:
        assert (await session.scalars(select(PasswordResetToken))).all() is not None


async def test_webhook_events_newer_wins_and_expired_transfers_queries(env: TestEnv) -> None:
    user = await env.seed_profile(email="wh-db@example.com", due_account_id="acct_wh_db")
    assert (await get_profile_by_due_account("acct_wh_db")) is not None
    assert (await get_profile_by_due_account("acct_missing")) is None

    t1 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    t2 = t1 + timedelta(minutes=5)

    # WebhookEvent upsert on retry
    ev1 = await save_webhook_event(
        kind="transfer.status_changed",
        payload={"id": "whe_1"},
        provider_event_id="whe_1",
        occurred_at=t1,
        attempted_at=t1,
        processed=False,
        processing_error="temporary error",
    )
    assert ev1.processed is False
    ev2 = await save_webhook_event(
        kind="transfer.status_changed",
        payload={"id": "whe_1"},
        provider_event_id="whe_1",
        occurred_at=t1,
        attempted_at=t2,
        processed=True,
        processing_error=None,
    )
    assert ev2.id == ev1.id
    fetched = await env.get_webhook_event("whe_1")
    assert fetched is not None and fetched.processed is True and fetched.processing_error is None
    assert await get_processed_webhook_event_ids(["whe_1", "whe_missing"]) == {"whe_1"}
    assert await get_due_account_ids_for_users([user.id]) == {user.id: "acct_wh_db"}

    # Newer-wins guard across synced entities
    await save_transfer(
        user_id=user.id,
        due_transfer_id="tf_nw",
        direction="out",
        amount=Decimal("50"),
        currency="USDC",
        status="completed",
        fee=Decimal("0"),
        app_fee=Decimal("0"),
        source_updated_at=t2,
    )
    stale_tf = await save_transfer(
        user_id=user.id,
        due_transfer_id="tf_nw",
        direction="out",
        amount=Decimal("50"),
        currency="USDC",
        status="awaiting_funds",
        fee=Decimal("0"),
        app_fee=Decimal("0"),
        source_updated_at=t1,
    )
    assert stale_tf.status == "completed"

    await save_virtual_account(
        user_id=user.id,
        due_va_key="va_nw",
        schema_in="bank_us",
        currency_in="USD",
        rail_out="base-sepolia",
        currency_out="USDC",
        status="active",
        source_updated_at=t2,
    )
    stale_va = await save_virtual_account(
        user_id=user.id,
        due_va_key="va_nw",
        schema_in="bank_us",
        currency_in="USD",
        rail_out="base-sepolia",
        currency_out="USDC",
        status="pending",
        source_updated_at=t1,
    )
    assert stale_va.status == "active"

    await save_endorsement(
        user_id=user.id, code="usd_pr_bank_v1", status="approved", source_updated_at=t2
    )
    stale_end = await save_endorsement(
        user_id=user.id, code="usd_pr_bank_v1", status="requested", source_updated_at=t1
    )
    assert stale_end.status == "approved"

    # list_expired_awaiting_transfers returns only awaiting_funds past expires_at
    now = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)
    await save_transfer(
        user_id=user.id,
        due_transfer_id="tf_expired",
        direction="out",
        amount=Decimal("10"),
        currency="USDC",
        status="awaiting_funds",
        fee=Decimal("0"),
        app_fee=Decimal("0"),
        expires_at=now - timedelta(minutes=1),
    )
    await save_transfer(
        user_id=user.id,
        due_transfer_id="tf_future",
        direction="out",
        amount=Decimal("10"),
        currency="USDC",
        status="awaiting_funds",
        fee=Decimal("0"),
        app_fee=Decimal("0"),
        expires_at=now + timedelta(minutes=10),
    )
    expired = await list_expired_awaiting_transfers(now)
    assert [row.due_transfer_id for row in expired] == ["tf_expired"]


async def test_upsert_ownership_conflict_and_webhook_processed_guard(env: TestEnv) -> None:
    u1 = await env.seed_profile(email="owner1@example.com", due_account_id="acct_o1")
    u2 = await env.seed_profile(email="owner2@example.com", due_account_id="acct_o2")

    await save_transfer(
        user_id=u1.id,
        due_transfer_id="tf_owned_1",
        direction="out",
        amount=Decimal("10"),
        currency="USDC",
        status="completed",
        fee=Decimal("0"),
        app_fee=Decimal("0"),
    )
    with pytest.raises(ConflictError) as exc_tf:
        await save_transfer(
            user_id=u2.id,
            due_transfer_id="tf_owned_1",
            direction="out",
            amount=Decimal("10"),
            currency="USDC",
            status="completed",
            fee=Decimal("0"),
            app_fee=Decimal("0"),
        )
    assert exc_tf.value.code == "transfer_ownership_conflict"

    await save_virtual_account(
        user_id=u1.id,
        due_va_key="va_owned_1",
        schema_in="bank_us",
        currency_in="USD",
        rail_out="base-sepolia",
        currency_out="USDC",
        status="active",
    )
    with pytest.raises(ConflictError) as exc_va:
        await save_virtual_account(
            user_id=u2.id,
            due_va_key="va_owned_1",
            schema_in="bank_us",
            currency_in="USD",
            rail_out="base-sepolia",
            currency_out="USDC",
            status="active",
        )
    assert exc_va.value.code == "virtual_account_ownership_conflict"

    await save_recipient(
        user_id=u1.id,
        due_recipient_id="rcp_owned_1",
        label="U1",
        schema="bank_sepa",
        is_external=True,
        is_active=True,
        details={},
    )
    with pytest.raises(ConflictError) as exc_rcp:
        await save_recipient(
            user_id=u2.id,
            due_recipient_id="rcp_owned_1",
            label="U2",
            schema="bank_sepa",
            is_external=True,
            is_active=True,
            details={},
        )
    assert exc_rcp.value.code == "recipient_ownership_conflict"

    await save_submission(user_id=u1.id, due_submission_id="sub_owned_1", status="open")
    with pytest.raises(ConflictError) as exc_sub:
        await save_submission(user_id=u2.id, due_submission_id="sub_owned_1", status="processing")
    assert exc_sub.value.code == "submission_ownership_conflict"

    await save_rfi(
        user_id=u1.id, due_rfi_id="rfi_owned_1", kind="due_diligence", status="requested"
    )
    with pytest.raises(ConflictError) as exc_rfi:
        await save_rfi(
            user_id=u2.id, due_rfi_id="rfi_owned_1", kind="due_diligence", status="requested"
        )
    assert exc_rfi.value.code == "rfi_ownership_conflict"

    # Once a webhook event is processed=True, a late failure cannot revert it to processed=False
    await save_webhook_event(
        kind="bp.kyc.status_changed",
        payload={"id": "whe_done_1"},
        provider_event_id="whe_done_1",
        processed=True,
    )
    kept = await save_webhook_event(
        kind="bp.kyc.status_changed",
        payload={"id": "whe_done_1"},
        provider_event_id="whe_done_1",
        processed=False,
        processing_error="late timeout",
    )
    assert kept.processed is True
    assert kept.processing_error is None
