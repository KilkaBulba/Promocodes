"""ORM-модели SQLAlchemy 2.0 (слой Adapters).

Это ТАБЛИЦЫ, а не бизнес-сущности: сущности живут в app/domain.
Преобразование модель <-> сущность - в app/adapters/db/repositories.py.
"""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Единые имена ограничений - иначе Alembic не сможет их надёжно менять/удалять
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class UserModel(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('admin', 'client')", name="role_valid"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), server_default="client")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CampaignModel(Base):
    __tablename__ = "campaigns"
    __table_args__ = (
        CheckConstraint("discount_type IN ('percent', 'fixed')", name="discount_type_valid"),
        CheckConstraint("discount_value > 0", name="discount_value_positive"),
        CheckConstraint("min_order_amount >= 0", name="min_order_amount_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    discount_type: Mapped[str] = mapped_column(String(10))
    discount_value: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    max_activations: Mapped[int | None] = mapped_column(Integer)
    per_user_limit: Mapped[int | None] = mapped_column(Integer)
    min_order_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PromoCodeModel(Base):
    __tablename__ = "promo_codes"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'exhausted', 'revoked')", name="status_valid"),
        CheckConstraint("discount_type IN ('percent', 'fixed')", name="discount_type_valid"),
        CheckConstraint("discount_value > 0", name="discount_value_positive"),
        CheckConstraint("usage_count >= 0", name="usage_count_non_negative"),
        CheckConstraint("min_order_amount >= 0", name="min_order_amount_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)  # всегда в верхнем регистре
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), server_default="active", index=True)
    discount_type: Mapped[str] = mapped_column(String(10))
    discount_value: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    max_activations: Mapped[int | None] = mapped_column(Integer)
    per_user_limit: Mapped[int | None] = mapped_column(Integer)
    min_order_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default=text("0"))
    usage_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))


class RedemptionModel(Base):
    __tablename__ = "redemptions"
    __table_args__ = (
        # один заказ не может применить один и тот же код дважды
        UniqueConstraint("promo_code_id", "order_id", name="uq_redemptions_promo_code_order"),
        Index("ix_redemptions_promo_code_user", "promo_code_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    promo_code_id: Mapped[int] = mapped_column(ForeignKey("promo_codes.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    order_id: Mapped[str] = mapped_column(String(128))
    order_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    redeemed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


