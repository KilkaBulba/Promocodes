"""Интеграционные тесты: настоящий PostgreSQL (отдельная база promo_test на том же сервере).

Запускать внутри контейнера:  docker compose exec api pytest tests/integration -v
Если БД недоступна (например, запуск на Windows вне Docker) - тесты пропускаются.
"""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from app.adapters.db.models import Base
from app.infrastructure.config import get_settings

TEST_DB_NAME = "promo_test"


@pytest.fixture(scope="session")
def pg_engine():
    try:
        settings = get_settings()
    except Exception as exc:  # нет .env / переменных окружения
        pytest.skip(f"Настройки БД не заданы: {exc}")

    server_url = make_url(settings.database_url)
    admin_engine = create_engine(server_url, isolation_level="AUTOCOMMIT")
    try:
        with admin_engine.connect() as connection:
            exists = connection.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": TEST_DB_NAME}
            ).scalar()
            if not exists:
                connection.execute(text(f'CREATE DATABASE "{TEST_DB_NAME}"'))
    except OperationalError as exc:
        pytest.skip(f"PostgreSQL недоступен ({server_url.host}): запустите тесты внутри контейнера api. {exc.orig}")
    finally:
        admin_engine.dispose()

    engine = create_engine(server_url.set(database=TEST_DB_NAME), pool_size=30, max_overflow=0)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture(scope="session")
def session_factory(pg_engine):
    return sessionmaker(bind=pg_engine, autoflush=False, expire_on_commit=False)


@pytest.fixture(autouse=True)
def clean_db(pg_engine):
    with pg_engine.begin() as connection:
        connection.execute(text("TRUNCATE users, campaigns, promo_codes, redemptions RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
def session(session_factory):
    with session_factory() as db_session:
        yield db_session
        db_session.rollback()


