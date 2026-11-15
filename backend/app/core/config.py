from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Arquiplanet Costos"
    api_prefix: str = "/api/v1"
    database_url: str = Field(
        default="postgresql+psycopg://arquiplanet:arquiplanet_local@localhost:5432/arquiplanet"
    )
    cors_origins: str = "http://localhost:5173"
    document_storage_root: str = "/data/project-files"
    document_max_file_bytes: int = 2_147_483_648
    document_trash_retention_days: int = 30
    document_zip_max_selection: int = 2_000
    document_zip_max_revisions: int = 5_000
    document_zip_max_bytes: int = 8 * 1024 * 1024 * 1024

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
