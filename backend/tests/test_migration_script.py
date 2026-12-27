from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Integer,
    MetaData,
    Numeric,
    Table,
    Text,
    Uuid,
    select,
)
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.db.models import Base, Profile, Transfer, Wallet
from scripts.migrate_from_supabase import _to_async_url, migrate_database


async def _create_legacy_supabase_source(engine: AsyncEngine) -> dict[str, object]:
    """Build a legacy Supabase-shaped source database (profiles has no auth columns)."""
    meta = MetaData()
    profiles = Table(
        "profiles",
        meta,
        Column("id", Uuid(as_uuid=True), primary_key=True),
        Column("email", Text, nullable=False),
        Column("full_name", Text, nullable=False),
        Column("account_type", Text),
        Column("country", Text),
        Column("category", Text),
        Column("due_account_id", Text),
        Column("kyc_status", Text, nullable=False),
        Column("tos_status", Text, nullable=False),
        Column("tos_token", Text),
        Column("tos_link", Text),
        Column("tos_accepted_at", DateTime(timezone=True)),
        Column("status", Text, nullable=False),
        Column("app_fee_bps", Integer),
        Column("app_fee_amount", Numeric(18, 6)),
        Column("created_at", DateTime(timezone=True), nullable=False),
        Column("updated_at", DateTime(timezone=True), nullable=False),
    )
    wallets = Table(
        "wallets",
        meta,
        Column("id", Uuid(as_uuid=True), primary_key=True),
        Column("user_id", Uuid(as_uuid=True), nullable=False),
        Column("kind", Text, nullable=False),
        Column("due_wallet_id", Text),
        Column("due_vault_key_id", Text),
        Column("address", Text, nullable=False),
        Column("network_family", Text, nullable=False),
        Column("is_primary", Boolean, nullable=False),
        Column("created_at", DateTime(timezone=True), nullable=False),
        Column("updated_at", DateTime(timezone=True), nullable=False),
    )
    endorsements = Table(
        "endorsements",
        meta,
        Column("id", Integer, primary_key=True),
        Column("user_id", Uuid(as_uuid=True), nullable=False),
        Column("code", Text, nullable=False),
        Column("status", Text, nullable=False),
        Column("created_at", DateTime(timezone=True), nullable=False),
        Column("updated_at", DateTime(timezone=True), nullable=False),
    )
    rfis = Table(
        "information_requests",
        meta,
        Column("id", Integer, primary_key=True),
        Column("user_id", Uuid(as_uuid=True), nullable=False),
        Column("due_rfi_id", Text, nullable=False),
        Column("kind", Text, nullable=False),
        Column("preset_code", Text),
        Column("subject_kind", Text),
        Column("subject_id", Text),
        Column("active_submission_id", Text),
        Column("attempt_count", Integer, nullable=False),
        Column("status", Text, nullable=False),
        Column("created_at", DateTime(timezone=True), nullable=False),
        Column("updated_at", DateTime(timezone=True), nullable=False),
    )
    subs = Table(
        "compliance_submissions",
        meta,
        Column("id", Integer, primary_key=True),
        Column("user_id", Uuid(as_uuid=True), nullable=False),
        Column("due_submission_id", Text, nullable=False),
        Column("due_rfi_id", Text),
        Column("preset_code", Text),
        Column("subject_kind", Text),
        Column("is_video_id", Boolean, nullable=False),
        Column("status", Text, nullable=False),
        Column("created_at", DateTime(timezone=True), nullable=False),
        Column("updated_at", DateTime(timezone=True), nullable=False),
    )
    vas = Table(
        "virtual_accounts",
        meta,
        Column("id", Uuid(as_uuid=True), primary_key=True),
        Column("user_id", Uuid(as_uuid=True), nullable=False),
        Column("wallet_id", Uuid(as_uuid=True)),
        Column("due_va_id", Text),
        Column("due_va_key", Text, nullable=False),
        Column("schema_in", Text, nullable=False),
        Column("currency_in", Text, nullable=False),
        Column("rail_out", Text, nullable=False),
        Column("currency_out", Text, nullable=False),
        Column("reference", Text),
        Column("routing_number", Text),
        Column("account_number", Text),
        Column("iban", Text),
        Column("bank_name", Text),
        Column("beneficiary_name", Text),
        Column("details", JSON),
        Column("is_named", Boolean, nullable=False),
        Column("status", Text, nullable=False),
        Column("created_at", DateTime(timezone=True), nullable=False),
        Column("updated_at", DateTime(timezone=True), nullable=False),
    )
    rcps = Table(
        "recipients",
        meta,
        Column("id", Uuid(as_uuid=True), primary_key=True),
        Column("user_id", Uuid(as_uuid=True), nullable=False),
        Column("due_recipient_id", Text, nullable=False),
        Column("label", Text, nullable=False),
        Column("schema", Text, nullable=False),
        Column("is_external", Boolean, nullable=False),
        Column("is_active", Boolean, nullable=False),
        Column("details", JSON, nullable=False),
        Column("created_at", DateTime(timezone=True), nullable=False),
        Column("updated_at", DateTime(timezone=True), nullable=False),
    )
    transfers = Table(
        "transfers",
        meta,
        Column("id", Uuid(as_uuid=True), primary_key=True),
        Column("user_id", Uuid(as_uuid=True), nullable=False),
        Column("wallet_id", Uuid(as_uuid=True)),
        Column("recipient_id", Uuid(as_uuid=True)),
        Column("due_transfer_id", Text, nullable=False),
        Column("external_id", Text),
        Column("direction", Text, nullable=False),
        Column("amount", Numeric(36, 18), nullable=False),
        Column("currency", Text, nullable=False),
        Column("source_currency", Text),
        Column("destination_currency", Text),
        Column("rail", Text),
        Column("status", Text, nullable=False),
        Column("fx_rate", Numeric(24, 10)),
        Column("fee", Numeric(36, 18), nullable=False),
        Column("app_fee", Numeric(36, 18), nullable=False),
        Column("usd_equivalent", Numeric(36, 18)),
        Column("description", Text, nullable=False),
        Column("counterparty", Text, nullable=False),
        Column("category", Text, nullable=False),
        Column("expires_at", DateTime(timezone=True)),
        Column("created_at", DateTime(timezone=True), nullable=False),
        Column("updated_at", DateTime(timezone=True), nullable=False),
    )

    uid, wid, vaid, rid, tid = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
    now = datetime.now(UTC)
    async with engine.begin() as conn:
        await conn.run_sync(meta.create_all)
        await conn.execute(
            profiles.insert().values(
                id=uid,
                email="Jane.Doe+ship@googlemail.com",
                full_name="Jane Doe",
                account_type="individual",
                country="US",
                category="employed",
                due_account_id="acct_legacy_1",
                kyc_status="approved",
                tos_status="accepted",
                status="active",
                app_fee_bps=None,
                app_fee_amount=None,
                created_at=now,
                updated_at=now,
            )
        )
        await conn.execute(
            wallets.insert().values(
                id=wid,
                user_id=uid,
                kind="due_vault",
                due_wallet_id="wlt_legacy_1",
                due_vault_key_id="key_legacy_1",
                address="0x" + "1" * 40,
                network_family="evm",
                is_primary=True,
                created_at=now,
                updated_at=now,
            )
        )
        await conn.execute(
            endorsements.insert().values(
                id=10,
                user_id=uid,
                code="usd_pr_bank_v1",
                status="approved",
                created_at=now,
                updated_at=now,
            )
        )
        await conn.execute(
            rfis.insert().values(
                id=20,
                user_id=uid,
                due_rfi_id="ir_1",
                kind="due_diligence",
                attempt_count=1,
                status="requested",
                created_at=now,
                updated_at=now,
            )
        )
        await conn.execute(
            subs.insert().values(
                id=30,
                user_id=uid,
                due_submission_id="sub_1",
                due_rfi_id="ir_1",
                is_video_id=False,
                status="open",
                created_at=now,
                updated_at=now,
            )
        )
        await conn.execute(
            vas.insert().values(
                id=vaid,
                user_id=uid,
                wallet_id=wid,
                due_va_id="va_1",
                due_va_key="k_1",
                schema_in="bank_us",
                currency_in="USD",
                rail_out="bnb",
                currency_out="USDT",
                is_named=True,
                status="active",
                created_at=now,
                updated_at=now,
            )
        )
        await conn.execute(
            rcps.insert().values(
                id=rid,
                user_id=uid,
                due_recipient_id="rcp_1",
                label="US Vendor",
                schema="bank_us",
                is_external=True,
                is_active=True,
                details={"schema": "bank_us"},
                created_at=now,
                updated_at=now,
            )
        )
        await conn.execute(
            transfers.insert().values(
                id=tid,
                user_id=uid,
                wallet_id=wid,
                recipient_id=rid,
                due_transfer_id="tf_1",
                external_id="ext_1",
                direction="out",
                amount=Decimal("125.50"),
                currency="USDT",
                status="settled",
                fee=Decimal("1.00"),
                app_fee=Decimal("2.50"),
                usd_equivalent=Decimal("125.50"),
                description="Invoice",
                counterparty="US Vendor",
                category="",
                created_at=now,
                updated_at=now,
            )
        )
    return {"user_id": uid, "wallet_id": wid, "transfer_id": tid}


async def test_migrate_dry_run_live_copy_and_idempotency(tmp_path: Path) -> None:
    src_url = f"sqlite+aiosqlite:///{(tmp_path / 'src.db').as_posix()}"
    dst_url = f"sqlite+aiosqlite:///{(tmp_path / 'dst.db').as_posix()}"

    src_engine = create_async_engine(src_url)
    dst_engine = create_async_engine(dst_url)
    try:
        ids = await _create_legacy_supabase_source(src_engine)
        async with dst_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        # 1. Dry-run reports all 8 tables and writes nothing
        dry_counts = await migrate_database(
            src_url, dst_url, dry_run=True, engine_factory=create_async_engine
        )
        assert all(count == 1 for count in dry_counts.values())
        async with dst_engine.connect() as conn:
            assert (await conn.execute(select(Profile))).all() == []

        # 2. Live migration copies all 8 tables with forced password reset & canonical email
        live_counts = await migrate_database(
            src_url, dst_url, dry_run=False, engine_factory=create_async_engine
        )
        assert live_counts == dry_counts

        async with dst_engine.begin() as conn:
            prof = (await conn.execute(select(Profile).where(Profile.id == ids["user_id"]))).one()
            assert prof.canonical_email == "janedoe@gmail.com"
            assert prof.password_hash is None
            assert prof.must_reset_password is True
            assert prof.app_fee_bps == 250
            assert prof.app_fee_amount == Decimal("0")

            tf = (
                await conn.execute(select(Transfer).where(Transfer.id == ids["transfer_id"]))
            ).one()
            assert tf.amount == Decimal("125.50")

            # Simulate user completing password reset
            await conn.execute(
                Profile.__table__.update()
                .where(Profile.id == ids["user_id"])
                .values(password_hash="argon2_reset_hash", must_reset_password=False)
            )

        # 3. Re-running migration is idempotent and NEVER overwrites reset password!
        await migrate_database(src_url, dst_url, dry_run=False, engine_factory=create_async_engine)
        async with dst_engine.connect() as conn:
            prof_after = (
                await conn.execute(select(Profile).where(Profile.id == ids["user_id"]))
            ).one()
            assert prof_after.password_hash == "argon2_reset_hash"
            assert prof_after.must_reset_password is False
            assert len((await conn.execute(select(Wallet))).all()) == 1
    finally:
        await src_engine.dispose()
        await dst_engine.dispose()


def test_to_async_url_normalizes_schemes_and_sslmode() -> None:
    assert (
        _to_async_url("postgresql://u:p@host:5432/db?sslmode=require")
        == "postgresql+asyncpg://u:p@host:5432/db?ssl=require"
    )
    assert (
        _to_async_url("postgres://u:p@host:5432/db?sslmode=verify-full&application_name=fandl")
        == "postgresql+asyncpg://u:p@host:5432/db?ssl=verify-full&application_name=fandl"
    )
    assert (
        _to_async_url("postgresql+asyncpg://u:p@host:5432/db?ssl=require&sslmode=prefer")
        == "postgresql+asyncpg://u:p@host:5432/db?ssl=require"
    )
    assert _to_async_url("sqlite+aiosqlite:///:memory:") == "sqlite+aiosqlite:///:memory:"
    with pytest.raises(ValueError):
        _to_async_url("")
