"""Composition root: реальные реализации зависимостей (слой Infrastructure).

Единственное место, где адаптеры БД, bcrypt/JWT и сценарии соединяются друг с другом.
Роутеры (adapters/api) зависят от заглушек из app/adapters/api/dependencies.py,
а здесь заглушки подменяются настоящими провайдерами.
"""
from __future__ import annotations

from functools import lru_cache

from fastapi import Depends
from sqlalchemy.orm import Session

from app.adapters.api import dependencies as api_deps
from app.adapters.auth.security import BcryptPasswordHasher, JwtService
from app.adapters.db.repositories import (
    SqlAlchemyCampaignRepository,
    SqlAlchemyPromoCodeRepository,
    SqlAlchemyRedemptionRepository,
    SqlAlchemyUserRepository,
)
from app.infrastructure.config import get_settings
from app.infrastructure.database import get_session
from app.use_cases.auth import AuthenticateUser, RegisterUser
from app.use_cases.create_campaign import CreateCampaign
from app.use_cases.generate_codes import GenerateCodes
from app.use_cases.get_statistics import GetStatistics
from app.use_cases.queries import ListCampaigns, ListPromoCodes
from app.use_cases.redeem_code import RedeemCode
from app.use_cases.revoke_code import RevokeCode
from app.use_cases.validate_code import ValidateCode


# ---------- одиночки ----------
@lru_cache
def _hasher() -> BcryptPasswordHasher:
    return BcryptPasswordHasher()


@lru_cache
def _jwt_service() -> JwtService:
    settings = get_settings()
    return JwtService(settings.jwt_secret, settings.jwt_algorithm, settings.jwt_expire_minutes)


def provide_hasher() -> BcryptPasswordHasher:
    return _hasher()


def provide_jwt_service() -> JwtService:
    return _jwt_service()


# ---------- репозитории: все на одной сессии (= одной транзакции) запроса ----------
def provide_user_repository(session: Session = Depends(get_session)) -> SqlAlchemyUserRepository:
    return SqlAlchemyUserRepository(session)


def provide_campaign_repository(session: Session = Depends(get_session)) -> SqlAlchemyCampaignRepository:
    return SqlAlchemyCampaignRepository(session)


def provide_promo_code_repository(session: Session = Depends(get_session)) -> SqlAlchemyPromoCodeRepository:
    return SqlAlchemyPromoCodeRepository(session)


def provide_redemption_repository(session: Session = Depends(get_session)) -> SqlAlchemyRedemptionRepository:
    return SqlAlchemyRedemptionRepository(session)


# ---------- сценарии ----------
def provide_register_user(
    users: SqlAlchemyUserRepository = Depends(provide_user_repository),
    hasher: BcryptPasswordHasher = Depends(provide_hasher),
) -> RegisterUser:
    return RegisterUser(users, hasher)


def provide_authenticate_user(
    users: SqlAlchemyUserRepository = Depends(provide_user_repository),
    hasher: BcryptPasswordHasher = Depends(provide_hasher),
) -> AuthenticateUser:
    return AuthenticateUser(users, hasher)


def provide_create_campaign(
    campaigns: SqlAlchemyCampaignRepository = Depends(provide_campaign_repository),
) -> CreateCampaign:
    return CreateCampaign(campaigns)


def provide_list_campaigns(
    campaigns: SqlAlchemyCampaignRepository = Depends(provide_campaign_repository),
) -> ListCampaigns:
    return ListCampaigns(campaigns)


def provide_generate_codes(
    campaigns: SqlAlchemyCampaignRepository = Depends(provide_campaign_repository),
    promo_codes: SqlAlchemyPromoCodeRepository = Depends(provide_promo_code_repository),
) -> GenerateCodes:
    return GenerateCodes(campaigns, promo_codes)


def provide_list_promo_codes(
    campaigns: SqlAlchemyCampaignRepository = Depends(provide_campaign_repository),
    promo_codes: SqlAlchemyPromoCodeRepository = Depends(provide_promo_code_repository),
) -> ListPromoCodes:
    return ListPromoCodes(campaigns, promo_codes)


def provide_validate_code(
    promo_codes: SqlAlchemyPromoCodeRepository = Depends(provide_promo_code_repository),
    redemptions: SqlAlchemyRedemptionRepository = Depends(provide_redemption_repository),
) -> ValidateCode:
    return ValidateCode(promo_codes, redemptions)


def provide_redeem_code(
    promo_codes: SqlAlchemyPromoCodeRepository = Depends(provide_promo_code_repository),
    redemptions: SqlAlchemyRedemptionRepository = Depends(provide_redemption_repository),
) -> RedeemCode:
    return RedeemCode(promo_codes, redemptions)


def provide_revoke_code(
    promo_codes: SqlAlchemyPromoCodeRepository = Depends(provide_promo_code_repository),
    campaigns: SqlAlchemyCampaignRepository = Depends(provide_campaign_repository),
) -> RevokeCode:
    return RevokeCode(promo_codes, campaigns)


def provide_campaign_statistics(
    campaigns: SqlAlchemyCampaignRepository = Depends(provide_campaign_repository),
    promo_codes: SqlAlchemyPromoCodeRepository = Depends(provide_promo_code_repository),
    redemptions: SqlAlchemyRedemptionRepository = Depends(provide_redemption_repository),
) -> GetStatistics:
    return GetStatistics(campaigns, promo_codes, redemptions)


def build_dependency_overrides() -> dict:
    """Сопоставление «заглушка из adapters -> реальный провайдер»."""
    return {
        api_deps.get_jwt_service: provide_jwt_service,
        api_deps.get_user_repository: provide_user_repository,
        api_deps.get_register_user: provide_register_user,
        api_deps.get_authenticate_user: provide_authenticate_user,
        api_deps.get_create_campaign: provide_create_campaign,
        api_deps.get_list_campaigns: provide_list_campaigns,
        api_deps.get_generate_codes: provide_generate_codes,
        api_deps.get_list_promo_codes: provide_list_promo_codes,
        api_deps.get_validate_code: provide_validate_code,
        api_deps.get_redeem_code: provide_redeem_code,
        api_deps.get_revoke_code: provide_revoke_code,
        api_deps.get_campaign_statistics: provide_campaign_statistics,
    }


