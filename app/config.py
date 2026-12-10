"""
Конфигурация приложения «Гастрономия Коми»
"""
from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

# Корень проекта
BASE_DIR = Path(__file__).resolve().parent.parent

# Загружаем .env
load_dotenv(BASE_DIR / ".env")


class Settings:
    # База данных (OpenServer по умолчанию)
    DB_HOST: str = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT: int = int(os.getenv("DB_PORT", "3306"))
    DB_USER: str = os.getenv("DB_USER", "root")
    DB_PASSWORD: str = os.getenv("DB_PASSWORD", "")
    DB_NAME: str = os.getenv("DB_NAME", "komi_gastronomiya")

    # SQLAlchemy URL
    @property
    def DATABASE_URL(self) -> str:
        pwd = self.DB_PASSWORD
        auth = f"{self.DB_USER}:{pwd}@" if pwd else f"{self.DB_USER}@"
        return f"mysql+pymysql://{auth}{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?charset=utf8mb4"

    # Безопасность
    APP_SECRET_KEY: str = os.getenv("APP_SECRET_KEY", "dev-secret-change-me-please-32chars")
    DEBUG: bool = os.getenv("DEBUG", "true").lower() in ("1", "true", "yes")

    # Кеш
    CACHE_TTL_SECONDS: int = int(os.getenv("CACHE_TTL_SECONDS", "3600"))

    # Внешние API
    TWOGIS_API_KEY: str = os.getenv("TWOGIS_API_KEY", "")
    YOUTUBE_API_KEY: str = os.getenv("YOUTUBE_API_KEY", "")

    # Пути
    UI_DIR = BASE_DIR / "app" / "ui"
    DATA_DIR = BASE_DIR / "data"
    LOGS_DIR = BASE_DIR / "logs"

    # Создаём папки при необходимости
    LOGS_DIR.mkdir(exist_ok=True)
    DATA_DIR.mkdir(exist_ok=True)


settings = Settings()
