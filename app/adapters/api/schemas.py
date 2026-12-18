"""Pydantic-схемы HTTP-запросов и ответов (слой Adapters).

Суммы (Decimal) в JSON передаются строками, например "100.00" - так не теряется точность.
"""
from datetime import datetime
from decimal import Decimal

from pydantic import AwareDatetime, BaseModel, EmailStr, Field

from app.domain.entities.campaign import Campaign
from app.domain.entities.promo_code import PromoCode
from app.domain.entities.user import User
from app.domain.value_objects import CodeStatus, DiscountType, Role
from app.use_cases.get_statistics import CampaignStatistics
from app.use_cases.redeem_code import RedeemResult
from app.use_cases.validate_code import CodeValidation


# ---------- ошибки ----------
class ErrorResponse(BaseModel):
    code: str
    message: str


# ---------- аутентификация ----------
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    id: int
    email: str
    role: Role

    @classmethod
    def from_entity(cls, user: User) -> "UserResponse":
        return cls(id=user.id, email=user.email, role=user.role)


# ---------- кампании ----------
class CampaignCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    discount_type: DiscountType
    discount_value: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    valid_from: AwareDatetime | None = None
    valid_until: AwareDatetime | None = None
    max_activations: int | None = Field(default=None, ge=1)
    per_user_limit: int | None = Field(default=None, ge=1)
    min_order_amount: Decimal = Field(default=Decimal("0"), ge=0, max_digits=12, decimal_places=2)


class CampaignResponse(BaseModel):
    id: int
    name: str
    owner_id: int
    discount_type: DiscountType
    discount_value: Decimal
    valid_from: datetime | None
    valid_until: datetime | None
    max_activations: int | None
    per_user_limit: int | None
    min_order_amount: Decimal
    created_at: datetime

    @classmethod
    def from_entity(cls, c: Campaign) -> "CampaignResponse":
        return cls(
            id=c.id,
            name=c.name,
            owner_id=c.owner_id,
            discount_type=c.discount.type,
            discount_value=c.discount.value,
            valid_from=c.valid_from,
            valid_until=c.valid_until,
            max_activations=c.max_activations,
            per_user_limit=c.per_user_limit,
            min_order_amount=c.min_order_amount,
            created_at=c.created_at,
        )


# ---------- промокоды ----------
class GenerateCodesRequest(BaseModel):
    count: int = Field(ge=1, le=1000, description="Сколько кодов создать")
    length: int = Field(default=8, ge=6, le=32, description="Длина случайной части кода")
    prefix: str | None = Field(default=None, max_length=16, description="Необязательный префикс, например SUMMER")


class PromoCodeResponse(BaseModel):
    id: int
    code: str
    campaign_id: int
    status: CodeStatus
    discount_type: DiscountType
    discount_value: Decimal
    valid_from: datetime | None
    valid_until: datetime | None
    max_activations: int | None
    per_user_limit: int | None
    min_order_amount: Decimal
    usage_count: int

    @classmethod
    def from_entity(cls, p: PromoCode) -> "PromoCodeResponse":
        return cls(
            id=p.id,
            code=p.code,
            campaign_id=p.campaign_id,
            status=p.status,
            discount_type=p.discount.type,
            discount_value=p.discount.value,
            valid_from=p.valid_from,
            valid_until=p.valid_until,
            max_activations=p.max_activations,
            per_user_limit=p.per_user_limit,
            min_order_amount=p.min_order_amount,
            usage_count=p.usage_count,
        )


class ValidateResponse(BaseModel):
    code: str
    valid: bool = True
    status: CodeStatus
    discount_type: DiscountType
    discount_value: Decimal
    valid_from: datetime | None
    valid_until: datetime | None
    min_order_amount: Decimal
    per_user_limit: int | None
    remaining_activations: int | None
    discount_amount: Decimal | None = None
    final_amount: Decimal | None = None

    @classmethod
    def from_result(cls, r: CodeValidation) -> "ValidateResponse":
        return cls(**{field: getattr(r, field) for field in r.__dataclass_fields__})


class RedeemRequest(BaseModel):
    order_id: str = Field(min_length=1, max_length=128, description="Идентификатор заказа во внешней системе")
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2, description="Сумма заказа до скидки")


class RedeemResponse(BaseModel):
    redemption_id: int
    code: str
    order_id: str
    order_amount: Decimal
    discount_amount: Decimal
    final_amount: Decimal
    redeemed_at: datetime
    usage_count: int
    code_status: CodeStatus

    @classmethod
    def from_result(cls, r: RedeemResult) -> "RedeemResponse":
        return cls(
            redemption_id=r.redemption.id,
            code=r.promo_code.code,
            order_id=r.redemption.order_id,
            order_amount=r.redemption.order_amount,
            discount_amount=r.discount_amount,
            final_amount=r.final_amount,
            redeemed_at=r.redemption.redeemed_at,
            usage_count=r.promo_code.usage_count,
            code_status=r.promo_code.status,
        )


# ---------- статистика ----------
class TopCodeResponse(BaseModel):
    code: str
    usage_count: int


class StatisticsResponse(BaseModel):
    campaign_id: int
    total_codes: int
    codes_by_status: dict[str, int]
    total_redemptions: int
    total_discount_amount: Decimal
    top_codes: list[TopCodeResponse]

    @classmethod
    def from_result(cls, s: CampaignStatistics) -> "StatisticsResponse":
        return cls(
            campaign_id=s.campaign_id,
            total_codes=s.total_codes,
            codes_by_status={status.value: count for status, count in s.codes_by_status.items()},
            total_redemptions=s.total_redemptions,
            total_discount_amount=s.total_discount_amount,
            top_codes=[TopCodeResponse(code=t.code, usage_count=t.usage_count) for t in s.top_codes],
        )


