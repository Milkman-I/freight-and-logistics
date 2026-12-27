from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic.config import Config
from sqlalchemy import Connection, inspect, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import DataError, IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.schema import CreateIndex, CreateTable

from alembic import command
from app.core.errors import DueAPIError
from app.db.models import (
    Base,
    ComplianceSubmission,
    Endorsement,
    InformationRequest,
    PasswordResetToken,
    Profile,
    Recipient,
    RefreshToken,
    Transfer,
    VirtualAccount,
    Wallet,
)
from app.db.session import (
    close_db,
    create_engine_from_url,
    get_engine,
    session_scope,
    translate_db_error,
)
from tests.conftest import TestEnv, make_test_settings


def _make_profile(
    *,
    email: str = "user@example.com",
    canonical_email: str | None = None,
    **overrides: object,
) -> Profile:
    data: dict[str, object] = {
        "email": email,
        "canonical_email": canonical_email if canonical_email is not None else email.lower(),
    }
    data.update(overrides)
    return Profile(**data)


async def test_profile_defaults_and_valid_creation(env: TestEnv) -> None:
    async with session_scope() as session:
        profile = _make_profile(email="Alice@Example.com", canonical_email="alice@example.com")
        session.add(profile)
        await session.commit()
        await session.refresh(profile)

        assert isinstance(profile.id, UUID)
        assert profile.full_name == ""
        assert profile.password_hash is None
        assert profile.must_reset_password is False
        assert profile.kyc_status == "not_started"
        assert profile.tos_status == "pending"
        assert profile.status == "active"
        assert profile.app_fee_bps == 250
        assert profile.app_fee_amount == Decimal("0")
        assert profile.created_at is not None
        assert profile.updated_at is not None


@pytest.mark.parametrize(
    ("field_name", "bad_value"),
    [
        ("status", "blocked"),
        ("app_fee_amount", Decimal("-1")),
        ("app_fee_bps", 10001),
        ("app_fee_bps", -1001),
        ("account_type", "corp"),
        ("country", "USA"),
        ("kyc_status", "verified"),
        ("tos_status", "declined"),
    ],
)
async def test_profile_check_constraints_reject_invalid_values(
    env: TestEnv,
    field_name: str,
    bad_value: object,
) -> None:
    async with session_scope() as session:
        session.add(_make_profile(**{field_name: bad_value}))
        with pytest.raises(IntegrityError):
            await session.commit()


async def test_profile_unique_canonical_email_and_due_account_id(env: TestEnv) -> None:
    async with session_scope() as session:
        session.add(
            _make_profile(
                email="a@example.com",
                canonical_email="a@example.com",
                due_account_id="acct_1",
            )
        )
        await session.commit()

    async with session_scope() as session:
        session.add(
            _make_profile(
                email="A+tag@example.com",
                canonical_email="a@example.com",
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()

    async with session_scope() as session:
        session.add(
            _make_profile(
                email="b@example.com",
                canonical_email="b@example.com",
                due_account_id="acct_1",
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()


async def test_wallet_constraints_and_partial_unique_indexes(env: TestEnv) -> None:
    user1 = await env.seed_profile(email="w1@example.com")
    user2 = await env.seed_profile(email="w2@example.com")

    # Invalid kind / network_family rejected
    for kwargs in (
        {"kind": "custodial", "address": "0x1111"},
        {"kind": "external", "network_family": "solana", "address": "0x2222"},
    ):
        async with session_scope() as session:
            session.add(Wallet(user_id=user1.id, **kwargs))
            with pytest.raises(IntegrityError):
                await session.commit()

    # Duplicate (user_id, address) rejected
    async with session_scope() as session:
        session.add(Wallet(user_id=user1.id, kind="external", address="0xaaa", is_primary=False))
        await session.commit()

    async with session_scope() as session:
        session.add(Wallet(user_id=user1.id, kind="external", address="0xaaa", is_primary=False))
        with pytest.raises(IntegrityError):
            await session.commit()

    # Multiple external non-primary wallets allowed
    async with session_scope() as session:
        session.add(Wallet(user_id=user1.id, kind="external", address="0xbbb", is_primary=False))
        await session.commit()

    # At most one due_vault per user (and one is_primary per user)
    async with session_scope() as session:
        session.add(Wallet(user_id=user1.id, kind="due_vault", address="0xccc", is_primary=True))
        await session.commit()

    # Second due_vault for same user rejected
    async with session_scope() as session:
        session.add(Wallet(user_id=user1.id, kind="due_vault", address="0xddd", is_primary=False))
        with pytest.raises(IntegrityError):
            await session.commit()

    # Second primary wallet for same user rejected
    async with session_scope() as session:
        session.add(Wallet(user_id=user1.id, kind="external", address="0xeee", is_primary=True))
        with pytest.raises(IntegrityError):
            await session.commit()

    # Different user CAN have their own due_vault and primary wallet
    async with session_scope() as session:
        session.add(Wallet(user_id=user2.id, kind="due_vault", address="0xfff", is_primary=True))
        await session.commit()


async def test_endorsement_seven_state_check_and_uniqueness(env: TestEnv) -> None:
    user = await env.seed_profile(email="end@example.com")
    valid_statuses = (
        "requested",
        "processing",
        "awaiting_approval",
        "approved",
        "processing_error",
        "rejected",
        "revoked",
    )

    async with session_scope() as session:
        for idx, st in enumerate(valid_statuses):
            session.add(Endorsement(user_id=user.id, code=f"rail_{idx}", status=st))
        await session.commit()

    async with session_scope() as session:
        rows = (await session.scalars(select(Endorsement))).all()
        assert len(rows) == 7
        assert all(isinstance(r.id, int) and r.id >= 1 for r in rows)

    # Invalid status rejected
    async with session_scope() as session:
        session.add(Endorsement(user_id=user.id, code="rail_bad", status="pending"))
        with pytest.raises(IntegrityError):
            await session.commit()

    # Duplicate (user_id, code) rejected
    async with session_scope() as session:
        session.add(Endorsement(user_id=user.id, code="rail_0", status="approved"))
        with pytest.raises(IntegrityError):
            await session.commit()


async def test_information_request_and_compliance_submission_constraints(env: TestEnv) -> None:
    user = await env.seed_profile(email="comp@example.com")

    # InformationRequest attempt_count >= 1
    async with session_scope() as session:
        session.add(
            InformationRequest(
                user_id=user.id,
                due_rfi_id="rfi_0",
                kind="kyc",
                attempt_count=0,
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()

    async with session_scope() as session:
        rfi = InformationRequest(user_id=user.id, due_rfi_id="rfi_1", kind="kyc")
        session.add(rfi)
        await session.commit()
        await session.refresh(rfi)
        assert isinstance(rfi.id, int)
        assert rfi.attempt_count == 1
        assert rfi.status == "requested"

    # ComplianceSubmission 3-state check
    async with session_scope() as session:
        for idx, st in enumerate(("open", "processing", "completed")):
            session.add(
                ComplianceSubmission(
                    user_id=user.id,
                    due_submission_id=f"sub_{idx}",
                    status=st,
                )
            )
        await session.commit()

    async with session_scope() as session:
        session.add(
            ComplianceSubmission(
                user_id=user.id,
                due_submission_id="sub_bad",
                status="rejected",
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()


async def test_virtual_account_four_state_check_and_set_null(env: TestEnv) -> None:
    user = await env.seed_profile(email="va@example.com")
    wallet = await env.seed_wallet(user.id, address="0x1234", is_primary=True)

    async with session_scope() as session:
        for idx, st in enumerate(("pending", "active", "failed", "deactivated")):
            session.add(
                VirtualAccount(
                    user_id=user.id,
                    wallet_id=wallet.id if idx == 0 else None,
                    due_va_key=f"va_key_{idx}",
                    schema_in="bank_us",
                    currency_in="USD",
                    rail_out="base-sepolia",
                    currency_out="USDC",
                    details={"bank": "Test Bank"},
                    status=st,
                )
            )
        await session.commit()

    # Invalid status rejected
    async with session_scope() as session:
        session.add(
            VirtualAccount(
                user_id=user.id,
                due_va_key="va_key_bad",
                schema_in="bank_us",
                currency_in="USD",
                rail_out="base-sepolia",
                currency_out="USDC",
                status="closed",
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()

    # Deleting wallet sets virtual_accounts.wallet_id to NULL
    async with session_scope() as session:
        db_wallet = await session.get(Wallet, wallet.id)
        assert db_wallet is not None
        await session.delete(db_wallet)
        await session.commit()

    async with session_scope() as session:
        va = await session.scalar(
            select(VirtualAccount).where(VirtualAccount.due_va_key == "va_key_0")
        )
        assert va is not None
        assert va.wallet_id is None
        assert va.details == {"bank": "Test Bank"}


async def test_transfer_checks_precision_and_partial_external_id_uniqueness(env: TestEnv) -> None:
    user = await env.seed_profile(email="tx@example.com")
    wallet = await env.seed_wallet(user.id, address="0x9999")
    recipient = await env.seed_recipient(user.id)

    # Valid high-precision transfer and multiple NULL external_ids allowed
    async with session_scope() as session:
        t1 = Transfer(
            user_id=user.id,
            wallet_id=wallet.id,
            recipient_id=recipient.id,
            due_transfer_id="tx_1",
            external_id=None,
            direction="out",
            amount=Decimal("123.456789"),
            currency="USDC",
            fx_rate=Decimal("1.087654"),
            fee=Decimal("0.25"),
            app_fee=Decimal("1.50"),
            usd_equivalent=Decimal("123.456789"),
        )
        t2 = Transfer(
            user_id=user.id,
            due_transfer_id="tx_2",
            external_id=None,
            direction="in",
            amount=Decimal("50"),
            currency="USD",
        )
        t3 = Transfer(
            user_id=user.id,
            due_transfer_id="tx_3",
            external_id="ext_dup",
            direction="out",
            amount=Decimal("10"),
            currency="USDC",
        )
        session.add_all([t1, t2, t3])
        await session.commit()

    # Duplicate non-null (user_id, external_id) rejected
    async with session_scope() as session:
        session.add(
            Transfer(
                user_id=user.id,
                due_transfer_id="tx_4",
                external_id="ext_dup",
                direction="out",
                amount=Decimal("10"),
                currency="USDC",
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()

    # Deleting referenced wallet and recipient sets transfer FKs to NULL
    async with session_scope() as session:
        db_wallet = await session.get(Wallet, wallet.id)
        db_recipient = await session.get(Recipient, recipient.id)
        assert db_wallet is not None
        assert db_recipient is not None
        await session.delete(db_wallet)
        await session.delete(db_recipient)
        await session.commit()

    async with session_scope() as session:
        refreshed = await session.scalar(select(Transfer).where(Transfer.due_transfer_id == "tx_1"))
        assert refreshed is not None
        assert refreshed.wallet_id is None
        assert refreshed.recipient_id is None
        assert refreshed.amount == Decimal("123.456789")
        assert refreshed.fx_rate == Decimal("1.087654")

    # Invalid direction & negative monetary fields rejected
    bad_cases: list[dict[str, object]] = [
        {"direction": "sideways"},
        {"direction": "out", "amount": Decimal("-0.01")},
        {"direction": "out", "fee": Decimal("-1")},
        {"direction": "out", "app_fee": Decimal("-0.5")},
        {"direction": "out", "usd_equivalent": Decimal("-2")},
    ]
    for idx, bad in enumerate(bad_cases):
        async with session_scope() as session:
            params: dict[str, object] = {
                "user_id": user.id,
                "due_transfer_id": f"tx_bad_{idx}",
                "direction": "out",
                "amount": Decimal("1"),
                "currency": "USDC",
            }
            params.update(bad)
            session.add(Transfer(**params))
            with pytest.raises(IntegrityError):
                await session.commit()


async def test_fk_enforcement_and_profile_cascade_deletes(env: TestEnv) -> None:
    # Foreign key enforcement rejects orphan rows (verifies PRAGMA foreign_keys=ON)
    async with session_scope() as session:
        session.add(
            RefreshToken(
                user_id=uuid4(),
                token_hash="orphan_hash",
                family_id=uuid4(),
                expires_at=datetime.now(UTC) + timedelta(days=7),
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()

    user = await env.seed_profile(email="cascade@example.com")
    wallet = await env.seed_wallet(user.id, address="0xcasc")
    recipient = await env.seed_recipient(user.id)
    await env.seed_virtual_account(user.id, wallet_id=wallet.id)
    await env.seed_transfer(user.id, wallet_id=wallet.id, recipient_id=recipient.id)

    async with session_scope() as session:
        now = datetime.now(UTC)
        session.add_all(
            [
                RefreshToken(
                    user_id=user.id,
                    token_hash="rt_hash_1",
                    family_id=uuid4(),
                    expires_at=now + timedelta(days=30),
                ),
                PasswordResetToken(
                    user_id=user.id,
                    token_hash="prt_hash_1",
                    expires_at=now + timedelta(hours=1),
                ),
                Endorsement(user_id=user.id, code="usd_ach"),
                InformationRequest(user_id=user.id, due_rfi_id="rfi_casc", kind="kyc"),
                ComplianceSubmission(user_id=user.id, due_submission_id="sub_casc"),
            ]
        )
        await session.commit()

    # Delete profile and confirm every child table cascades cleanly
    async with session_scope() as session:
        db_profile = await session.get(Profile, user.id)
        assert db_profile is not None
        await session.delete(db_profile)
        await session.commit()

    async with session_scope() as session:
        for model in (
            RefreshToken,
            PasswordResetToken,
            Wallet,
            Endorsement,
            InformationRequest,
            ComplianceSubmission,
            VirtualAccount,
            Recipient,
            Transfer,
        ):
            remaining = (await session.scalars(select(model))).all()
            assert remaining == [], f"Expected {model.__tablename__} to cascade delete"


async def test_recipient_defaults_and_unique_due_recipient_id(env: TestEnv) -> None:
    user = await env.seed_profile(email="rcp@example.com")
    async with session_scope() as session:
        rcp = Recipient(user_id=user.id, due_recipient_id="rcp_unique_1")
        session.add(rcp)
        await session.commit()
        await session.refresh(rcp)
        assert rcp.details == {}
        assert rcp.is_external is True
        assert rcp.is_active is True
        assert rcp.label == ""
        assert rcp.schema == ""

    async with session_scope() as session:
        session.add(Recipient(user_id=user.id, due_recipient_id="rcp_unique_1"))
        with pytest.raises(IntegrityError):
            await session.commit()


async def test_session_scope_rollback_and_test_env_user_override(env: TestEnv) -> None:
    user = await env.seed_profile(email="scope@example.com")
    cu = env.set_user(user.id, user.email)
    assert cu.id == str(user.id)
    assert cu.email == user.email
    env.clear_user()

    with pytest.raises(RuntimeError, match="boom"):
        async with session_scope() as session:
            session.add(Wallet(user_id=user.id, kind="external", address="0xrollback"))
            await session.flush()
            raise RuntimeError("boom")

    async with session_scope() as session:
        wallets = (await session.scalars(select(Wallet).where(Wallet.user_id == user.id))).all()
        assert wallets == []


async def test_session_not_configured_and_translate_db_error() -> None:
    await close_db()
    empty_settings = make_test_settings(database_url="")
    with pytest.raises(DueAPIError) as exc_info:
        get_engine(empty_settings)
    assert exc_info.value.status_code == 503
    assert exc_info.value.code == "database_not_configured"

    err_int = translate_db_error(IntegrityError("INSERT ...", {}, Exception("unique failed")))
    assert err_int.status_code == 409
    assert err_int.code == "db_conflict"
    assert "INSERT" not in err_int.message

    err_data = translate_db_error(DataError("UPDATE ...", {}, Exception("bad numeric")))
    assert err_data.status_code == 422
    assert err_data.code == "invalid_db_input"

    err_op = translate_db_error(OperationalError("SELECT 1", {}, Exception("conn refused")))
    assert err_op.status_code == 503
    assert err_op.code == "database_unavailable"

    err_gen = translate_db_error(SQLAlchemyError("boom"))
    assert err_gen.status_code == 500
    assert err_gen.code == "database_error"
    assert "boom" not in err_gen.message


async def test_alembic_upgrade_downgrade_and_postgres_ddl_compilation(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"

    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", db_url)

    engine: AsyncEngine = create_engine_from_url(db_url)
    try:

        def _run_upgrade(sync_conn: Connection) -> None:
            cfg.attributes["connection"] = sync_conn
            command.upgrade(cfg, "head")

        def _run_downgrade(sync_conn: Connection) -> None:
            cfg.attributes["connection"] = sync_conn
            command.downgrade(cfg, "base")

        async with engine.begin() as conn:
            await conn.run_sync(_run_upgrade)

        async with engine.connect() as conn:

            def _inspect_schema(
                sync_conn: Connection,
            ) -> tuple[set[str], dict[str, set[str]], dict[str, set[str]]]:
                insp = inspect(sync_conn)
                tables = set(insp.get_table_names()) - {"alembic_version"}
                columns = {t: {col["name"] for col in insp.get_columns(t)} for t in tables}
                indexes = {
                    t: {idx["name"] for idx in insp.get_indexes(t) if idx["name"]} for t in tables
                }
                return tables, columns, indexes

            tables, columns, indexes = await conn.run_sync(_inspect_schema)

        expected_tables = set(Base.metadata.tables.keys())
        assert tables == expected_tables
        for table_name, table in Base.metadata.tables.items():
            expected_col_names = {col.name for col in table.columns}
            assert columns[table_name] == expected_col_names, (
                f"Column mismatch on {table_name}: "
                f"extra={columns[table_name] - expected_col_names}, "
                f"missing={expected_col_names - columns[table_name]}"
            )
            expected_idx_names = {idx.name for idx in table.indexes if idx.name}
            assert expected_idx_names.issubset(indexes[table_name]), (
                f"Missing indexes on {table_name}: {expected_idx_names - indexes[table_name]}"
            )

        # Downgrade to base drops all application tables, then re-upgrade succeeds
        async with engine.begin() as conn:
            await conn.run_sync(_run_downgrade)

        async with engine.connect() as conn:
            remaining = await conn.run_sync(
                lambda sc: set(inspect(sc).get_table_names()) - {"alembic_version"}
            )
            assert remaining == set()

        async with engine.begin() as conn:
            await conn.run_sync(_run_upgrade)
    finally:
        await engine.dispose()

    # Verify PostgreSQL 15+ DDL compiles cleanly (JSONB, IDENTITY, partial indexes)
    pg_dialect = postgresql.dialect()
    compiled_ddl: list[str] = []
    for table in Base.metadata.sorted_tables:
        compiled_ddl.append(str(CreateTable(table).compile(dialect=pg_dialect)))
        for idx in table.indexes:
            compiled_ddl.append(str(CreateIndex(idx).compile(dialect=pg_dialect)))
    full_pg_sql = "\n".join(compiled_ddl)
    assert "JSONB" in full_pg_sql
    assert "NUMERIC(36, 18)" in full_pg_sql
    assert "NUMERIC(24, 10)" in full_pg_sql
    assert "NUMERIC(18, 6)" in full_pg_sql
    assert "GENERATED BY DEFAULT AS IDENTITY" in full_pg_sql
    assert "WHERE is_primary IS TRUE" in full_pg_sql
    assert "WHERE kind = 'due_vault'" in full_pg_sql
    assert "WHERE external_id IS NOT NULL" in full_pg_sql
    assert "WHERE direction = 'out'" in full_pg_sql
