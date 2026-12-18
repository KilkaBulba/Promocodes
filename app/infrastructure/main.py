"""Composition root: здесь собирается приложение (слой Infrastructure).

Запуск:  uvicorn app.infrastructure.main:app
Swagger: http://localhost:8000/docs
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.adapters.api.errors import register_error_handlers
from app.adapters.api.routers import auth, campaigns, promo_codes
from app.infrastructure.database import get_engine
from app.infrastructure.dependencies import build_dependency_overrides


def create_app() -> FastAPI:
    app = FastAPI(
        title="Promo Code Service",
        description="Сервер выдачи, проверки и активации промокодов (Чистая архитектура).",
        version="1.0.0",
    )

    # Подставляем реальные реализации вместо заглушек из adapters (тесты переопределяют их фейками)
    app.dependency_overrides.update(build_dependency_overrides())
    register_error_handlers(app)

    app.include_router(auth.router)
    app.include_router(campaigns.router)
    app.include_router(promo_codes.router)

    @app.get("/health", tags=["service"])
    def health() -> JSONResponse:
        """Проверка живости сервиса и доступности БД."""
        try:
            with get_engine().connect() as connection:
                connection.execute(text("SELECT 1"))
        except Exception:
            return JSONResponse(status_code=503, content={"status": "degraded", "db": "down"})
        return JSONResponse(content={"status": "ok", "db": "up"})

    return app


app = create_app()


