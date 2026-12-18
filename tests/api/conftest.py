"""Окружение API-тестов: настоящий FastAPI + фейковые репозитории вместо БД."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.adapters.api import dependencies as deps
from app.adapters.auth.security import JwtService
from app.domain.value_objects import Role
from app.infrastructure.main import create_app
from tests.fakes import Env

PASSWORD = "Password123"


class Api:
    def __init__(self) -> None:
        self.env = Env()
        self.jwt = JwtService("api-test-secret-key-0123456789-abcdef", "HS256", 60)
        env = self.env

        app = create_app()
        # Реальные провайдеры (БД) заменяем фейками - ровно так, как это делает composition root
        app.dependency_overrides.update(
            {
                deps.get_jwt_service: lambda: self.jwt,
                deps.get_user_repository: lambda: env.users,
                deps.get_register_user: lambda: env.register_user,
                deps.get_authenticate_user: lambda: env.authenticate_user,
                deps.get_create_campaign: lambda: env.create_campaign,
                deps.get_list_campaigns: lambda: env.list_campaigns,
                deps.get_generate_codes: lambda: env.generate_codes,
                deps.get_list_promo_codes: lambda: env.list_promo_codes,
                deps.get_validate_code: lambda: env.validate_code,
                deps.get_redeem_code: lambda: env.redeem_code,
                deps.get_revoke_code: lambda: env.revoke_code,
                deps.get_campaign_statistics: lambda: env.get_statistics,
            }
        )
        self.client = TestClient(app)
        self._tokens: dict[str, str] = {}

    # --- пользователи и токены ---
    def make_user(self, email: str, role: Role = Role.CLIENT):
        return self.env.register_user.execute(email, PASSWORD, role=role)

    def headers(self, email: str) -> dict[str, str]:
        if email not in self._tokens:
            response = self.client.post("/auth/login", data={"username": email, "password": PASSWORD})
            assert response.status_code == 200, response.text
            self._tokens[email] = response.json()["access_token"]
        return {"Authorization": f"Bearer {self._tokens[email]}"}

    # --- частые операции ---
    def create_campaign(self, admin_email: str, **overrides) -> dict:
        body = {"name": "Лето", "discount_type": "percent", "discount_value": "10"}
        body.update(overrides)
        response = self.client.post("/campaigns", json=body, headers=self.headers(admin_email))
        assert response.status_code == 201, response.text
        return response.json()

    def generate_codes(self, admin_email: str, campaign_id: int, count: int = 1) -> list[dict]:
        response = self.client.post(
            f"/campaigns/{campaign_id}/codes", json={"count": count}, headers=self.headers(admin_email)
        )
        assert response.status_code == 201, response.text
        return response.json()


@pytest.fixture
def api() -> Api:
    return Api()


