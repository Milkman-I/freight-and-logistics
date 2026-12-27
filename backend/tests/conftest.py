from __future__ import annotations

import base64
import json
import os
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from app.clients.due import DueClient
from app.clients.vault import generate_ec_p256_keypair
from app.config import Settings, get_settings
from app.core.auth import get_current_user
from app.core.rate_limit import reset_auth_rate_limiter
from app.core.security import create_access_token, hash_password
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
from app.db.session import close_db, configure_engine
from app.main import app
from app.schemas.auth import CurrentUser
from app.utils.validation import canonicalize_email

TEST_JWT_SECRET = "test-jwt-secret-key-at-least-32-bytes-long!"
DEFAULT_TEST_PASSWORD = "StrongPassword123!"
DUE_SANDBOX_URL = "https://api.sandbox.due.network"
DUE_FX_URL = "https://api.due.network/fx"

SAMPLE_ADDRESS: dict[str, str] = {
    "street_line_1": "100 Harbor Way",
    "city": "Austin",
    "state": "TX",
    "postal_code": "78701",
    "country": "US",
}

_PATCHED_MODULES: tuple[str, ...] = (
    "app.config",
    "app.clients.due",
    "app.clients.email",
    "app.clients.vault",
    "app.core.auth",
    "app.core.rate_limit",
    "app.db.session",
    "app.routers.sandbox",
    "app.services.admin",
    "app.services.auth",
    "app.services.compliance",
    "app.services.meta",
    "app.services.onboarding",
    "app.services.pricing",
    "app.services.recipients",
    "app.services.sandbox",
    "app.services.transfers",
    "app.services.virtual_accounts",
    "app.services.wallets",
)


def make_test_settings(**overrides: Any) -> Settings:
    """Build an isolated Settings instance for tests (no .env file read)."""
    _, priv_pem, _ = generate_ec_p256_keypair()
    defaults: dict[str, Any] = {
        "_env_file": None,
        "app_env": "test",
        "database_url": "sqlite+aiosqlite:///:memory:",
        "jwt_secret_key": TEST_JWT_SECRET,
        "jwt_access_token_ttl_minutes": 15,
        "jwt_refresh_token_ttl_days": 30,
        "password_reset_token_ttl_minutes": 60,
        "frontend_base_url": "https://app.example.com",
        "auth_rate_limit_enabled": False,
        "due_api_url": DUE_SANDBOX_URL,
        "due_app_url": "https://app.sandbox.due.network",
        "due_fx_url": DUE_FX_URL,
        "due_api_key": "dk_test_123",
        "due_vault_credential_id": "passkey_test_1",
        "due_vault_private_key_pem": priv_pem,
        "default_settlement_rail": "base-sepolia",
        "default_settlement_currency": "USDC",
        "default_payout_rail": "base-sepolia",
        "default_payout_currency": "USDC",
        "default_app_fee_bps": 250,
        "default_app_fee_amount": Decimal("0"),
        "max_transfer_usd": Decimal("1000"),
        "daily_transfer_limit_usd": Decimal("1500"),
        "enable_sandbox_tools": True,
        "admin_api_key": "test-admin-secret-key",
    }
    defaults.update(overrides)
    return Settings(**defaults)


def make_quote_jwt(
    amount: str,
    currency: str = "USDC",
    rail: str = "base-sepolia",
) -> str:
    """Create an unsigned synthetic quote JWT matching Due's claim shape."""
    header = base64.urlsafe_b64encode(b'{"alg":"EdDSA"}').rstrip(b"=").decode("utf-8")
    payload_bytes = json.dumps(
        {"source": {"rail": rail, "currency": currency, "amount": amount}}
    ).encode("utf-8")
    payload = base64.urlsafe_b64encode(payload_bytes).rstrip(b"=").decode("utf-8")
    return f"{header}.{payload}.sig"


def _create_test_engine(url: str) -> AsyncEngine:
    if url.startswith("sqlite"):
        engine = create_async_engine(
            url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        @event.listens_for(engine.sync_engine, "connect")
        def _enable_sqlite_fks(dbapi_conn: Any, _record: Any) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine
    return create_async_engine(url, pool_pre_ping=True)


@dataclass
class TestEnv:
    """Isolated async SQLAlchemy + FastAPI + DueClient test harness."""

    __test__ = False

    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    due_client: DueClient
    settings: Settings
    monkeypatch: pytest.MonkeyPatch

    def patch_settings(self, **overrides: Any) -> Settings:
        """Replace Settings across all backend modules for the current test."""
        updated = Settings(_env_file=None, **{**self.settings.model_dump(), **overrides})
        self.settings = updated
        for mod_name in _PATCHED_MODULES:
            mod = __import__(mod_name, fromlist=["*"])
            if hasattr(mod, "get_settings"):
                self.monkeypatch.setattr(mod, "get_settings", lambda s=updated: s)
        app.dependency_overrides[get_settings] = lambda: updated
        return updated

    def set_user(self, user_id: UUID, email: str = "jane@example.com") -> CurrentUser:
        """Override FastAPI get_current_user dependency for authenticated routes."""
        current = CurrentUser(id=user_id, email=email)
        app.dependency_overrides[get_current_user] = lambda: current
        return current

    def clear_user(self) -> None:
        """Remove the get_current_user dependency override."""
        app.dependency_overrides.pop(get_current_user, None)

    def bearer_headers(self, user_id: UUID, email: str = "jane@example.com") -> dict[str, str]:
        """Issue a real signed HS256 Bearer Authorization header for a user."""
        token, _ = create_access_token(user_id, email, self.settings)
        return {"Authorization": f"Bearer {token}"}

    @property
    def admin_headers(self) -> dict[str, str]:
        """Return valid X-Admin-Key headers for admin endpoints."""
        return {"X-Admin-Key": self.settings.admin_api_key}

    async def seed_profile(
        self,
        *,
        user_id: UUID | None = None,
        email: str = "jane@example.com",
        password: str | None = DEFAULT_TEST_PASSWORD,
        must_reset_password: bool = False,
        full_name: str = "Jane Doe",
        due_account_id: str | None = "acct_due_1",
        kyc_status: str = "approved",
        tos_status: str = "accepted",
        tos_link: str | None = None,
        status: str = "active",
        account_type: str | None = "individual",
        country: str | None = "US",
        category: str | None = "employed",
        app_fee_bps: int = 250,
        app_fee_amount: Decimal = Decimal("0"),
    ) -> Profile:
        """Insert or update a Profile row in the test database."""
        uid = user_id or uuid4()
        pwd_hash = hash_password(password) if password is not None else None
        async with self.session_factory() as session, session.begin():
            existing = await session.get(Profile, uid)
            if existing is None:
                profile = Profile(
                    id=uid,
                    email=email,
                    canonical_email=canonicalize_email(email),
                    password_hash=pwd_hash,
                    must_reset_password=must_reset_password,
                    full_name=full_name,
                    account_type=account_type,
                    country=country,
                    category=category,
                    due_account_id=due_account_id,
                    kyc_status=kyc_status,
                    tos_status=tos_status,
                    tos_link=tos_link,
                    status=status,
                    app_fee_bps=app_fee_bps,
                    app_fee_amount=app_fee_amount,
                )
                session.add(profile)
            else:
                existing.email = email
                existing.canonical_email = canonicalize_email(email)
                existing.password_hash = pwd_hash
                existing.must_reset_password = must_reset_password
                existing.full_name = full_name
                existing.account_type = account_type
                existing.country = country
                existing.category = category
                existing.due_account_id = due_account_id
                existing.kyc_status = kyc_status
                existing.tos_status = tos_status
                existing.tos_link = tos_link
                existing.status = status
                existing.app_fee_bps = app_fee_bps
                existing.app_fee_amount = app_fee_amount
                profile = existing
        return profile

    async def seed_wallet(
        self,
        user_id: UUID,
        *,
        wallet_id: UUID | None = None,
        kind: str = "due_vault",
        due_wallet_id: str | None = "wlt_due_1",
        due_vault_key_id: str | None = "key_vault_1",
        address: str = "0x1111111111111111111111111111111111111111",
        network_family: str = "evm",
        is_primary: bool = True,
    ) -> Wallet:
        """Insert a Wallet row in the test database."""
        wallet = Wallet(
            id=wallet_id or uuid4(),
            user_id=user_id,
            kind=kind,
            due_wallet_id=due_wallet_id,
            due_vault_key_id=due_vault_key_id if kind == "due_vault" else None,
            address=address.lower(),
            network_family=network_family,
            is_primary=is_primary,
        )
        async with self.session_factory() as session, session.begin():
            session.add(wallet)
        return wallet

    async def seed_virtual_account(
        self,
        user_id: UUID,
        *,
        wallet_id: UUID | None = None,
        va_id: UUID | None = None,
        due_va_id: str | None = None,
        due_va_key: str | None = None,
        schema_in: str = "bank_us",
        currency_in: str = "USD",
        rail_out: str = "base-sepolia",
        currency_out: str = "USDC",
        details: dict[str, Any] | None = None,
        status: str = "active",
        is_named: bool = True,
    ) -> VirtualAccount:
        """Insert a VirtualAccount row in the test database."""
        va = VirtualAccount(
            id=va_id or uuid4(),
            user_id=user_id,
            wallet_id=wallet_id,
            due_va_id=due_va_id or f"va_due_{uuid4().hex[:8]}",
            due_va_key=due_va_key or f"key_{uuid4().hex[:10]}",
            schema_in=schema_in,
            currency_in=currency_in,
            rail_out=rail_out,
            currency_out=currency_out,
            details=details,
            status=status,
            is_named=is_named,
        )
        async with self.session_factory() as session, session.begin():
            session.add(va)
        return va

    async def seed_recipient(
        self,
        user_id: UUID,
        *,
        recipient_id: UUID | None = None,
        due_recipient_id: str | None = None,
        label: str = "Partner Bank",
        schema: str = "bank_sepa",
        is_active: bool = True,
        details: dict[str, Any] | None = None,
    ) -> Recipient:
        """Insert a Recipient row in the test database."""
        rcp = Recipient(
            id=recipient_id or uuid4(),
            user_id=user_id,
            due_recipient_id=due_recipient_id or f"rcp_due_{uuid4().hex[:8]}",
            label=label,
            schema=schema,
            is_external=True,
            is_active=is_active,
            details=details or {"schema": schema, "IBAN": "DE89370400440532013000"},
        )
        async with self.session_factory() as session, session.begin():
            session.add(rcp)
        return rcp

    async def seed_transfer(
        self,
        user_id: UUID,
        *,
        transfer_id: UUID | None = None,
        wallet_id: UUID | None = None,
        recipient_id: UUID | None = None,
        due_transfer_id: str | None = None,
        external_id: str | None = None,
        direction: str = "out",
        amount: Decimal = Decimal("100"),
        currency: str = "USDC",
        status: str = "awaiting_funds",
        usd_equivalent: Decimal | None = Decimal("100"),
        created_at: datetime | None = None,
    ) -> Transfer:
        """Insert a Transfer row in the test database."""
        now = created_at or datetime.now(UTC)
        tf = Transfer(
            id=transfer_id or uuid4(),
            user_id=user_id,
            wallet_id=wallet_id,
            recipient_id=recipient_id,
            due_transfer_id=due_transfer_id or f"tf_due_{uuid4().hex[:8]}",
            external_id=external_id,
            direction=direction,
            amount=amount,
            currency=currency,
            status=status,
            fee=Decimal("0"),
            app_fee=Decimal("0"),
            usd_equivalent=usd_equivalent,
            created_at=now,
            updated_at=now,
        )
        async with self.session_factory() as session, session.begin():
            session.add(tf)
        return tf

    async def seed_endorsement(
        self,
        user_id: UUID,
        code: str,
        *,
        status: str = "approved",
    ) -> Endorsement:
        """Insert an Endorsement row in the test database."""
        row = Endorsement(user_id=user_id, code=code, status=status)
        async with self.session_factory() as session, session.begin():
            session.add(row)
        return row

    async def seed_submission(
        self,
        user_id: UUID,
        due_submission_id: str,
        *,
        status: str = "open",
        due_rfi_id: str | None = None,
        preset_code: str | None = None,
        is_video_id: bool = False,
    ) -> ComplianceSubmission:
        """Insert a ComplianceSubmission row in the test database."""
        row = ComplianceSubmission(
            user_id=user_id,
            due_submission_id=due_submission_id,
            due_rfi_id=due_rfi_id,
            preset_code=preset_code,
            is_video_id=is_video_id,
            status=status,
        )
        async with self.session_factory() as session, session.begin():
            session.add(row)
        return row

    async def seed_rfi(
        self,
        user_id: UUID,
        due_rfi_id: str,
        *,
        kind: str = "due_diligence",
        status: str = "requested",
        active_submission_id: str | None = None,
        preset_code: str | None = None,
        attempt_count: int = 1,
    ) -> InformationRequest:
        """Insert an InformationRequest row in the test database."""
        row = InformationRequest(
            user_id=user_id,
            due_rfi_id=due_rfi_id,
            kind=kind,
            status=status,
            active_submission_id=active_submission_id,
            preset_code=preset_code,
            attempt_count=attempt_count,
        )
        async with self.session_factory() as session, session.begin():
            session.add(row)
        return row


@pytest.fixture()
async def env(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[TestEnv]:
    """Provide an isolated async SQLAlchemy database, Settings, and DueClient per test."""
    db_url = os.environ.get("TEST_DATABASE_URL", "sqlite+aiosqlite:///:memory:")
    settings = make_test_settings(database_url=db_url)
    engine = _create_test_engine(db_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    configure_engine(engine)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    due_client = DueClient(settings)
    reset_auth_rate_limiter()

    for mod_name in _PATCHED_MODULES:
        mod = __import__(mod_name, fromlist=["*"])
        if hasattr(mod, "get_settings"):
            monkeypatch.setattr(mod, "get_settings", lambda: settings)
        if hasattr(mod, "get_due_client"):
            monkeypatch.setattr(mod, "get_due_client", lambda: due_client)

    app.dependency_overrides[get_settings] = lambda: settings
    test_env = TestEnv(
        engine=engine,
        session_factory=session_factory,
        due_client=due_client,
        settings=settings,
        monkeypatch=monkeypatch,
    )
    try:
        yield test_env
    finally:
        app.dependency_overrides.clear()
        reset_auth_rate_limiter()
        await due_client.aclose()
        await close_db()
        await engine.dispose()


@pytest.fixture()
def client(env: TestEnv) -> TestClient:
    """Return a FastAPI TestClient wired to the isolated test environment."""
    return TestClient(app)
