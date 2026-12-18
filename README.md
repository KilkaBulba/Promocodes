# Promo Code Service

Сервер выдачи, проверки и активации промокодов. Python 3.12, FastAPI, PostgreSQL,
архитектура - Чистая архитектура (Entities -> Use Cases -> Adapters -> Infrastructure).

## Запуск

```powershell
Copy-Item .env.example .env      # затем поправьте значения в .env
docker compose up --build -d
docker compose exec api python -m scripts.seed --demo    # администратор + демо-данные
```

- Swagger: http://localhost:8000/docs (кнопка Authorize: email и пароль из .env)
- Проверка: http://localhost:8000/health  ->  `{"status":"ok","db":"up"}`
- PostgreSQL для DBeaver: `localhost:5433`, база `promo_db`, пользователь `promo`

## Миграции (Alembic)

```powershell
docker compose exec api alembic revision --autogenerate -m "описание"   # создать миграцию по моделям
docker compose exec api alembic upgrade head                            # применить (контейнер делает это при старте)
```

## Тесты

```powershell
pytest tests/unit tests/api            # быстрые, без БД (в venv на Windows)
docker compose exec api pytest -v      # все, включая интеграционные на PostgreSQL
```

## Структура

```
app/
  domain/          # сущности, правила, ошибки, контракты репозиториев (без зависимостей)
  use_cases/       # сценарии: регистрация, кампании, генерация, проверка, активация, отзыв, статистика
  adapters/
    db/            # модели SQLAlchemy и репозитории
    auth/          # bcrypt и JWT
    api/           # роутеры, схемы, обработчики ошибок, заглушки зависимостей
  infrastructure/  # конфиг, подключение к БД, composition root (сборка зависимостей и приложения)
tests/             # unit, api (фейки вместо БД), integration (PostgreSQL)
scripts/           # seed.py
alembic/           # миграции
```

Правило зависимостей: импорты идут только внутрь
(infrastructure -> adapters -> use_cases -> domain).

## API

| Метод и путь | Кто | Назначение |
|---|---|---|
| POST /auth/register | все | регистрация клиента |
| POST /auth/login | все | получение JWT |
| GET /auth/me | авторизованные | текущий пользователь |
| POST /campaigns | админ | создать кампанию |
| GET /campaigns | админ | мои кампании |
| POST /campaigns/{id}/codes | админ | сгенерировать коды |
| GET /campaigns/{id}/stats | админ | статистика кампании |
| GET /promo-codes?campaign_id= | админ | список кодов (фильтры status, limit, offset) |
| GET /promo-codes/{code}?amount= | авторизованные | проверить код без активации |
| POST /promo-codes/{code}/redeem | авторизованные | активировать код |
| POST /promo-codes/{id}/revoke | админ | отозвать код |

Ошибки всегда в формате `{"code": "...", "message": "..."}`.


