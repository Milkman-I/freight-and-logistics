from decimal import Decimal
from functools import lru_cache
from typing import Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_ENVS = {"dev", "development", "sandbox", "test"}
_LIVE_ENVS = {"live", "production", "prod"}
_VALID_ENVS = _DEV_ENVS | _LIVE_ENVS
_MONETARY_FIELDS = (
    "default_app_fee_amount",
    "max_transfer_usd",
    "daily_transfer_limit_usd",
)


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env.

    Supports two environment modes via ``app_env``:
    - ``dev`` (or ``development`` / ``sandbox`` / ``test``): uses Due sandbox URLs,
      ``base-sepolia`` rail, and ``DUE_DEV_*`` credentials when provided.
    - ``live`` (or ``production`` / ``prod``): uses Due live URLs,
      ``bnb`` rail, and ``DUE_LIVE_*`` credentials when provided.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "dev"
    allowed_origins: str = (
        "https://freight-logistics.xyz,https://www.freight-logistics.xyz,"
        "http://localhost:5173,http://localhost:4173"
    )

    # Native PostgreSQL & FastAPI Auth
    database_url: str = ""
    jwt_secret_key: str = ""
    jwt_access_token_ttl_minutes: int = Field(default=15, ge=1)
    jwt_refresh_token_ttl_days: int = Field(default=30, ge=1)
    password_reset_token_ttl_minutes: int = Field(default=60, ge=5)
    frontend_base_url: str = "http://localhost:5173"

    # SMTP (password reset emails)
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "noreply@freight-logistics.xyz"
    smtp_use_tls: bool = True

    # Auth rate limiting & proxy trust
    auth_rate_limit_enabled: bool = True
    auth_login_rate_limit: int = Field(default=10, ge=1)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=1)
    trusted_proxy_ips: str = "127.0.0.1,::1"

    # Due Network API & Vault credentials
    due_api_url: str = ""
    due_app_url: str = ""
    due_fx_url: str = "https://api.due.network/fx"
    due_api_key: str = ""

    due_vault_credential_id: str = ""
    due_vault_private_key_pem: str = ""

    # Optional separate dev (sandbox) and live (production) credentials
    due_dev_api_key: str = ""
    due_dev_vault_credential_id: str = ""
    due_dev_vault_private_key_pem: str = ""

    due_live_api_key: str = ""
    due_live_vault_credential_id: str = ""
    due_live_vault_private_key_pem: str = ""

    default_settlement_rail: str = ""
    default_settlement_currency: str = ""
    default_payout_rail: str = ""
    default_payout_currency: str = ""

    # Monetary fees and transfer limits (Decimal only)
    default_app_fee_bps: int = Field(default=250, ge=-1000, le=10000)
    default_app_fee_amount: Decimal = Field(
        default=Decimal("0"), ge=Decimal("0"), allow_inf_nan=False
    )
    max_transfer_usd: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), allow_inf_nan=False)
    daily_transfer_limit_usd: Decimal = Field(
        default=Decimal("0"), ge=Decimal("0"), allow_inf_nan=False
    )

    enable_sandbox_tools: bool = False
    admin_api_key: str = ""

    def _apply_due_defaults(self, *, live: bool) -> None:
        defaults = {
            "due_api_url": (
                "https://api.due.network" if live else "https://api.sandbox.due.network"
            ),
            "due_app_url": (
                "https://app.due.network" if live else "https://app.sandbox.due.network"
            ),
            "default_settlement_rail": "bnb" if live else "base-sepolia",
            "default_settlement_currency": "USDT" if live else "USDC",
            "default_payout_rail": "bnb" if live else "base-sepolia",
            "default_payout_currency": "USDT" if live else "USDC",
        }
        for field, fallback in defaults.items():
            if not getattr(self, field).strip():
                setattr(self, field, fallback)

    def _resolve_scoped_credentials(self, prefix: str) -> None:
        for field in (
            "due_api_key",
            "due_vault_credential_id",
            "due_vault_private_key_pem",
        ):
            if getattr(self, field).strip():
                continue
            scoped = getattr(self, field.replace("due_", prefix, 1))
            if scoped:
                setattr(self, field, scoped)

        self.due_vault_private_key_pem = self.due_vault_private_key_pem.replace("\\n", "\n").strip()

    @model_validator(mode="after")
    def _apply_mode_defaults(self) -> Self:
        env_name = self.app_env.strip().lower()
        if env_name not in _VALID_ENVS:
            raise ValueError(
                f"Invalid APP_ENV '{self.app_env}'. Expected one of: {sorted(_VALID_ENVS)}."
            )
        self.app_env = env_name

        for field_name in _MONETARY_FIELDS:
            value: Decimal = getattr(self, field_name)
            if not value.is_finite():
                raise ValueError(f"{field_name} must be a finite Decimal.")

        live = self.is_live
        if live and len(self.jwt_secret_key.strip()) < 32:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters in live mode.")
        if live and not self.database_url.strip():
            raise ValueError("DATABASE_URL must be configured in live mode.")

        self._apply_due_defaults(live=live)
        self._resolve_scoped_credentials("due_live_" if live else "due_dev_")

        if live:
            self.enable_sandbox_tools = False
        return self

    @property
    def is_live(self) -> bool:
        """Return True when configured for live production mode."""
        return self.app_env.strip().lower() in _LIVE_ENVS

    @property
    def is_sandbox(self) -> bool:
        """Return True when running in non-live mode against a sandbox Due URL."""
        return (not self.is_live) and ("sandbox" in self.due_api_url.lower())

    @property
    def cors_origins(self) -> list[str]:
        """Return parsed list of allowed CORS origin strings."""
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    @property
    def trusted_proxies(self) -> set[str]:
        """Return parsed set of trusted reverse-proxy IP addresses."""
        return {ip.strip() for ip in self.trusted_proxy_ips.split(",") if ip.strip()}


@lru_cache
def get_settings() -> Settings:
    """Return the cached application Settings instance."""
    return Settings()
