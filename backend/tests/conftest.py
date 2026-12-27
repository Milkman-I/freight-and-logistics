import base64
import json
import os
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.clients.due import DueClient
from app.config import Settings, get_settings
from app.core.auth import CurrentUser, get_current_user
from app.core.rate_limit import reset_auth_rate_limiter
from app.core.security import generate_ec_p256_keypair
from app.db.models import Base, Profile, Recipient, Transfer, VirtualAccount, Wallet
from app.db.session import close_db, configure_engine, create_engine_from_url


def _get_fastapi_app() -> FastAPI | None:
    """Return the FastAPI app if all routers/services are currently importable."""
    try:
        from app.main import app
    except ImportError:
        return None
    return app


def make_test_settings(**overrides: Any) -> Settings:
    """Create isolated Settings for backend tests."""
    _, priv_pem, _ = generate_ec_p256_keypair()
    defaults: dict[str, Any] = {
        "_env_file": None,
        "app_env": "test",
        "database_url": "sqlite+aiosqlite:///:memory:",
        "jwt_secret_key": "test-jwt-secret-key-at-least-32-bytes-long",
        "auth_rate_limit_enabled": False,
        "due_api_url": "https://api.sandbox.due.network",
        "due_app_url": "https://app.sandbox.due.network",
        "due_fx_url": "https://api.due.network/fx",
        "due_api_key": "dk_test_123",
        "due_vault_credential_id": "passkey_test_1",
        "due_vault_private_key_pem": priv_pem,
        "default_settlement_rail": "base-sepolia",
        "default_settlement_currency": "USDC",
        "default_payout_rail": "base-sepolia",
        "default_payout_currency": "USDC",
        "max_transfer_usd": Decimal("1000"),
        "daily_transfer_limit_usd": Decimal("1500"),
        "enable_sandbox_tools": True,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def make_quote_jwt(amount: str, currency: str = "USDC", rail: str = "base-sepolia") -> str:
    """Build a synthetic unsigned quote JWT whose claims mirror Due's quote token."""
    hdr = base64.urlsafe_b64encode(b'{"alg":"EdDSA"}').rstrip(b"=").decode("utf-8")
    payload = json.dumps({"source": {"rail": rail, "currency": currency, "amount": amount}}).encode(
        "utf-8"
    )
    pld = base64.urlsafe_b64encode(payload).rstrip(b"=").decode("utf-8")
    return f"{hdr}.{pld}.sig"


@dataclass
class TestEnv:
    """Bundle of real async SQLAlchemy engine, session factory, clients, and seeding helpers."""

    __test__ = False

    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    due_client: DueClient
    settings: Settings
    _monkeypatch: pytest.MonkeyPatch = field(repr=False)

    def set_user(self, user_id: UUID, email: str = "jane@example.com") -> CurrentUser:
        """Override FastAPI get_current_user dependency for the given user."""
        cu = CurrentUser(id=user_id, email=email)
        fastapi_app = _get_fastapi_app()
        if fastapi_app is not None:
            fastapi_app.dependency_overrides[get_current_user] = lambda: cu
        return cu

    def clear_user(self) -> None:
        """Remove get_current_user dependency override."""
        fastapi_app = _get_fastapi_app()
        if fastapi_app is not None:
            fastapi_app.dependency_overrides.pop(get_current_user, None)

    async def seed_profile(
        self,
        *,
        user_id: UUID | None = None,
        email: str | None = None,
        canonical_email: str | None = None,
        password_hash: str | None = None,
        must_reset_password: bool = False,
        full_name: str = "Jane Doe",
        account_type: str | None = "individual",
        country: str | None = "US",
        category: str | None = "employed",
        due_account_id: str | None = None,
        kyc_status: str = "approved",
        tos_status: str = "accepted",
        status: str = "active",
        app_fee_bps: int = 250,
        app_fee_amount: Decimal = Decimal("0"),
    ) -> Profile:
        """Insert a Profile row into the test database and return the persisted instance."""
        uid = user_id or uuid4()
        resolved_email = email or f"user-{uid.hex[:8]}@example.com"
        resolved_canonical = (
            canonical_email if canonical_email is not None else resolved_email.strip().lower()
        )
        profile = Profile(
            id=uid,
            email=resolved_email,
            canonical_email=resolved_canonical,
            password_hash=password_hash,
            must_reset_password=must_reset_password,
            full_name=full_name,
            account_type=account_type,
            country=country,
            category=category,
            due_account_id=due_account_id,
            kyc_status=kyc_status,
            tos_status=tos_status,
            status=status,
            app_fee_bps=app_fee_bps,
            app_fee_amount=app_fee_amount,
        )
        async with self.session_factory() as session:
            session.add(profile)
            await session.commit()
            await session.refresh(profile)
        return profile

    async def seed_wallet(
        self,
        user_id: UUID,
        *,
        wallet_id: UUID | None = None,
        kind: str = "external",
        address: str | None = None,
        network_family: str = "evm",
        is_primary: bool = False,
        due_wallet_id: str | None = None,
        due_vault_key_id: str | None = None,
    ) -> Wallet:
        """Insert a Wallet row into the test database and return the persisted instance."""
        wid = wallet_id or uuid4()
        wallet = Wallet(
            id=wid,
            user_id=user_id,
            kind=kind,
            address=address or f"0x{wid.hex}",
            network_family=network_family,
            is_primary=is_primary,
            due_wallet_id=due_wallet_id,
            due_vault_key_id=due_vault_key_id,
        )
        async with self.session_factory() as session:
            session.add(wallet)
            await session.commit()
            await session.refresh(wallet)
        return wallet

    async def seed_virtual_account(
        self,
        user_id: UUID,
        *,
        va_id: UUID | None = None,
        wallet_id: UUID | None = None,
        due_va_id: str | None = None,
        due_va_key: str | None = None,
        schema_in: str = "bank_us",
        currency_in: str = "USD",
        rail_out: str = "base-sepolia",
        currency_out: str = "USDC",
        status: str = "active",
        details: dict[str, Any] | None = None,
    ) -> VirtualAccount:
        """Insert a VirtualAccount row into the test database and return the persisted instance."""
        vid = va_id or uuid4()
        va = VirtualAccount(
            id=vid,
            user_id=user_id,
            wallet_id=wallet_id,
            due_va_id=due_va_id,
            due_va_key=due_va_key or f"va_key_{vid.hex[:12]}",
            schema_in=schema_in,
            currency_in=currency_in,
            rail_out=rail_out,
            currency_out=currency_out,
            status=status,
            details=details,
        )
        async with self.session_factory() as session:
            session.add(va)
            await session.commit()
            await session.refresh(va)
        return va

    async def seed_recipient(
        self,
        user_id: UUID,
        *,
        recipient_id: UUID | None = None,
        due_recipient_id: str | None = None,
        label: str = "Test Recipient",
        schema: str = "bank_us",
        is_external: bool = True,
        is_active: bool = True,
        details: dict[str, Any] | None = None,
    ) -> Recipient:
        """Insert a Recipient row into the test database and return the persisted instance."""
        rid = recipient_id or uuid4()
        recipient = Recipient(
            id=rid,
            user_id=user_id,
            due_recipient_id=due_recipient_id or f"rcp_{rid.hex[:12]}",
            label=label,
            schema=schema,
            is_external=is_external,
            is_active=is_active,
            details=details if details is not None else {},
        )
        async with self.session_factory() as session:
            session.add(recipient)
            await session.commit()
            await session.refresh(recipient)
        return recipient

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
        usd_equivalent: Decimal | None = None,
        fee: Decimal = Decimal("0"),
        app_fee: Decimal = Decimal("0"),
    ) -> Transfer:
        """Insert a Transfer row into the test database and return the persisted instance."""
        tid = transfer_id or uuid4()
        transfer = Transfer(
            id=tid,
            user_id=user_id,
            wallet_id=wallet_id,
            recipient_id=recipient_id,
            due_transfer_id=due_transfer_id or f"tx_{tid.hex[:12]}",
            external_id=external_id,
            direction=direction,
            amount=amount,
            currency=currency,
            status=status,
            usd_equivalent=usd_equivalent,
            fee=fee,
            app_fee=app_fee,
        )
        async with self.session_factory() as session:
            session.add(transfer)
            await session.commit()
            await session.refresh(transfer)
        return transfer


@pytest.fixture()
async def env(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[TestEnv]:
    """Provide an isolated real SQLAlchemy database and DueClient across app modules."""
    database_url = os.environ.get("TEST_DATABASE_URL", "sqlite+aiosqlite:///:memory:").strip()
    test_settings = make_test_settings(database_url=database_url)
    engine = create_engine_from_url(database_url)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    configure_engine(engine)
    reset_auth_rate_limiter()
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    due_client = DueClient(test_settings)

    for mod in (
        "app.config",
        "app.clients.due",
        "app.core.auth",
        "app.core.rate_limit",
        "app.clients.vault",
        "app.db.session",
        "app.routers.auth",
        "app.routers.meta",
        "app.routers.sandbox",
        "app.services.auth",
        "app.services.meta",
        "app.services.sandbox",
        "app.services.admin",
        "app.services.fees",
        "app.services.onboarding",
        "app.services.compliance",
        "app.services.wallets",
        "app.services.virtual_accounts",
        "app.services.recipients",
        "app.services.transfers",
    ):
        try:
            module = __import__(mod, fromlist=["*"])
        except ImportError:
            continue
        if hasattr(module, "get_settings"):
            monkeypatch.setattr(module, "get_settings", lambda: test_settings)
        if hasattr(module, "get_due_client"):
            monkeypatch.setattr(module, "get_due_client", lambda: due_client)

    fastapi_app = _get_fastapi_app()
    if fastapi_app is not None:
        fastapi_app.dependency_overrides[get_settings] = lambda: test_settings
    try:
        yield TestEnv(
            engine=engine,
            session_factory=session_factory,
            due_client=due_client,
            settings=test_settings,
            _monkeypatch=monkeypatch,
        )
    finally:
        reset_auth_rate_limiter()
        if fastapi_app is not None:
            fastapi_app.dependency_overrides.clear()
        await due_client.aclose()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await close_db()
