"""Сущность «Кампания» - шаблон параметров для пачки промокодов (слой Domain)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal

from app.domain.entities.promo_code import PromoCode
from app.domain.exceptions import InvalidParameters
from app.domain.value_objects import Discount, ensure_aware, to_decimal

MAX_NAME_LENGTH = 255


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Campaign:
    name: str
    owner_id: int
    discount: Discount
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    max_activations: int | None = None  # лимит активаций на каждый код
    per_user_limit: int | None = None  # лимит активаций одного кода одним пользователем
    min_order_amount: Decimal = Decimal("0")
    created_at: datetime = field(default_factory=_utcnow)
    id: int | None = None

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        self.min_order_amount = to_decimal(self.min_order_amount, "min_order_amount")
        self.validate()

    def validate(self) -> None:
        """Валидация параметров кампании (вызывается при создании)."""
        ensure_aware(self.valid_from, "valid_from")
        ensure_aware(self.valid_until, "valid_until")
        ensure_aware(self.created_at, "created_at")

        if not self.name:
            raise InvalidParameters("Название кампании не может быть пустым")
        if len(self.name) > MAX_NAME_LENGTH:
            raise InvalidParameters(f"Название кампании длиннее {MAX_NAME_LENGTH} символов")
        if self.valid_from and self.valid_until and self.valid_until <= self.valid_from:
            raise InvalidParameters("valid_until должен быть позже valid_from")
        if self.max_activations is not None and self.max_activations < 1:
            raise InvalidParameters("max_activations должен быть >= 1")
        if self.per_user_limit is not None and self.per_user_limit < 1:
            raise InvalidParameters("per_user_limit должен быть >= 1")
        if (
            self.max_activations is not None
            and self.per_user_limit is not None
            and self.per_user_limit > self.max_activations
        ):
            raise InvalidParameters("per_user_limit не может быть больше max_activations")
        if self.min_order_amount < 0:
            raise InvalidParameters("min_order_amount не может быть отрицательным")

    def issue_code(self, code: str) -> PromoCode:
        """Создаёт промокод с параметрами из шаблона кампании."""
        if self.id is None:
            raise InvalidParameters("Кампания ещё не сохранена")
        return PromoCode(
            code=code,
            campaign_id=self.id,
            discount=self.discount,
            valid_from=self.valid_from,
            valid_until=self.valid_until,
            max_activations=self.max_activations,
            per_user_limit=self.per_user_limit,
            min_order_amount=self.min_order_amount,
        )


