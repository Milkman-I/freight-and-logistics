import base64
import copy
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from postgrest.exceptions import APIError
from supabase_auth.errors import AuthApiError

from app.clients.due import DueClient
from app.clients.supabase import SupabaseClient
from app.config import Settings, get_settings
from app.core.auth import CurrentUser, get_current_user
from app.core.security import generate_ec_p256_keypair
from app.main import app


@dataclass
class FakeResult:
    """Minimal mimic of PostgREST response object."""

    data: Any
    count: int | None = None


class FakeQuery:
    """In-memory async mimic of Supabase PostgREST query builder."""

    def __init__(self, store: dict[str, list[dict[str, Any]]], table: str, on_execute: Callable[[str, str], None] | None = None) -> None:
        self._store = store
        self._table = table
        self._on_execute = on_execute
        self._filters: list[tuple[str, str, Any]] = []
        self._op = "select"
        self._payload: Any = None
        self._on_conflict: str | None = None
        self._maybe_single = False
        self._count_exact = False
        self._order_col: str | None = None
        self._order_desc = False
        self._limit: int | None = None

    def select(self, _cols: str = "*", count: str | None = None) -> "FakeQuery":
        self._op = "select"
        self._count_exact = count == "exact"
        return self

    def insert(self, payload: dict[str, Any]) -> "FakeQuery":
        self._op = "insert"
        self._payload = copy.deepcopy(payload)
        return self

    def update(self, payload: dict[str, Any]) -> "FakeQuery":
        self._op = "update"
        self._payload = copy.deepcopy(payload)
        return self

    def upsert(self, payload: dict[str, Any], on_conflict: str | None = None) -> "FakeQuery":
        self._op = "upsert"
        self._payload = copy.deepcopy(payload)
        self._on_conflict = on_conflict
        return self

    def eq(self, col: str, val: Any) -> "FakeQuery":
        self._filters.append(("eq", col, val))
        return self

    def neq(self, col: str, val: Any) -> "FakeQuery":
        self._filters.append(("neq", col, val))
        return self

    def in_(self, col: str, vals: list[Any]) -> "FakeQuery":
        self._filters.append(("in", col, set(vals)))
        return self

    def gte(self, col: str, val: Any) -> "FakeQuery":
        self._filters.append(("gte", col, val))
        return self

    def order(self, col: str, desc: bool = False) -> "FakeQuery":
        self._order_col = col
        self._order_desc = desc
        return self

    def limit(self, n: int) -> "FakeQuery":
        self._limit = n
        return self

    def maybe_single(self) -> "FakeQuery":
        self._maybe_single = True
        return self

    def _matches(self, row: dict[str, Any]) -> bool:
        for op, col, val in self._filters:
            rv = row.get(col)
            if op == "eq" and rv != val:
                return False
            if op == "neq" and rv == val:
                return False
            if op == "in" and rv not in val:
                return False
            if op == "gte" and (rv is None or str(rv) < str(val)):
                return False
        return True

    async def execute(self) -> FakeResult:
        if self._on_execute is not None:
            self._on_execute(self._table, self._op)

        rows = self._store.setdefault(self._table, [])
        if self._op == "select":
            matched = [copy.deepcopy(r) for r in rows if self._matches(r)]
            if self._order_col:
                matched.sort(
                    key=lambda r: str(r.get(self._order_col) or ""),
                    reverse=self._order_desc,
                )
            if self._limit is not None:
                matched = matched[: self._limit]
            if self._maybe_single:
                if len(matched) > 1:
                    raise APIError(
                        {
                            "message": "JSON object requested, multiple (or no) rows returned",
                            "code": "PGRST116",
                        }
                    )
                return FakeResult(data=matched[0] if matched else None)
            return FakeResult(data=matched, count=len(matched) if self._count_exact else None)

        if self._op == "insert":
            new_row = copy.deepcopy(self._payload)
            new_row.setdefault("id", f"{self._table}_{len(rows) + 1}")
            new_row.setdefault("created_at", datetime.now(UTC).isoformat())
            rows.append(new_row)
            return FakeResult(data=[copy.deepcopy(new_row)])

        if self._op == "update":
            updated: list[dict[str, Any]] = []
            for row in rows:
                if self._matches(row):
                    row.update(copy.deepcopy(self._payload))
                    updated.append(copy.deepcopy(row))
            return FakeResult(data=updated)

        if self._op == "upsert":
            keys = [k.strip() for k in (self._on_conflict or "").split(",") if k.strip()]
            existing = None
            if keys:
                for row in rows:
                    if all(row.get(k) == self._payload.get(k) for k in keys):
                        existing = row
                        break
            if existing is not None:
                existing.update(copy.deepcopy(self._payload))
                return FakeResult(data=[copy.deepcopy(existing)])
            new_row = copy.deepcopy(self._payload)
            new_row.setdefault("id", f"{self._table}_{len(rows) + 1}")
            new_row.setdefault("created_at", datetime.now(UTC).isoformat())
            rows.append(new_row)
            return FakeResult(data=[copy.deepcopy(new_row)])

        return FakeResult(data=[])


class FakeAuth:
    """In-memory async mimic of Supabase Auth client."""

    def __init__(self) -> None:
        self.tokens: dict[str, Any] = {}

    async def get_user(self, token: str) -> Any:
        if token not in self.tokens:
            raise AuthApiError("Invalid or expired session token.", 401, None)
        entry = self.tokens[token]
        if isinstance(entry, Exception):
            raise entry
        return entry


class FakeSupabase:
    """In-memory async Supabase client for tests."""

    def __init__(self, store: dict[str, list[dict[str, Any]]]) -> None:
        self._store = store
        self.auth = FakeAuth()
        self.on_execute: Callable[[str, str], None] | None = None

    def table(self, name: str) -> FakeQuery:
        return FakeQuery(self._store, name, on_execute=self.on_execute)


def make_test_settings(**overrides: Any) -> tuple[Settings, Ed25519PrivateKey]:
    """Create isolated Settings plus an Ed25519 webhook signing key."""
    _, priv_pem, _ = generate_ec_p256_keypair()
    wh_priv = Ed25519PrivateKey.generate()
    wh_pub_pem = (
        wh_priv.public_key()
        .public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("utf-8")
    )
    defaults: dict[str, Any] = {
        "_env_file": None,
        "app_env": "test",
        "supabase_url": "https://test.supabase.co",
        "supabase_service_role_key": "sb_test_service_key",
        "due_api_url": "https://api.sandbox.due.network",
        "due_app_url": "https://app.sandbox.due.network",
        "due_fx_url": "https://api.due.network/fx",
        "due_api_key": "dk_test_123",
        "due_vault_credential_id": "passkey_test_1",
        "due_vault_private_key_pem": priv_pem,
        "due_webhook_public_key_pem": wh_pub_pem,
        "default_settlement_rail": "base-sepolia",
        "max_transfer_usd": 1000.0,
        "daily_transfer_limit_usd": 1500.0,
        "enable_sandbox_tools": True,
    }
    defaults.update(overrides)
    return Settings(**defaults), wh_priv


def sign_webhook(wh_priv: Ed25519PrivateKey, event: dict[str, Any]) -> tuple[bytes, str]:
    """Serialize event JSON and sign with Ed25519 private key."""
    raw = json.dumps(event).encode("utf-8")
    return raw, wh_priv.sign(raw).hex()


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
    """Bundle of in-memory DB, clients, settings, and helpers for tests."""

    store: dict[str, list[dict[str, Any]]]
    fake_db: FakeSupabase
    sb_client: SupabaseClient
    due_client: DueClient
    wh_priv: Ed25519PrivateKey
    settings: Settings
    _monkeypatch: Any = field(repr=False)

    def set_user(self, user_id: str = "user-1", email: str = "jane@example.com") -> CurrentUser:
        """Override FastAPI get_current_user dependency for the given user."""
        cu = CurrentUser(id=user_id, email=email)
        app.dependency_overrides[get_current_user] = lambda: cu
        return cu

    def clear_user(self) -> None:
        """Remove get_current_user dependency override."""
        app.dependency_overrides.pop(get_current_user, None)

    def seed_profile(
        self,
        *,
        user_id: str = "user-1",
        email: str = "jane@example.com",
        due_account_id: str | None = "acct_due_1",
        kyc_status: str = "approved",
        tos_status: str = "accepted",
        status: str = "active",
        account_type: str = "individual",
        country: str = "US",
        category: str = "employed",
    ) -> dict[str, Any]:
        """Insert or update a profile row in the in-memory store."""
        row = {
            "id": user_id,
            "email": email,
            "full_name": "Jane Doe",
            "account_type": account_type,
            "country": country,
            "category": category,
            "due_account_id": due_account_id,
            "kyc_status": kyc_status,
            "tos_status": tos_status,
            "status": status,
        }
        profiles = self.store.setdefault("profiles", [])
        for idx, existing in enumerate(profiles):
            if existing.get("id") == user_id:
                profiles[idx] = row
                return row
        profiles.append(row)
        return row


@pytest.fixture()
def env(monkeypatch: pytest.MonkeyPatch):
    """Provide isolated in-memory Supabase and DueClient mocks across all app modules."""
    test_settings, wh_priv = make_test_settings()
    store: dict[str, list[dict[str, Any]]] = {
        "profiles": [
            {
                "id": "user-1",
                "email": "jane@example.com",
                "full_name": "Jane Doe",
                "kyc_status": "not_started",
                "tos_status": "pending",
                "due_account_id": None,
                "status": "active",
            }
        ],
        "wallets": [],
        "endorsements": [],
        "information_requests": [],
        "compliance_submissions": [],
        "virtual_accounts": [],
        "recipients": [],
        "transfers": [],
        "webhook_events": [],
    }
    fake_db = FakeSupabase(store)
    sb_client = SupabaseClient(test_settings, client=fake_db)  # type: ignore[arg-type]
    due_client = DueClient(test_settings)

    for mod in (
        "app.config",
        "app.clients.due",
        "app.clients.supabase",
        "app.core.auth",
        "app.clients.vault",
        "app.db.compliance",
        "app.db.profiles",
        "app.db.recipients",
        "app.db.transfers",
        "app.db.virtual_accounts",
        "app.db.wallets",
        "app.db.webhooks",
        "app.routers.meta",
        "app.routers.sandbox",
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
        "app.services.webhooks",
    ):
        module = __import__(mod, fromlist=["*"])
        if hasattr(module, "get_settings"):
            monkeypatch.setattr(module, "get_settings", lambda: test_settings)
        if hasattr(module, "get_supabase_client"):
            monkeypatch.setattr(module, "get_supabase_client", lambda: sb_client)
        if hasattr(module, "get_due_client"):
            monkeypatch.setattr(module, "get_due_client", lambda: due_client)

    app.dependency_overrides[get_settings] = lambda: test_settings
    yield TestEnv(
        store=store,
        fake_db=fake_db,
        sb_client=sb_client,
        due_client=due_client,
        wh_priv=wh_priv,
        settings=test_settings,
        _monkeypatch=monkeypatch,
    )
    app.dependency_overrides.clear()
