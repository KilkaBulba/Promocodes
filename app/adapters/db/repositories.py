"""Реализации репозиториев на SQLAlchemy (слой Adapters).

Репозиторий получает Session в конструкторе и НЕ делает commit:
границу транзакции задаёт тот, кто создал сессию (get_session / скрипт / тест).
Из infrastructure здесь ничего не импортируется.
"""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.adapters.db.models import (
    CampaignModel,
    PromoCodeModel,
    RedemptionModel,
    UserModel,
)
from app.domain.entities.campaign import Campaign
from app.domain.entities.promo_code import PromoCode
from app.domain.entities.redemption import Redemption
from app.domain.entities.user import User
from app.domain.exceptions import (
    CodeAlreadyExists,
    CodeNotFound,
    EmailAlreadyExists,
    OrderAlreadyRedeemed,
)
from app.domain.repositories import (
    CampaignRepository,
    PromoCodeRepository,
    RedemptionRepository,
    UserRepository,
)
from app.domain.value_objects import CodeStatus, Discount, DiscountType, Role, to_decimal


# ---------- преобразования модель <-> сущность ----------
def _user_to_entity(model: UserModel) -> User:
    return User(
        email=model.email,
        password_hash=model.password_hash,
        role=Role(model.role),
        id=model.id,
    )


def _discount_to_entity(model: CampaignModel | PromoCodeModel) -> Discount:
    return Discount(DiscountType(model.discount_type), Decimal(model.discount_value))


def _campaign_to_entity(model: CampaignModel) -> Campaign:
    return Campaign(
        name=model.name,
        owner_id=model.owner_id,
        discount=_discount_to_entity(model),
        valid_from=model.valid_from,
        valid_until=model.valid_until,
        max_activations=model.max_activations,
        per_user_limit=model.per_user_limit,
        min_order_amount=Decimal(model.min_order_amount),
        created_at=model.created_at,
        id=model.id,
    )


def _promo_to_entity(model: PromoCodeModel) -> PromoCode:
    return PromoCode(
        code=model.code,
        campaign_id=model.campaign_id,
        discount=_discount_to_entity(model),
        status=CodeStatus(model.status),
        valid_from=model.valid_from,
        valid_until=model.valid_until,
        max_activations=model.max_activations,
        per_user_limit=model.per_user_limit,
        min_order_amount=Decimal(model.min_order_amount),
        usage_count=model.usage_count,
        id=model.id,
    )


def _promo_to_model(entity: PromoCode) -> PromoCodeModel:
    model = PromoCodeModel(code=entity.code, campaign_id=entity.campaign_id)
    _fill_promo_model(model, entity)
    return model


def _fill_promo_model(model: PromoCodeModel, entity: PromoCode) -> None:
    model.status = entity.status.value
    model.discount_type = entity.discount.type.value
    model.discount_value = entity.discount.value
    model.valid_from = entity.valid_from
    model.valid_until = entity.valid_until
    model.max_activations = entity.max_activations
    model.per_user_limit = entity.per_user_limit
    model.min_order_amount = entity.min_order_amount
    model.usage_count = entity.usage_count


def _normalize_code(code: str) -> str:
    return code.strip().upper()


# ---------- репозитории ----------
class SqlAlchemyUserRepository(UserRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, user: User) -> User:
        model = UserModel(email=user.email, password_hash=user.password_hash, role=user.role.value)
        self._session.add(model)
        try:
            self._session.flush()
        except IntegrityError:
            raise EmailAlreadyExists() from None
        user.id = model.id
        return user

    def get_by_id(self, user_id: int) -> User | None:
        model = self._session.get(UserModel, user_id)
        return _user_to_entity(model) if model else None

    def get_by_email(self, email: str) -> User | None:
        stmt = select(UserModel).where(UserModel.email == email.strip().lower())
        model = self._session.execute(stmt).scalar_one_or_none()
        return _user_to_entity(model) if model else None


class SqlAlchemyCampaignRepository(CampaignRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, campaign: Campaign) -> Campaign:
        model = CampaignModel(
            name=campaign.name,
            owner_id=campaign.owner_id,
            discount_type=campaign.discount.type.value,
            discount_value=campaign.discount.value,
            valid_from=campaign.valid_from,
            valid_until=campaign.valid_until,
            max_activations=campaign.max_activations,
            per_user_limit=campaign.per_user_limit,
            min_order_amount=campaign.min_order_amount,
            created_at=campaign.created_at,
        )
        self._session.add(model)
        self._session.flush()
        campaign.id = model.id
        return campaign

    def get_by_id(self, campaign_id: int) -> Campaign | None:
        model = self._session.get(CampaignModel, campaign_id)
        return _campaign_to_entity(model) if model else None

    def list_by_owner(self, owner_id: int) -> list[Campaign]:
        stmt = select(CampaignModel).where(CampaignModel.owner_id == owner_id).order_by(CampaignModel.id)
        return [_campaign_to_entity(m) for m in self._session.scalars(stmt)]


class SqlAlchemyPromoCodeRepository(PromoCodeRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def add_many(self, promo_codes: list[PromoCode]) -> list[PromoCode]:
        models = [_promo_to_model(entity) for entity in promo_codes]
        self._session.add_all(models)
        try:
            self._session.flush()
        except IntegrityError:
            raise CodeAlreadyExists() from None
        for entity, model in zip(promo_codes, models):
            entity.id = model.id
        return promo_codes

    def get_by_id(self, promo_code_id: int) -> PromoCode | None:
        model = self._session.get(PromoCodeModel, promo_code_id)
        return _promo_to_entity(model) if model else None

    def get_by_code(self, code: str, for_update: bool = False) -> PromoCode | None:
        stmt = select(PromoCodeModel).where(PromoCodeModel.code == _normalize_code(code))
        if for_update:
            # SELECT ... FOR UPDATE: параллельные активации выстраиваются в очередь.
            # populate_existing - перечитать строку, даже если она уже в сессии.
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        model = self._session.execute(stmt).scalar_one_or_none()
        return _promo_to_entity(model) if model else None

    def get_existing_codes(self, codes: list[str]) -> set[str]:
        if not codes:
            return set()
        stmt = select(PromoCodeModel.code).where(PromoCodeModel.code.in_([_normalize_code(c) for c in codes]))
        return set(self._session.scalars(stmt))

    def update(self, promo_code: PromoCode) -> None:
        model = self._session.get(PromoCodeModel, promo_code.id)
        if model is None:
            raise CodeNotFound()
        _fill_promo_model(model, promo_code)
        self._session.flush()

    def list(
        self,
        campaign_id: int | None = None,
        status: CodeStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[PromoCode]:
        stmt = select(PromoCodeModel)
        if campaign_id is not None:
            stmt = stmt.where(PromoCodeModel.campaign_id == campaign_id)
        if status is not None:
            stmt = stmt.where(PromoCodeModel.status == status.value)
        stmt = stmt.order_by(PromoCodeModel.id).limit(limit).offset(offset)
        return [_promo_to_entity(m) for m in self._session.scalars(stmt)]

    def count_by_status(self, campaign_id: int) -> dict[CodeStatus, int]:
        stmt = (
            select(PromoCodeModel.status, func.count())
            .where(PromoCodeModel.campaign_id == campaign_id)
            .group_by(PromoCodeModel.status)
        )
        return {CodeStatus(status): count for status, count in self._session.execute(stmt).all()}

    def top_by_usage(self, campaign_id: int, limit: int = 5) -> list[PromoCode]:
        stmt = (
            select(PromoCodeModel)
            .where(PromoCodeModel.campaign_id == campaign_id, PromoCodeModel.usage_count > 0)
            .order_by(PromoCodeModel.usage_count.desc(), PromoCodeModel.id)
            .limit(limit)
        )
        return [_promo_to_entity(m) for m in self._session.scalars(stmt)]


class SqlAlchemyRedemptionRepository(RedemptionRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, redemption: Redemption) -> Redemption:
        model = RedemptionModel(
            promo_code_id=redemption.promo_code_id,
            user_id=redemption.user_id,
            order_id=redemption.order_id,
            order_amount=redemption.order_amount,
            discount_amount=redemption.discount_amount,
            redeemed_at=redemption.redeemed_at,
        )
        self._session.add(model)
        try:
            self._session.flush()
        except IntegrityError:
            raise OrderAlreadyRedeemed() from None
        return _redemption_to_entity(model)

    def count_by_user_and_code(self, user_id: int, promo_code_id: int) -> int:
        stmt = (
            select(func.count())
            .select_from(RedemptionModel)
            .where(RedemptionModel.user_id == user_id, RedemptionModel.promo_code_id == promo_code_id)
        )
        return self._session.execute(stmt).scalar_one()

    def get_by_order(self, promo_code_id: int, order_id: str) -> Redemption | None:
        stmt = select(RedemptionModel).where(
            RedemptionModel.promo_code_id == promo_code_id,
            RedemptionModel.order_id == order_id,
        )
        model = self._session.execute(stmt).scalar_one_or_none()
        return _redemption_to_entity(model) if model else None

    def count_by_campaign(self, campaign_id: int) -> int:
        stmt = (
            select(func.count(RedemptionModel.id))
            .select_from(RedemptionModel)
            .join(PromoCodeModel, PromoCodeModel.id == RedemptionModel.promo_code_id)
            .where(PromoCodeModel.campaign_id == campaign_id)
        )
        return self._session.execute(stmt).scalar_one()

    def sum_discount_by_campaign(self, campaign_id: int) -> Decimal:
        stmt = (
            select(func.coalesce(func.sum(RedemptionModel.discount_amount), 0))
            .select_from(RedemptionModel)
            .join(PromoCodeModel, PromoCodeModel.id == RedemptionModel.promo_code_id)
            .where(PromoCodeModel.campaign_id == campaign_id)
        )
        return to_decimal(self._session.execute(stmt).scalar_one(), "sum")


def _redemption_to_entity(model: RedemptionModel) -> Redemption:
    return Redemption(
        promo_code_id=model.promo_code_id,
        user_id=model.user_id,
        order_id=model.order_id,
        order_amount=Decimal(model.order_amount),
        discount_amount=Decimal(model.discount_amount),
        redeemed_at=model.redeemed_at,
        id=model.id,
    )


