from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    allowed_origins: str = (
        "https://freight-logistics.xyz,https://www.freight-logistics.xyz,"
        "http://localhost:5173,http://localhost:4173"
    )

    supabase_url: str = ""
    supabase_service_role_key: str = ""

    due_api_url: str = "https://api.due.network"
    due_app_url: str = "https://app.due.network"
    due_fx_url: str = "https://api.due.network/fx"
    due_api_key: str = ""

    due_vault_credential_id: str = ""
    due_vault_private_key_pem: str = ""
    due_webhook_public_key_pem: str = ""
    due_webhook_public_url: str = ""

    default_settlement_rail: str = "base"
    default_app_fee_bps: int = 0
    default_app_fee_amount: float = 0.0
    max_transfer_usd: float = 10000.0
    daily_transfer_limit_usd: float = 25000.0
    enable_sandbox_tools: bool = False

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def is_sandbox(self) -> bool:
        return "sandbox" in self.due_api_url.lower()

    @property
    def vault_private_key_pem_normalized(self) -> str:
        return self.due_vault_private_key_pem.replace("\\n", "\n").strip()

    @property
    def webhook_public_key_pem_normalized(self) -> str:
        return self.due_webhook_public_key_pem.replace("\\n", "\n").strip()


@lru_cache
def get_settings() -> Settings:
    return Settings()
