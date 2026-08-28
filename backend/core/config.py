from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Serebra Intelligence API"
    environment: str = "development"
    database_url: str = "sqlite:///./serebra.db"
    sql_echo: bool = False
    api_prefix: str = "/api/v1"
    collector_timeout_seconds: float = 20
    collector_max_jobs: int = 5000
    devkg_poll_interval_seconds: int = 900
    devkg_poll_pages: int = 1
    devkg_poll_limit: int = 100
    devkg_detail_concurrency: int = 5
    github_token: str | None = None
    github_api_version: str = "2026-03-10"
    github_language_concurrency: int = 5
    web_feed_max_response_bytes: int = 2_000_000

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="SEREBRA_",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
