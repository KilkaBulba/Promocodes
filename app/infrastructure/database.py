"""Подключение к БД: engine и фабрика сессий (слой Infrastructure).

Только подключение - никаких моделей и запросов.
Engine создаётся лениво, поэтому импорт модуля не требует работающей БД
(это важно для тестов).
"""
from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.config import get_settings


@lru_cache
def get_engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True)


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """Одна сессия = одна транзакция на запрос.

    Успех -> commit, исключение -> rollback. Используется как FastAPI-зависимость
    (см. dependencies на этапе 5) и в скриптах.

    Важно: commit здесь выполняется в exit-части зависимости. В FastAPI 0.115.x
    она отрабатывает ДО отправки ответа клиенту, поэтому ошибка commit превратится
    в 500, а не потеряется. Версия FastAPI закреплена в requirements.txt.
    """
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


