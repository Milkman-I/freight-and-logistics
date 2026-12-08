from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_ENVS = {"dev", "development", "sandbox", "test"}
_LIVE_ENVS = {"live", "production", "prod"}
_VALID_ENVS = _DEV_ENVS | _LIVE_ENVS


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env.

    Supports two environment modes via ``app_env``:
    - ``dev`` (or ``development`` / ``sandbox`` / ``test``): uses Due sandbox URLs,
      ``base-sepolia`` rail, and ``DUE_DEV_*`` credentials when provided.
    - ``live`` (or ``production`` / ``prod``): uses Due live URLs,
      ``base`` rail, and ``DUE_LIVE_*`` credentials when provided.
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

    supabase_url: str = ""
    supabase_service_role_key: str = ""

    due_api_url: str = ""
    due_app_url: str = ""
    due_fx_url: str = "https://api.due.network/fx"
    due_api_key: str = ""

    due_vault_credential_id: str = ""
    due_vault_private_key_pem: str = ""
    due_webhook_public_key_pem: str = ""
    due_webhook_public_url: str = ""

    # Optional separate dev (sandbox) and live (production) credentials
    due_dev_api_key: str = ""
    due_dev_vault_credential_id: str = ""
    due_dev_vault_private_key_pem: str = ""
    due_dev_webhook_public_key_pem: str = ""
    due_dev_webhook_public_url: str = ""

    due_live_api_key: str = ""
    due_live_vault_credential_id: str = ""
    due_live_vault_private_key_pem: str = ""
    due_live_webhook_public_key_pem: str = ""
    due_live_webhook_public_url: str = ""

    default_settlement_rail: str = ""
    default_app_fee_bps: int = 250
    default_app_fee_amount: float = 0.0
    max_transfer_usd: float = 0.0
    daily_transfer_limit_usd: float = 0.0
    enable_sandbox_tools: bool = False
    admin_api_key: str = ""
    admin_emails: str = ""

    @property
    def is_live(self) -> bool:
        """Return True when configured for live production mode."""
        return self.app_env.strip().lower() in _LIVE_ENVS

    @model_validator(mode="after")
    def _apply_mode_defaults(self) -> "Settings":
        env_name = self.app_env.strip().lower()
        if env_name not in _VALID_ENVS:
            raise ValueError(
                f"Invalid APP_ENV '{self.app_env}'. Expected one of: {sorted(_VALID_ENVS)}."
            )
        self.app_env = env_name

        live = self.is_live
        prefix = "due_live_" if live else "due_dev_"

        if not self.due_api_url.strip():
            self.due_api_url = (
                "https://api.due.network" if live else "https://api.sandbox.due.network"
            )
        if not self.due_app_url.strip():
            self.due_app_url = (
                "https://app.due.network" if live else "https://app.sandbox.due.network"
            )
        if not self.default_settlement_rail.strip():
            self.default_settlement_rail = "base" if live else "base-sepolia"

        for field in (
            "due_api_key",
            "due_vault_credential_id",
            "due_vault_private_key_pem",
            "due_webhook_public_key_pem",
            "due_webhook_public_url",
        ):
            if getattr(self, field).strip():
                continue
            scoped = getattr(self, field.replace("due_", prefix, 1))
            if scoped:
                setattr(self, field, scoped)

        self.due_vault_private_key_pem = self.due_vault_private_key_pem.replace("\\n", "\n").strip()
        self.due_webhook_public_key_pem = self.due_webhook_public_key_pem.replace(
            "\\n", "\n"
        ).strip()

        if live:
            self.enable_sandbox_tools = False
        return self

    @property
    def cors_origins(self) -> list[str]:
        """Return parsed list of allowed CORS origin strings."""
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    @property
    def is_sandbox(self) -> bool:
        """Return True when running in non-live mode against a sandbox Due URL."""
        return (not self.is_live) and ("sandbox" in self.due_api_url.lower())

    @property
    def admin_email_set(self) -> set[str]:
        """Return lowercase set of configured admin email addresses."""
        return {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}


@lru_cache
def get_settings() -> Settings:
    """Return the cached application Settings instance."""
    return Settings()
