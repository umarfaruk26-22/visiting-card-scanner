"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List, Optional
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Centralized configuration using .env and environment variables."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Smart Visiting Card Scanner"
    APP_ENV: str = "development"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    CORS_ORIGINS: str = "http://localhost:8000,http://127.0.0.1:8000"

    SECRET_KEY: str = "dev-insecure-fallback-change-me"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 720
    SECURE_COOKIES: bool = False

    DEFAULT_ADMIN_USERNAME: str = "admin"
    DEFAULT_ADMIN_EMAIL: str = "admin@cardscanner.local"
    DEFAULT_ADMIN_PASSWORD: str = "Admin@12345"
    DEFAULT_ADMIN_NAME: str = "System Administrator"

    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = ""
    DB_NAME: str = "visiting_card_scanner"

    UPLOAD_DIR: str = "backend/uploads"
    MAX_UPLOAD_MB: int = 15
    BLUR_THRESHOLD: float = 85.0
    MIN_IMAGE_WIDTH: int = 400
    MIN_IMAGE_HEIGHT: int = 250

    OCR_LANG: str = "en"
    OCR_VERSION: Optional[str] = None
    OCR_USE_DOC_ORIENTATION: bool = True
    OCR_USE_TEXTLINE_ORIENTATION: bool = True
    PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK: str = "True"

    @property
    def upload_path(self) -> Path:
        p = Path(self.UPLOAD_DIR)
        if not p.is_absolute():
            p = BASE_DIR / p
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def database_url(self) -> str:
        user = quote_plus(self.DB_USER)
        password = quote_plus(self.DB_PASSWORD)
        auth = f"{user}:{password}" if self.DB_PASSWORD else user
        return (
            f"mysql+pymysql://{auth}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
            "?charset=utf8mb4"
        )

    @property
    def server_url_without_db(self) -> str:
        user = quote_plus(self.DB_USER)
        password = quote_plus(self.DB_PASSWORD)
        auth = f"{user}:{password}" if self.DB_PASSWORD else user
        return f"mysql+pymysql://{auth}@{self.DB_HOST}:{self.DB_PORT}/?charset=utf8mb4"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
