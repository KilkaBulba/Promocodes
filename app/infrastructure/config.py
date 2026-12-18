"""Единая точка конфигурации приложения (слой Infrastructure).

Значения берутся из переменных окружения и/или файла .env (см. .env.example).
Внутренние слои (domain, use_cases, adapters) этот модуль НЕ импортируют:
нужные им значения передаются снаружи через конструкторы.
"""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # в .env лежат ещё POSTGRES_* - они нужны только контейнеру db
    )

    # База данных
    database_url: str

    # JWT
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60

    # Администратор для scripts/seed.py
    admin_email: str = "admin@example.com"
    admin_password: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()


