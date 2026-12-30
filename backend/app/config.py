import logging
from decimal import Decimal
from functools import lru_cache
from typing import Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

_DEV_ENVS = {"dev", "development", "sandbox", "test"}
_LIVE_ENVS = {"live", "production", "prod"}
_VALID_ENVS = _DEV_ENVS | _LIVE_ENVS
_MONETARY_FIELDS = (
    "max_transfer_usd",
    "daily_transfer_limit_usd",
)


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- 1. App & CORS ---
    app_env: str = "dev"
    allowed_origins: str = (
        "https://freight-logistics.xyz,https://www.freight-logistics.xyz,"
        "http://localhost:5173,http://localhost:4173"
    )

    # --- 2. PostgreSQL & Connection Pool ---
    database_url: str = ""
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_recycle_seconds: int = Field(default=1800, ge=60, le=86400)
    db_command_timeout_seconds: int = Field(default=30, ge=1, le=300)

    # --- 3. Auth, JWT & Rate Limiting ---
    jwt_secret_key: str = ""
    jwt_access_token_ttl_minutes: int = Field(default=15, ge=1)
    jwt_refresh_token_ttl_days: int = Field(default=30, ge=1)
    password_reset_token_ttl_minutes: int = Field(default=60, ge=5)
    frontend_base_url: str = "http://localhost:5173"
    auth_rate_limit_enabled: bool = True
    auth_login_rate_limit: int = Field(default=10, ge=1)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=1)
    rate_limit_max_buckets: int = Field(default=16384, ge=64, le=1_000_000)
    trusted_proxy_ips: str = "127.0.0.1,::1"

    # --- 4. SMTP (Password Reset Emails) ---
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "noreply@freight-logistics.xyz"
    smtp_use_tls: bool = True
    smtp_timeout_seconds: float = Field(default=15.0, ge=1.0, le=120.0)

    # --- 5. Due Network API & Credentials ---
    due_api_url: str = ""
    due_app_url: str = ""
    due_fx_url: str = "https://api.due.network/fx"
    due_api_key: str = ""
    due_dev_api_key: str = ""
    due_live_api_key: str = ""
    due_http_timeout_seconds: float = Field(default=30.0, ge=1.0, le=180.0)
    due_http_connect_timeout_seconds: float = Field(default=10.0, ge=1.0, le=60.0)

    # --- 6. Webhooks, Background Workers & Retention ---
    due_webhook_public_key_pem: str = ""
    due_dev_webhook_public_key_pem: str = ""
    due_live_webhook_public_key_pem: str = ""
    due_webhook_endpoint_id: str = ""
    due_dev_webhook_endpoint_id: str = ""
    due_live_webhook_endpoint_id: str = ""
    webhook_max_body_bytes: int = Field(default=1_048_576, ge=1024, le=10_485_760)
    webhook_inflight_stale_seconds: int = Field(default=60, ge=5, le=3600)
    reconciliation_interval_seconds: int = Field(default=300, ge=0)
    webhook_retry_max_age_hours: int = Field(default=24, ge=1, le=720)
    webhook_retry_max_attempts: int = Field(default=5, ge=1, le=50)
    transfer_sweep_batch_size: int = Field(default=100, ge=1, le=1000)
    transfer_sweep_max_rows_per_pass: int = Field(default=500, ge=1, le=10000)
    auth_token_retention_days: int = Field(default=7, ge=1, le=365)
    webhook_event_retention_days: int = Field(default=30, ge=1, le=365)
    drift_check_interval_seconds: int = Field(default=1800, ge=0)
    drift_check_batch_size: int = Field(default=100, ge=1, le=1000)
    drift_check_pace_seconds: float = Field(default=0.2, ge=0.0, le=30.0)

    # --- 7. Metadata Cache ---
    meta_catalog_cache_ttl_seconds: float = Field(default=600.0, ge=0.0, le=86400.0)
    meta_channels_cache_ttl_seconds: float = Field(default=300.0, ge=0.0, le=86400.0)
    meta_fx_cache_ttl_seconds: float = Field(default=30.0, ge=0.0, le=3600.0)
    meta_cache_max_entries: int = Field(default=256, ge=16, le=10000)

    # --- 8. Settlement, Payouts, Fees & Transfer Limits ---
    default_settlement_rail: str = ""
    default_settlement_currency: str = ""
    default_payout_rail: str = ""
    default_payout_currency: str = ""
    default_app_fee_bps: int = Field(default=250, ge=-1000, le=10000)
    max_transfer_usd: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), allow_inf_nan=False)
    daily_transfer_limit_usd: Decimal = Field(
        default=Decimal("0"), ge=Decimal("0"), allow_inf_nan=False
    )

    # --- 9. Admin & Sandbox ---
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
            "default_settlement_rail": "avalanche" if live else "base-sepolia",
            "default_settlement_currency": "USDC",
            "default_payout_rail": "bnb" if live else "base-sepolia",
            "default_payout_currency": "USDT" if live else "USDC",
        }
        for field, fallback in defaults.items():
            if not getattr(self, field).strip():
                setattr(self, field, fallback)

    def _resolve_scoped_credentials(self, prefix: str) -> None:
        if not self.due_api_key.strip():
            scoped = getattr(self, f"{prefix}api_key")
            if scoped:
                self.due_api_key = scoped
        if not self.due_webhook_public_key_pem.strip():
            scoped_pem = getattr(self, f"{prefix}webhook_public_key_pem")
            if scoped_pem:
                self.due_webhook_public_key_pem = scoped_pem
        if not self.due_webhook_endpoint_id.strip():
            scoped_endpoint = getattr(self, f"{prefix}webhook_endpoint_id")
            if scoped_endpoint:
                self.due_webhook_endpoint_id = scoped_endpoint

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
        self._apply_due_defaults(live=live)
        self._resolve_scoped_credentials("due_live_" if live else "due_dev_")

        if self.app_env == "test":
            if "reconciliation_interval_seconds" not in self.model_fields_set:
                self.reconciliation_interval_seconds = 0
            if "drift_check_interval_seconds" not in self.model_fields_set:
                self.drift_check_interval_seconds = 0

        if live:
            if len(self.jwt_secret_key.strip()) < 32:
                raise ValueError("JWT_SECRET_KEY must be at least 32 characters in live mode.")
            if not self.database_url.strip():
                raise ValueError("DATABASE_URL must be configured in live mode.")
            if not self.due_api_key.strip():
                raise ValueError("DUE_API_KEY (or DUE_LIVE_API_KEY) must be set in live mode.")
            if not self.due_webhook_public_key_pem.strip():
                raise ValueError(
                    "DUE_WEBHOOK_PUBLIC_KEY_PEM (or DUE_LIVE_WEBHOOK_PUBLIC_KEY_PEM) "
                    "must be set in live mode."
                )
            if len(self.admin_api_key.strip()) < 16:
                raise ValueError("ADMIN_API_KEY must be at least 16 characters in live mode.")
            if not self.due_webhook_endpoint_id.strip():
                logger.warning(
                    "DUE_WEBHOOK_ENDPOINT_ID is not set in live mode; "
                    "failed webhook delivery retries are disabled."
                )
            if not self.smtp_host.strip():
                logger.warning(
                    "SMTP_HOST is not set in live mode; password reset emails will not be sent."
                )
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
