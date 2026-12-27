from __future__ import annotations

import json
import pathlib
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import (
    Base,
    ComplianceSubmission,
    Endorsement,
    InformationRequest,
    Profile,
    Recipient,
    Transfer,
    VirtualAccount,
    Wallet,
)
from app.db.session import create_engine_from_url
from scripts.migrate_from_supabase import _to_async_url, migrate_database

_SUPABASE_DDL = (
    """
    CREATE TABLE profiles (
        id TEXT PRIMARY KEY,
        email TEXT NOT NULL,
        full_name TEXT NOT NULL DEFAULT '',
        account_type TEXT,
        country TEXT,
        category TEXT,
        due_account_id TEXT UNIQUE,
        kyc_status TEXT NOT NULL DEFAULT 'not_started',
        tos_status TEXT NOT NULL DEFAULT 'pending',
        tos_token TEXT,
        tos_link TEXT,
        tos_accepted_at TEXT,
        status TEXT NOT NULL DEFAULT 'active',
        app_fee_bps INTEGER,
        app_fee_amount NUMERIC,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE wallets (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        kind TEXT NOT NULL,
        due_wallet_id TEXT UNIQUE,
        due_vault_key_id TEXT UNIQUE,
        address TEXT NOT NULL,
        network_family TEXT NOT NULL DEFAULT 'evm',
        is_primary INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE endorsements (
        id INTEGER PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        code TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'requested',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE information_requests (
        id INTEGER PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        due_rfi_id TEXT NOT NULL UNIQUE,
        kind TEXT NOT NULL,
        preset_code TEXT,
        subject_kind TEXT,
        subject_id TEXT,
        active_submission_id TEXT,
        attempt_count INTEGER NOT NULL DEFAULT 1,
        status TEXT NOT NULL DEFAULT 'requested',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE compliance_submissions (
        id INTEGER PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        due_submission_id TEXT NOT NULL UNIQUE,
        due_rfi_id TEXT,
        preset_code TEXT,
        subject_kind TEXT,
        is_video_id INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'open',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE virtual_accounts (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        wallet_id TEXT REFERENCES wallets(id) ON DELETE SET NULL,
        due_va_id TEXT UNIQUE,
        due_va_key TEXT NOT NULL UNIQUE,
        schema_in TEXT NOT NULL,
        currency_in TEXT NOT NULL,
        rail_out TEXT NOT NULL,
        currency_out TEXT NOT NULL,
        reference TEXT,
        routing_number TEXT,
        account_number TEXT,
        iban TEXT,
        bank_name TEXT,
        beneficiary_name TEXT,
        details TEXT,
        is_named INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'pending',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE recipients (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        due_recipient_id TEXT NOT NULL UNIQUE,
        label TEXT NOT NULL DEFAULT '',
        schema TEXT NOT NULL DEFAULT '',
        is_external INTEGER NOT NULL DEFAULT 1,
        is_active INTEGER NOT NULL DEFAULT 1,
        details TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE transfers (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
        wallet_id TEXT REFERENCES wallets(id) ON DELETE SET NULL,
        recipient_id TEXT REFERENCES recipients(id) ON DELETE SET NULL,
        due_transfer_id TEXT NOT NULL UNIQUE,
        external_id TEXT,
        direction TEXT NOT NULL,
        amount NUMERIC NOT NULL DEFAULT 0,
        currency TEXT NOT NULL,
        source_currency TEXT,
        destination_currency TEXT,
        rail TEXT,
        status TEXT NOT NULL DEFAULT 'awaiting_funds',
        fx_rate NUMERIC,
        fee NUMERIC NOT NULL DEFAULT 0,
        app_fee NUMERIC NOT NULL DEFAULT 0,
        usd_equivalent NUMERIC,
        description TEXT NOT NULL DEFAULT '',
        counterparty TEXT NOT NULL DEFAULT '',
        category TEXT NOT NULL DEFAULT '',
        expires_at TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
)

_ALL_TARGET_MODELS = (
    Profile,
    Wallet,
    Endorsement,
    InformationRequest,
    ComplianceSubmission,
    VirtualAccount,
    Recipient,
    Transfer,
)


def _sqlite_url(path: pathlib.Path) -> str:
    return f"sqlite+aiosqlite:///{path.as_posix()}"


async def _init_target_db(target_url: str) -> None:
    engine = create_engine_from_url(target_url)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    finally:
        await engine.dispose()


async def _seed_supabase_source(source_url: str) -> dict[str, Any]:
    now = datetime(2026, 6, 15, 12, 0, 0, tzinfo=UTC).isoformat()
    ids: dict[str, Any] = {
        "user1_id": uuid4(),
        "user2_id": uuid4(),
        "wallet_id": uuid4(),
        "endorsement_id": 42,
        "rfi_id": 107,
        "submission_id": 209,
        "va_id": uuid4(),
        "recipient_id": uuid4(),
        "transfer_id": uuid4(),
    }

    engine = create_engine_from_url(source_url)
    try:
        async with engine.begin() as conn:
            for ddl in _SUPABASE_DDL:
                await conn.execute(text(ddl))

            await conn.execute(
                text(
                    """
                    INSERT INTO profiles (
                        id, email, full_name, account_type, country, category,
                        due_account_id, kyc_status, tos_status, tos_token, tos_link,
                        tos_accepted_at, status, app_fee_bps, app_fee_amount,
                        created_at, updated_at
                    ) VALUES (
                        :id, :email, :full_name, :account_type, :country, :category,
                        :due_account_id, :kyc_status, :tos_status, :tos_token, :tos_link,
                        :tos_accepted_at, :status, :app_fee_bps, :app_fee_amount,
                        :created_at, :updated_at
                    )
                    """
                ),
                [
                    {
                        "id": str(ids["user1_id"]),
                        "email": "Jane.Doe+ship@googlemail.com",
                        "full_name": "Jane Doe",
                        "account_type": "individual",
                        "country": "US",
                        "category": "employed",
                        "due_account_id": "acc_jane_001",
                        "kyc_status": "approved",
                        "tos_status": "accepted",
                        "tos_token": "tok_123",
                        "tos_link": "https://app.due.network/tos/123",
                        "tos_accepted_at": now,
                        "status": "active",
                        "app_fee_bps": 175,
                        "app_fee_amount": "1.250000",
                        "created_at": now,
                        "updated_at": now,
                    },
                    {
                        "id": str(ids["user2_id"]),
                        "email": "ops@freight.io",
                        "full_name": "Freight Ops",
                        "account_type": "business",
                        "country": "GB",
                        "category": "logistics",
                        "due_account_id": None,
                        "kyc_status": "not_started",
                        "tos_status": "pending",
                        "tos_token": None,
                        "tos_link": None,
                        "tos_accepted_at": None,
                        "status": "active",
                        "app_fee_bps": None,
                        "app_fee_amount": None,
                        "created_at": now,
                        "updated_at": now,
                    },
                ],
            )

            await conn.execute(
                text(
                    """
                    INSERT INTO wallets (
                        id, user_id, kind, due_wallet_id, due_vault_key_id,
                        address, network_family, is_primary, created_at, updated_at
                    ) VALUES (
                        :id, :user_id, :kind, :due_wallet_id, :due_vault_key_id,
                        :address, :network_family, :is_primary, :created_at, :updated_at
                    )
                    """
                ),
                {
                    "id": str(ids["wallet_id"]),
                    "user_id": str(ids["user1_id"]),
                    "kind": "due_vault",
                    "due_wallet_id": "wal_001",
                    "due_vault_key_id": "vk_001",
                    "address": "0x1111111111111111111111111111111111111111",
                    "network_family": "evm",
                    "is_primary": 1,
                    "created_at": now,
                    "updated_at": now,
                },
            )

            await conn.execute(
                text(
                    """
                    INSERT INTO endorsements (id, user_id, code, status, created_at, updated_at)
                    VALUES (:id, :user_id, :code, :status, :created_at, :updated_at)
                    """
                ),
                {
                    "id": ids["endorsement_id"],
                    "user_id": str(ids["user1_id"]),
                    "code": "us_ach",
                    "status": "approved",
                    "created_at": now,
                    "updated_at": now,
                },
            )

            await conn.execute(
                text(
                    """
                    INSERT INTO information_requests (
                        id, user_id, due_rfi_id, kind, preset_code, subject_kind,
                        subject_id, active_submission_id, attempt_count, status,
                        created_at, updated_at
                    ) VALUES (
                        :id, :user_id, :due_rfi_id, :kind, :preset_code, :subject_kind,
                        :subject_id, :active_submission_id, :attempt_count, :status,
                        :created_at, :updated_at
                    )
                    """
                ),
                {
                    "id": ids["rfi_id"],
                    "user_id": str(ids["user1_id"]),
                    "due_rfi_id": "rfi_001",
                    "kind": "document",
                    "preset_code": "proof_of_address",
                    "subject_kind": "individual",
                    "subject_id": "subj_001",
                    "active_submission_id": "sub_001",
                    "attempt_count": 2,
                    "status": "requested",
                    "created_at": now,
                    "updated_at": now,
                },
            )

            await conn.execute(
                text(
                    """
                    INSERT INTO compliance_submissions (
                        id, user_id, due_submission_id, due_rfi_id, preset_code,
                        subject_kind, is_video_id, status, created_at, updated_at
                    ) VALUES (
                        :id, :user_id, :due_submission_id, :due_rfi_id, :preset_code,
                        :subject_kind, :is_video_id, :status, :created_at, :updated_at
                    )
                    """
                ),
                {
                    "id": ids["submission_id"],
                    "user_id": str(ids["user1_id"]),
                    "due_submission_id": "sub_001",
                    "due_rfi_id": "rfi_001",
                    "preset_code": "proof_of_address",
                    "subject_kind": "individual",
                    "is_video_id": 1,
                    "status": "processing",
                    "created_at": now,
                    "updated_at": now,
                },
            )

            await conn.execute(
                text(
                    """
                    INSERT INTO virtual_accounts (
                        id, user_id, wallet_id, due_va_id, due_va_key, schema_in,
                        currency_in, rail_out, currency_out, reference, routing_number,
                        account_number, iban, bank_name, beneficiary_name, details,
                        is_named, status, created_at, updated_at
                    ) VALUES (
                        :id, :user_id, :wallet_id, :due_va_id, :due_va_key, :schema_in,
                        :currency_in, :rail_out, :currency_out, :reference, :routing_number,
                        :account_number, :iban, :bank_name, :beneficiary_name, :details,
                        :is_named, :status, :created_at, :updated_at
                    )
                    """
                ),
                {
                    "id": str(ids["va_id"]),
                    "user_id": str(ids["user1_id"]),
                    "wallet_id": str(ids["wallet_id"]),
                    "due_va_id": "va_001",
                    "due_va_key": "va_key_001",
                    "schema_in": "bank_us",
                    "currency_in": "USD",
                    "rail_out": "base-sepolia",
                    "currency_out": "USDC",
                    "reference": "REF-001",
                    "routing_number": "021000021",
                    "account_number": "1234567890",
                    "iban": None,
                    "bank_name": "Lead Bank",
                    "beneficiary_name": "Jane Doe",
                    "details": json.dumps({"routing": "021000021", "accountType": "checking"}),
                    "is_named": 1,
                    "status": "active",
                    "created_at": now,
                    "updated_at": now,
                },
            )

            await conn.execute(
                text(
                    """
                    INSERT INTO recipients (
                        id, user_id, due_recipient_id, label, schema,
                        is_external, is_active, details, created_at, updated_at
                    ) VALUES (
                        :id, :user_id, :due_recipient_id, :label, :schema,
                        :is_external, :is_active, :details, :created_at, :updated_at
                    )
                    """
                ),
                {
                    "id": str(ids["recipient_id"]),
                    "user_id": str(ids["user1_id"]),
                    "due_recipient_id": "rcp_001",
                    "label": "Acme Carrier",
                    "schema": "bank_us",
                    "is_external": 1,
                    "is_active": 1,
                    "details": json.dumps({"accountNumber": "987654321", "routing": "021000021"}),
                    "created_at": now,
                    "updated_at": now,
                },
            )

            await conn.execute(
                text(
                    """
                    INSERT INTO transfers (
                        id, user_id, wallet_id, recipient_id, due_transfer_id,
                        external_id, direction, amount, currency, source_currency,
                        destination_currency, rail, status, fx_rate, fee, app_fee,
                        usd_equivalent, description, counterparty, category,
                        expires_at, created_at, updated_at
                    ) VALUES (
                        :id, :user_id, :wallet_id, :recipient_id, :due_transfer_id,
                        :external_id, :direction, :amount, :currency, :source_currency,
                        :destination_currency, :rail, :status, :fx_rate, :fee, :app_fee,
                        :usd_equivalent, :description, :counterparty, :category,
                        :expires_at, :created_at, :updated_at
                    )
                    """
                ),
                {
                    "id": str(ids["transfer_id"]),
                    "user_id": str(ids["user1_id"]),
                    "wallet_id": str(ids["wallet_id"]),
                    "recipient_id": str(ids["recipient_id"]),
                    "due_transfer_id": "tx_001",
                    "external_id": "ext_001",
                    "direction": "out",
                    "amount": "250.750000",
                    "currency": "USDC",
                    "source_currency": "USDC",
                    "destination_currency": "USD",
                    "rail": "base-sepolia",
                    "status": "completed",
                    "fx_rate": "1.0005000000",
                    "fee": "1.250000",
                    "app_fee": "4.388125",
                    "usd_equivalent": "250.750000",
                    "description": "Invoice #401",
                    "counterparty": "Acme Carrier",
                    "category": "freight",
                    "expires_at": now,
                    "created_at": now,
                    "updated_at": now,
                },
            )
    finally:
        await engine.dispose()

    return ids


async def _count_target_tables(target_url: str) -> dict[str, int]:
    engine = create_engine_from_url(target_url)
    try:
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        async with session_factory() as session:
            counts: dict[str, int] = {}
            for model in _ALL_TARGET_MODELS:
                result = await session.execute(select(func.count()).select_from(model))
                counts[model.__tablename__] = int(result.scalar_one())
            return counts
    finally:
        await engine.dispose()


async def test_migrate_dry_run_returns_counts_without_writing_target(
    tmp_path: pathlib.Path,
) -> None:
    source_url = _sqlite_url(tmp_path / "source.db")
    target_url = _sqlite_url(tmp_path / "target.db")
    await _seed_supabase_source(source_url)
    await _init_target_db(target_url)

    counts = await migrate_database(source_url, target_url, dry_run=True)

    assert counts == {
        "profiles": 2,
        "wallets": 1,
        "endorsements": 1,
        "information_requests": 1,
        "compliance_submissions": 1,
        "virtual_accounts": 1,
        "recipients": 1,
        "transfers": 1,
    }
    target_counts = await _count_target_tables(target_url)
    assert all(count == 0 for count in target_counts.values())


async def test_migrate_copies_all_tables_and_forces_password_reset(
    tmp_path: pathlib.Path,
) -> None:
    source_url = _sqlite_url(tmp_path / "source.db")
    target_url = _sqlite_url(tmp_path / "target.db")
    ids = await _seed_supabase_source(source_url)
    await _init_target_db(target_url)

    counts = await migrate_database(source_url, target_url, dry_run=False)

    assert counts == {
        "profiles": 2,
        "wallets": 1,
        "endorsements": 1,
        "information_requests": 1,
        "compliance_submissions": 1,
        "virtual_accounts": 1,
        "recipients": 1,
        "transfers": 1,
    }
    assert await _count_target_tables(target_url) == counts

    engine = create_engine_from_url(target_url)
    try:
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        async with session_factory() as session:
            p1 = await session.get(Profile, ids["user1_id"])
            assert p1 is not None
            assert p1.email == "Jane.Doe+ship@googlemail.com"
            assert p1.canonical_email == "janedoe@gmail.com"
            assert p1.password_hash is None
            assert p1.must_reset_password is True
            assert p1.app_fee_bps == 175
            assert p1.app_fee_amount == Decimal("1.25")

            p2 = await session.get(Profile, ids["user2_id"])
            assert p2 is not None
            assert p2.canonical_email == "ops@freight.io"
            assert p2.password_hash is None
            assert p2.must_reset_password is True
            assert p2.app_fee_bps == 250
            assert p2.app_fee_amount == Decimal("0")

            wallet = await session.get(Wallet, ids["wallet_id"])
            assert wallet is not None
            assert wallet.user_id == ids["user1_id"]
            assert wallet.is_primary is True

            endorsement = await session.get(Endorsement, ids["endorsement_id"])
            assert endorsement is not None
            assert endorsement.code == "us_ach"
            assert endorsement.status == "approved"

            rfi = await session.get(InformationRequest, ids["rfi_id"])
            assert rfi is not None
            assert rfi.due_rfi_id == "rfi_001"
            assert rfi.attempt_count == 2

            sub = await session.get(ComplianceSubmission, ids["submission_id"])
            assert sub is not None
            assert sub.due_submission_id == "sub_001"
            assert sub.is_video_id is True

            va = await session.get(VirtualAccount, ids["va_id"])
            assert va is not None
            assert va.wallet_id == ids["wallet_id"]
            assert va.details == {"routing": "021000021", "accountType": "checking"}
            assert va.is_named is True

            rcp = await session.get(Recipient, ids["recipient_id"])
            assert rcp is not None
            assert rcp.details == {"accountNumber": "987654321", "routing": "021000021"}

            tx = await session.get(Transfer, ids["transfer_id"])
            assert tx is not None
            assert tx.wallet_id == ids["wallet_id"]
            assert tx.recipient_id == ids["recipient_id"]
            assert tx.amount == Decimal("250.75")
            assert tx.fx_rate == Decimal("1.0005")
            assert tx.fee == Decimal("1.25")
            assert tx.app_fee == Decimal("4.388125")
            assert tx.usd_equivalent == Decimal("250.75")
    finally:
        await engine.dispose()


async def test_migrate_is_idempotent_and_preserves_reset_passwords(
    tmp_path: pathlib.Path,
) -> None:
    source_url = _sqlite_url(tmp_path / "source.db")
    target_url = _sqlite_url(tmp_path / "target.db")
    ids = await _seed_supabase_source(source_url)
    await _init_target_db(target_url)

    first_counts = await migrate_database(source_url, target_url)

    engine = create_engine_from_url(target_url)
    try:
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        async with session_factory() as session:
            profile: Profile | None = await session.get(Profile, ids["user1_id"])
            assert profile is not None
            profile.password_hash = "argon2_hash"
            profile.must_reset_password = False
            await session.commit()
    finally:
        await engine.dispose()

    second_counts = await migrate_database(source_url, target_url)
    assert second_counts == first_counts
    assert await _count_target_tables(target_url) == first_counts

    engine = create_engine_from_url(target_url)
    try:
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        async with session_factory() as session:
            refreshed: AsyncSession = session
            p1 = await refreshed.get(Profile, UUID(str(ids["user1_id"])))
            assert p1 is not None
            assert p1.password_hash == "argon2_hash"
            assert p1.must_reset_password is False
    finally:
        await engine.dispose()


async def test_migrate_dry_run_rejects_duplicate_canonical_emails(
    tmp_path: pathlib.Path,
) -> None:
    source_url = _sqlite_url(tmp_path / "source_dup.db")
    target_url = _sqlite_url(tmp_path / "target_dup.db")
    await _init_target_db(target_url)

    now = datetime(2026, 6, 15, 12, 0, 0, tzinfo=UTC).isoformat()
    engine = create_engine_from_url(source_url)
    try:
        async with engine.begin() as conn:
            for ddl in _SUPABASE_DDL:
                await conn.execute(text(ddl))
            await conn.execute(
                text(
                    """
                    INSERT INTO profiles (
                        id, email, full_name, kyc_status, tos_status, status,
                        created_at, updated_at
                    ) VALUES (
                        :id, :email, '', 'not_started', 'pending', 'active',
                        :now, :now
                    )
                    """
                ),
                [
                    {"id": str(uuid4()), "email": "Jane.Doe@gmail.com", "now": now},
                    {"id": str(uuid4()), "email": "janedoe+dup@googlemail.com", "now": now},
                ],
            )
    finally:
        await engine.dispose()

    with pytest.raises(ValueError, match="canonical_email"):
        await migrate_database(source_url, target_url, dry_run=True)


async def test_migrate_rolls_back_all_tables_on_row_count_mismatch(
    tmp_path: pathlib.Path,
) -> None:
    source_url = _sqlite_url(tmp_path / "source_mismatch.db")
    target_url = _sqlite_url(tmp_path / "target_mismatch.db")
    ids = await _seed_supabase_source(source_url)
    await _init_target_db(target_url)

    # Insert a second due_vault wallet for user1 in source (which violates target's
    # wallets_one_vault_per_user_uidx partial unique index and gets skipped on conflict).
    now = datetime(2026, 6, 15, 12, 0, 0, tzinfo=UTC).isoformat()
    engine = create_engine_from_url(source_url)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    """
                    INSERT INTO wallets (
                        id, user_id, kind, due_wallet_id, due_vault_key_id,
                        address, network_family, is_primary, created_at, updated_at
                    ) VALUES (
                        :id, :user_id, 'due_vault', 'wal_002', 'vk_002',
                        '0x2222222222222222222222222222222222222222', 'evm', 0, :now, :now
                    )
                    """
                ),
                {"id": str(uuid4()), "user_id": str(ids["user1_id"]), "now": now},
            )
    finally:
        await engine.dispose()

    with pytest.raises(RuntimeError, match="wallets"):
        await migrate_database(source_url, target_url, dry_run=False)

    # Entire transaction must have rolled back, leaving zero rows in all target tables.
    target_counts = await _count_target_tables(target_url)
    assert all(count == 0 for count in target_counts.values())


def test_to_async_url_normalizes_schemes() -> None:
    assert (
        _to_async_url("postgresql://user:pass@localhost:5432/fandl")
        == "postgresql+asyncpg://user:pass@localhost:5432/fandl"
    )
    assert (
        _to_async_url("postgres://user:pass@localhost:5432/fandl?sslmode=require")
        == "postgresql+asyncpg://user:pass@localhost:5432/fandl?ssl=require"
    )
    assert (
        _to_async_url(
            "postgresql://user:pass@localhost:5432/fandl?sslmode=require&application_name=fandl"
        )
        == "postgresql+asyncpg://user:pass@localhost:5432/fandl?ssl=require&application_name=fandl"
    )
    assert (
        _to_async_url(
            "postgresql+asyncpg://user:pass@localhost:5432/fandl?ssl=verify-full&sslmode=require"
        )
        == "postgresql+asyncpg://user:pass@localhost:5432/fandl?ssl=verify-full"
    )
    assert (
        _to_async_url("postgresql+asyncpg://user:pass@localhost:5432/fandl")
        == "postgresql+asyncpg://user:pass@localhost:5432/fandl"
    )
    assert _to_async_url("sqlite+aiosqlite:///tmp/test.db") == "sqlite+aiosqlite:///tmp/test.db"
