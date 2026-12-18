"""Создание администратора и (по желанию) демо-данных.

Запуск внутри контейнера:
    docker compose exec api python -m scripts.seed          # только администратор
    docker compose exec api python -m scripts.seed --demo   # + клиент, кампания и 5 кодов

Скрипт идемпотентен: повторный запуск ничего не дублирует.
Логин/пароль администратора берутся из ADMIN_EMAIL / ADMIN_PASSWORD в .env.
"""
from __future__ import annotations

import argparse
import sys
from contextlib import contextmanager
from decimal import Decimal

from app.adapters.auth.security import BcryptPasswordHasher
from app.adapters.db.repositories import (
    SqlAlchemyCampaignRepository,
    SqlAlchemyPromoCodeRepository,
    SqlAlchemyUserRepository,
)
from app.domain.exceptions import EmailAlreadyExists
from app.domain.value_objects import DiscountType, Role
from app.infrastructure.config import get_settings
from app.infrastructure.database import get_session
from app.use_cases.auth import RegisterUser
from app.use_cases.create_campaign import CreateCampaign, CreateCampaignCommand
from app.use_cases.generate_codes import GenerateCodes

session_scope = contextmanager(get_session)  # commit при успехе, rollback при ошибке

DEMO_CLIENT_EMAIL = "client@example.com"
DEMO_CLIENT_PASSWORD = "Client12345"
DEMO_CAMPAIGN_NAME = "Демо-кампания"


def ensure_user(register: RegisterUser, email: str, password: str, role: Role) -> None:
    try:
        register.execute(email, password, role=role)
        print(f"[+] Создан пользователь {email} ({role.value})")
    except EmailAlreadyExists:
        print(f"[=] Пользователь {email} уже существует - пропускаю")


def seed_demo(session, admin_email: str) -> None:
    users = SqlAlchemyUserRepository(session)
    campaigns = SqlAlchemyCampaignRepository(session)
    promo_codes = SqlAlchemyPromoCodeRepository(session)

    admin = users.get_by_email(admin_email)
    if any(c.name == DEMO_CAMPAIGN_NAME for c in campaigns.list_by_owner(admin.id)):
        print(f"[=] Кампания «{DEMO_CAMPAIGN_NAME}» уже существует - пропускаю")
        return

    campaign = CreateCampaign(campaigns).execute(
        admin.id,
        CreateCampaignCommand(
            name=DEMO_CAMPAIGN_NAME,
            discount_type=DiscountType.PERCENT,
            discount_value=Decimal("10"),
            max_activations=3,
            per_user_limit=1,
            min_order_amount=Decimal("100"),
        ),
    )
    codes = GenerateCodes(campaigns, promo_codes).execute(admin.id, campaign.id, count=5, prefix="DEMO")
    print(f"[+] Создана кампания «{campaign.name}» (id={campaign.id}), коды:")
    for code in codes:
        print(f"      {code.code}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Создание администратора и демо-данных")
    parser.add_argument("--demo", action="store_true", help="создать демо-клиента, кампанию и коды")
    args = parser.parse_args()

    settings = get_settings()
    if not settings.admin_password:
        print("Ошибка: задайте ADMIN_PASSWORD в .env", file=sys.stderr)
        return 1

    with session_scope() as session:
        register = RegisterUser(SqlAlchemyUserRepository(session), BcryptPasswordHasher())
        ensure_user(register, settings.admin_email, settings.admin_password, Role.ADMIN)
        if args.demo:
            ensure_user(register, DEMO_CLIENT_EMAIL, DEMO_CLIENT_PASSWORD, Role.CLIENT)
            seed_demo(session, settings.admin_email.strip().lower())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


