from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class BotSettings(BaseSettings):
    """Configuration for the F&L Fee Admin Telegram Bot."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    telegram_bot_token: str = ""
    telegram_allowed_user_ids: str = "286806475,8409672611,5922700968,1467849910"
    admin_api_base_url: str = "https://api.freight-logistics.xyz"
    admin_api_key: str = ""

    @property
    def allowed_user_ids(self) -> set[int]:
        """Parse comma-separated Telegram numeric user IDs."""
        ids: set[int] = set()
        for raw in self.telegram_allowed_user_ids.split(","):
            val = raw.strip()
            if val.isdigit():
                ids.add(int(val))
        return ids


@lru_cache
def get_bot_settings() -> BotSettings:
    """Return cached BotSettings instance."""
    return BotSettings()
