from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Counselor Call Analysis"
    database_url: str = "sqlite:///./data/app.db"
    jwt_secret: str = "dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7

    storage_dir: str = "./data/audio"
    ai_provider: str = "mock"  # mock | gemini | qwen_omni | gpt5_mini

    # Gemini API configuration (single model - .env only)
    gemini_api_key: str = Field(
        default="", alias="GEMINI_API_KEY"
    )
    gemini_model: str = Field(
        default="gemini-3.5-flash-lite", alias="GEMINI_MODEL"
    )
    ai_timeout_seconds: int = 900

    # Pipeline settings
    pipeline_interval_hours: int = 3
    pipeline_scheduler: bool = True
    retention_days: int = 90

    cors_origins: str = "*"

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip]


def get_settings() -> Settings:
    return Settings()