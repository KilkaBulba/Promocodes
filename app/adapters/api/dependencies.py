"""Зависимости HTTP-слоя (слой Adapters).

Здесь объявлены ЗАГЛУШКИ провайдеров: роутеры зависят только от них и ничего не знают
про БД и настройки. Реальные реализации подставляет composition root
(app/infrastructure/dependencies.py) через app.dependency_overrides.
Так правило зависимостей не нарушается: adapters не импортирует infrastructure.
"""
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer

from app.adapters.auth.security import JwtService
from app.domain.entities.user import User
from app.domain.exceptions import InvalidCredentials
from app.domain.repositories import UserRepository
from app.use_cases.auth import AuthenticateUser, RegisterUser
from app.use_cases.create_campaign import CreateCampaign
from app.use_cases.generate_codes import GenerateCodes
from app.use_cases.get_statistics import GetStatistics
from app.use_cases.queries import ListCampaigns, ListPromoCodes
from app.use_cases.redeem_code import RedeemCode
from app.use_cases.revoke_code import RevokeCode
from app.use_cases.validate_code import ValidateCode

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def _not_wired(name: str):
    raise NotImplementedError(
        f"Провайдер {name} не подключён: см. build_dependency_overrides() в app/infrastructure/dependencies.py"
    )


# ---------- заглушки (подменяются в infrastructure / в тестах) ----------
def get_jwt_service() -> JwtService:
    _not_wired("get_jwt_service")


def get_user_repository() -> UserRepository:
    _not_wired("get_user_repository")


def get_register_user() -> RegisterUser:
    _not_wired("get_register_user")


def get_authenticate_user() -> AuthenticateUser:
    _not_wired("get_authenticate_user")


def get_create_campaign() -> CreateCampaign:
    _not_wired("get_create_campaign")


def get_list_campaigns() -> ListCampaigns:
    _not_wired("get_list_campaigns")


def get_generate_codes() -> GenerateCodes:
    _not_wired("get_generate_codes")


def get_list_promo_codes() -> ListPromoCodes:
    _not_wired("get_list_promo_codes")


def get_validate_code() -> ValidateCode:
    _not_wired("get_validate_code")


def get_redeem_code() -> RedeemCode:
    _not_wired("get_redeem_code")


def get_revoke_code() -> RevokeCode:
    _not_wired("get_revoke_code")


def get_campaign_statistics() -> GetStatistics:
    _not_wired("get_campaign_statistics")


# ---------- текущий пользователь ----------
def get_current_user(
    token: str = Depends(oauth2_scheme),
    jwt_service: JwtService = Depends(get_jwt_service),
    users: UserRepository = Depends(get_user_repository),
) -> User:
    payload = jwt_service.decode(token)  # InvalidCredentials -> 401
    user = users.get_by_id(payload.user_id)
    if user is None:
        raise InvalidCredentials("Пользователь не найден")
    return user  # роль берём из БД, а не из токена


def require_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin():
        raise HTTPException(status_code=403, detail="Требуются права администратора")
    return user


