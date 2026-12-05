"""Application configuration settings."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_ARTIFACTS_DIR = Path(__file__).resolve().parents[2] / "artifacts"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LAD_", extra="ignore")

    app_name: str = "Log Anomaly Detection Service"
    artifacts_dir: Path = DEFAULT_ARTIFACTS_DIR
    max_upload_bytes: int = 20 * 1024 * 1024  # 20 MB (FR1)
    allowed_extensions: tuple[str, ...] = (".log", ".txt")
    cors_origins: str = "*"

    @property
    def cors_origin_list(self) -> list[str]:
        if self.cors_origins.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()

